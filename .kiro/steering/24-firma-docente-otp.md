# Firma docente de la asistencia con OTP

Estado: IMPLEMENTADO en la rama `firma-docente-otp` (backend FEAT-001, frontend y manual FEAT-002). La migración NO está aplicada (la ejecuta el dueño en el deploy). Hasta aplicarla, la toma de asistencia funciona igual que antes, sin firma.

## Qué resuelve
Quien toma la asistencia del día (Profesor jefe, Director/a o Matriculador de respaldo) puede firmarla con un código de 6 dígitos del **verificador OTP del Mineduc** (inscripción por RUN). Si Mineduc no responde, un **código de respaldo TOTP** propio del RGM (Google Authenticator) sirve como alternativa acotada. La firma deja quién, cuándo, por qué vía y una huella SHA-256 del contenido firmado.

## Modelo de datos (schema `matriculas`, `apply_firma_docente_migration.py`)
| Tabla | Contenido |
|---|---|
| `firma_docente_perfil` | Por usuario: `run`, secreto TOTP cifrado (Fernet), `totp_confirmado_en`, `totp_ultimo_contador` (anti-reutilización), `intentos_fallidos`, `bloqueado_hasta`. |
| `firma_asistencia` | Una fila por firma: curso, fecha, `id_bloque` (0 = día completo), usuario, `run_firmante`, `via` (`mineduc`/`totp_rgm`), `huella`, `n_alumnos`, `estado` (`vigente`/`reemplazada`), `ratificada_en`/`ratificada_run` (ratificación de una firma provisoria). Índice único parcial: una sola vigente por curso/fecha/bloque. |
| `firma_verificacion_log` | Bitácora de cada verificación: vía, resultado (`valido`, `invalido`, `desconocido`, `error_red`, `bloqueado`, `reutilizado`), http_status, respuesta cruda redactada, latencia. Nunca contiene el código. |

RLS en las tres y trigger `fn_auditoria_registro` según la migración.

## Contrato Mineduc (configurable)
GET a `FIRMA_MINEDUC_URL` (defecto `https://apiede.mineduc.cl/otp/verify-otp`) con `rut`, `otp`, `DateWithTimeZone`. Parser fail-closed (`services/firma_otp_mineduc.py`): válido solo con `statusCode` 200, un único elemento, RUT coincidente y `OTPVERIFY` dentro de `FIRMA_MINEDUC_VALIDOS`. `RUT_NO_EXISTE` e inválidos conocidos (`FIRMA_MINEDUC_INVALIDOS`) son `invalido`. Todo valor desconocido se rechaza y no habilita el respaldo. Timeout, red, 5xx, 408 y 429 son `error_red` (no suman intento).

**Ajuste tras la primera prueba real:** el valor de `OTPVERIFY` para un código válido no está confirmado. Probar una firma real, revisar `firma_verificacion_log` (resultado `desconocido`, respuesta cruda) y fijar `FIRMA_MINEDUC_VALIDOS` en `backend/.env`; reiniciar el backend.

## TOTP (respaldo)
RFC 6238, SHA-1, 6 dígitos, 30 s, tolerancia ±1 paso, contador mayor que `totp_ultimo_contador`. Secreto cifrado con `FIRMA_CLAVE_CIFRADO` (Fernet, solo entorno); se muestra una única vez al enrolar. El respaldo solo se acepta si hubo un `error_red` de Mineduc de ese usuario en los últimos 10 minutos y sin `invalido` posterior.

## Reglas de identidad y firma provisoria (decisión del dueño)
- **La OTP Mineduc es la vía obligatoria.** Quien no tiene celular importa el QR del Mineduc en un autenticador de escritorio o extensión; todos pueden tener OTP Mineduc.
- **El RUN se prueba con Mineduc.** El respaldo TOTP solo se activa (`enrolar_totp_iniciar`) y solo se acepta (`verificar_firma` vía `totp_rgm`) si existe al menos una verificación Mineduc `valido` de ese usuario y ese RUN en `firma_verificacion_log`. TI al cambiar el RUN revoca también el respaldo.
- **Un RUN, un usuario.** Índice único `uq_firma_docente_perfil_run`; `registrar_run` y `cambiar_run_ti` responden 409 si otro usuario ya lo tiene. `registrar_run` responde 409 si el INSERT no escribió.
- **Firma provisoria.** Una firma por la vía `totp_rgm` queda `provisoria` (`ratificada_en` NULL). Se muestra «Firma provisoria: pendiente de ratificar» en Asistencia del día y «prov.» en la grilla (`firma.estado`: `firmada` | `provisoria` | `ratificada`).
- **Ratificación.** `POST /firma/{id}/ratificar` con un código Mineduc: solo quien firmó; se recalcula la huella sobre la asistencia guardada y, si el contenido cambió, 409 (la nueva firma con Mineduc reemplaza a la provisoria como firma normal). Registra `ratificada_en` y `ratificada_run`.
- **Lista de pendientes.** `GET /firma/provisorias`: las propias; el Director/a (Colegio) ve además las de su colegio. Se muestra en «Mi firma».
- **Mineduc 408 y 429** cuentan como `error_red` y habilitan el respaldo (decisión explícita del dueño, aunque 429 es un límite de tasa). Un `error_red` devuelve el intento reservado (no suma). Para que no sea un atajo hay un **tope de verificaciones por usuario**: `FIRMA_TOPE_VERIFICACIONES` (10) en `FIRMA_TOPE_VENTANA_MINUTOS` (5 minutos), contadas desde `firma_verificacion_log` e incluyendo `error_red`; al superarlo responde 429 sin consultar a Mineduc y también bloquea el respaldo. Otros 4xx siguen siendo `desconocido` (suman intento).
- **Atomicidad.** El avance de `totp_ultimo_contador` es un UPDATE condicional (`rowcount = 1`, si no, `reutilizado`) y el bloqueo y el conteo de intentos son una sola sentencia con `RETURNING` (`_reservar_intento`): el intento se cuenta ANTES de consultar a Mineduc, así que las peticiones en paralelo no superan los 5 intentos. Un acierto reinicia; un `error_red` devuelve el intento. La auto-revocación del respaldo (`DELETE /firma/totp`) no toca intentos ni bloqueo: solo TI los reinicia (`DELETE /firma/totp/{id}` o cambio de RUN). `registrar_run` y `cambiar_run_ti` capturan la violación del índice único del RUN y responden 409. `guardar_asistencia` valida con la conexión cerrada, verifica el código sin conexión abierta (hasta 8 s) y recién entonces abre la conexión de escritura. `FIRMA_MINEDUC_URL` debe ser `https://`: el arranque falla si no, y el cliente no envía la solicitud con otra URL. Los loggers `urllib3` y `requests` se fijan en WARNING porque el OTP viaja en la query string del GET.

- **RUN ocupado por otra persona (procedimiento de TI).** Un usuario puede registrar el RUN de otro antes que su dueño (el RUN no se verifica al registrarlo; no permite firmar sin el OTP real de Mineduc, pero bloquea al dueño legítimo). Si alguien reporta «Ése RUN ya está registrado» y es suyo: 1) TI busca el perfil que lo tiene (`matriculas.firma_docente_perfil` por `run`, con `usuario` para ver el correo); 2) confirma la identidad del reclamante con su jefatura; 3) con `PUT /firma/run/{id_usuario}` corrige el RUN del perfil equivocado (o lo reasigna al dueño) y esa acción revoca su respaldo TOTP; 4) el dueño registra su RUN en «Mi firma» y verifica con Mineduc en su primera firma. Los cambios quedan en la auditoría de la tabla.
## Variables de entorno (valores solo en `backend/.env`)
`FIRMA_CLAVE_CIFRADO`, `FIRMA_OBLIGATORIA` (defecto `false`), `FIRMA_MINEDUC_URL`, `FIRMA_MINEDUC_TIMEOUT_S` (8), `FIRMA_MINEDUC_VALIDOS`, `FIRMA_MINEDUC_INVALIDOS`. Generar la clave: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.

## Decisiones (no re-decidir)
1. Firmar es opcional por entorno: con `FIRMA_OBLIGATORIA=false` existe «Guardar sin firmar» (marcha blanca); con `true`, guardar sin código responde 422.
2. Editar una asistencia firmada exige firmar de nuevo siempre (409 sin código). La firma anterior pasa a `reemplazada` y se conserva.
3. Una asistencia guardada sin firmar no se firma retroactivamente.
4. El envío a SIGE no exige firma (`services/sige_ws/` no se toca). La firma queda consultable para exigirla después.
5. 5 fallos seguidos bloquean 15 minutos (429). Solo TI reinicia el bloqueo (cambiando el RUN o revocando el TOTP de otro); revocar el propio no lo reinicia.
6. El código se verifica fuera de la transacción de guardado; si pasa, asistencia y firma se escriben en la misma transacción. La bitácora se confirma siempre.
7. Perfiles que firman: `roles.puede_tomar_asistencia` (Colegio, Matriculador, Docente_Jefe). Los demás reciben 403.
8. El RUN lo registra el propio usuario una vez; solo TI lo corrige.

## API
`GET /firma/estado`, `POST /firma/run`, `PUT /firma/run/{id_usuario}` (TI), `POST /firma/totp/iniciar`, `POST /firma/totp/confirmar`, `DELETE /firma/totp`, `DELETE /firma/totp/{id_usuario}` (TI), `GET /firma/provisorias`, `POST /firma/{id}/ratificar`. `PUT /academico/asistencia/dia` acepta `firma_via` y `codigo_firma`. `GET /academico/asistencia/dia` devuelve `firma`, `firma_obligatoria`, `firma_disponible`; la grilla devuelve `firmas` por fecha. Un 503 de Mineduc trae `detail` objeto `{codigo: 'MINEDUC_NO_DISPONIBLE', respaldo_disponible, mensaje}`.

## Frontend
`features/academico/`: `AsistenciaDia.tsx` («Firmar y guardar», «Guardar sin firmar», insignia «Firmado por…»/«Sin firmar»), `components/ModalFirmarAsistencia.tsx` (código solo en estado local, se borra al cerrar), `MiFirma.tsx` (ruta `/academico/mi-firma`, RUN, QR TOTP con `qrcode.react`, corrección de RUN para TI), `hooks/useFirmaDocente.ts`. `GrillaAsistencia.tsx` marca el día firmado (escudo) o «s/f». `usuarios/api.ts` (`llamarApi`) ahora adjunta `status` y `detalle` al error y usa `detail.mensaje` cuando el detalle es un objeto.

## Orden de despliegue (migración ANTES del restart)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/pip install -r requirements.txt            # agrega cryptography>=42
# agregar FIRMA_* a backend/.env (ver .env.example)
./venv/bin/python apply_firma_docente_migration.py             # DRY-RUN
./venv/bin/python apply_firma_docente_migration.py --apply
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Requisito previo: `apply_auditoria_registro_migration.py` y las migraciones del libro de clases (steering 21).

## Pendientes
- Confirmar el valor real de `OTPVERIFY` válido (ver arriba).
- Exigir la firma en el envío a SIGE si se decide.
- Enlace «Mi firma» en el menú (hoy se llega desde Asistencia del día).
- Manual de directores: sección 10 (regenerar con `docs/manual_directores/generar_manual_directores.py`).

## Firma documental (steering 25)
La firma de actas y memorándum reutiliza `firma_service.verificar_firma`: OTP Mineduc obligatoria, respaldo TOTP provisorio (la ratificación aún no está implementada para documentos), RUN en `firma_docente_perfil`, verificación fuera de la transacción de escritura y 422 (nunca 401) ante un código incorrecto.
