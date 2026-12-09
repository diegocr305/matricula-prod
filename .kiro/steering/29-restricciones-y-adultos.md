# Restricciones de personas sobre el estudiante y educación de adultos sin apoderado

Estado: IMPLEMENTADO en la rama `parv-restric-adultos` (partes 2 y 3 del pedido; la parte 1, parvularia, está en steering 28). La migración `apply_restriccion_persona_migration.py` **NO está aplicada** (solo DRY-RUN correcto). La parte de adultos no requiere migración. Todo vive en el schema `matriculas`.

## Origen del pedido (dueño, 9-dic-2026)
1. «Restricciones de apoderados: colocar una alerta en la ficha para dejar en evidencia a qué personas darles restricciones, porque pueden tener orden judicial.» Decisión: sí, pero **que no bloquee** (solo alerta).
2. «Alumnos de educación de adultos no tienen apoderado: la firma la puede hacer el mismo alumno y en su lugar sin apoderado.» Decisión: por ahora **solo RBD 12146 (CEIA, Centro Educ. Integrada Adulto) y 1507 (Centro Educativo Horizonte, cárcel)**; el dueño preguntará cuáles más.

## Parte 2: restricciones de personas
### Decisiones (no re-decidir)
1. **Solo alerta, nunca bloquea.** Retiro, emisión de documentos, confirmar renovación y wizard muestran avisos. Única excepción de interacción: al retirar un alumno con restricción `no_retirar` vigente se pide una confirmación explícita (no impide el retiro).
2. **Se registra la persona (RUN y nombre) y el tipo**, no se infiere desde el apoderado: puede ser un titular, un suplente o un tercero. Si el RUN coincide con el titular o suplente del alumno, el wizard lo destaca.
3. **Tipos**: `no_retirar`, `no_informar`, `prohibicion_acercamiento`, `otra`. Descripción de 10 a 500 caracteres. Documento de respaldo opcional (PDF/JPG/PNG) vía `storage_service`.
4. **Vigencia**: `vigente_desde` (por defecto hoy) y `vigente_hasta` NULL = indefinida. Estados `vigente` y `revocada`; revocar exige motivo de 10 a 500 caracteres y conserva el historial. Una vigente por alumno, persona y tipo.
5. **Dato sensible**: la auditoría de la tabla oculta valores (`fn_auditoria_registro(..., 'ocultar')`, solo nombres de campo). Las grillas solo reciben una marca de existencia.

### Tablas (`apply_restriccion_persona_migration.py`, DRY-RUN por defecto, `--apply`; aborta sin `fn_auditoria_registro`)
| Tabla | Contenido |
|---|---|
| `restriccion_persona` | `id_estudiante` (FK), `run_persona`, `nombre_persona`, `tipo` (CHECK), `descripcion` (CHECK 10-500), `documento_ruta`, `vigente_desde`, `vigente_hasta`, `id_establecimiento` (colegio que la registró), `creada_por/en`, `estado` (`vigente|revocada`), `revocada_por/en`, `motivo_revocacion`. Índice único parcial `(id_estudiante, run_persona, tipo) WHERE estado='vigente'`. RLS sin políticas y trigger de auditoría. |
| `restriccion_persona_acceso` | Registro append-only: `id_estudiante`, `id_restriccion`, `id_usuario`, `correo_usuario`, `rol_usuario`, `id_establecimiento`, `accion` (`ver_detalle|ver_documento`), `cantidad`, `creado_en`. RLS sin políticas. |

### Auditoría de consultas (quién vio qué)
Cada consulta del **detalle** (`GET /restricciones/estudiante`) y cada descarga del **documento** deja una fila en `restriccion_persona_acceso` con usuario (del JWT), rol, colegio, alumno y acción. Es tabla propia y no `auditoria_exportacion` porque esta no guarda el alumno consultado. La marca de las grillas (`POST /restricciones/marcas`) solo indica existencia y **no se registra**. Cambios (crear, vigencia, revocar) quedan en la auditoría de `restriccion_persona`.

### Permisos (`roles.puede_ver_restricciones` y `puede_gestionar_restricciones`; espejo `puedeVerRestricciones` y `puedeGestionarRestricciones` en `roles.ts`; matriz en steering 20)
- **Gestionan** (registrar, editar vigencia, adjuntar documento, revocar): Director/a (`Colegio`, solo si el alumno tiene matrícula vigente en su colegio: estados Activa, Pendiente Firma, Pendiente Retiro), TI y Admision_SLEP.
- **Ven**: además Matriculador, Docente_Jefe (solo alumnos de sus cursos) y Visualizador_Colegio.
- UATP, Visualizador_SLEP y Planificacion_SLEP: 403. Alumno fuera del colegio o del curso del usuario, o restricción ajena: **404 uniforme** (también `GET /restricciones/{id}/documento`).

### API (`routers/restricciones.py`, prefijo `/restricciones`, `id_usuario` siempre del JWT; errores 403/404/409/413/422/503, nunca 401)
`GET /estudiante?rut=&historial=`, `POST /marcas` (`{ruts:[...]}`, máx. 500), `POST ""` (multipart: `rut_estudiante`, `run_persona`, `nombre_persona`, `tipo`, `descripcion`, `vigente_desde`, `vigente_hasta`, `archivo` opcional), `PUT /{id}/vigencia`, `POST /{id}/documento`, `GET /{id}/documento` (transmitido, `Cache-Control: no-store`), `POST /{id}/revocar` (`{motivo}`). Sin migración: escribir responde 503 nombrando el script y leer devuelve lista vacía.

### Frontend (`features/restricciones/`)
`BannerRestricciones` (banner rojo en la ficha del estudiante con la gestión, `SeccionRestriccionesFicha`), `IconoRestriccion` en las grillas de Estudiantes y Admisión Escolar, `AvisoRestriccionesEstudiante` en emisión de documentos, retiro, Confirmar renovación y wizard.

## Parte 3: educación de adultos sin apoderado
### Decisiones (no re-decidir)
1. **Lista parametrizable, hoy solo 12146 y 1507.** Fuente única `backend/adultos_sin_apoderado.py` (defecto `("12146","1507")`). Para agregar un colegio sin tocar código: variable `RBD_ADULTOS_SIN_APODERADO` (coma-separada) en `backend/.env` y reiniciar. El frontend la lee de `GET /config/adultos-sin-apoderado` (`config/adultosSinApoderado.ts`). Ningún otro colegio cambia de comportamiento.
2. **El alumno es su propio apoderado titular.** Para que SIMPLE acepte su RUN sin tocar la Edge Function `sync-matricula` (steering 05), `asegurar_apoderado_propio` registra al alumno como apoderado titular (misma persona: RUN, nombres, domicilio, correo) y lo enlaza en `estudiante.id_apoderado_principal`. No pisa un titular existente. Parentesco: **«Otro»**, valor del catálogo (`PARENTESCO_ESTUDIANTE`); no hay bypass de `validar_parentesco`.
3. **El apoderado y el suplente son opcionales** en esos colegios (wizard, ficha, Confirmar renovación y `ModalFaltantes`), sin exigir parentesco ni documento de tutor.
4. **Firma**: en SIMPLE firma el propio alumno con su Clave Única; la ficha de firma manual (papel) muestra la firma del/la estudiante en lugar de la del apoderado (`pdf_ficha_firma_manual.py`).
5. **Calidad del dato** (`dashboard_service`): no se penaliza la ausencia de apoderado en esos RBD (`sql_rbd_sin_apoderado`).
6. Sin migración ni cambio de esquema; no cambia roles ni permisos.

## ORDEN DE DESPLIEGUE (migración ANTES del restart; NO aplicada)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/python apply_restriccion_persona_migration.py            # DRY-RUN, revisar
./venv/bin/python apply_restriccion_persona_migration.py --apply
# opcional, para sumar colegios de adultos: RBD_ADULTOS_SIN_APODERADO=12146,1507,<otro> en backend/.env
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Requisito previo: `apply_auditoria_registro_migration.py`. Sin la migración el sistema funciona (restricciones: 503 al escribir, sin alertas al leer).

## DRY-RUN y verificaciones pendientes
1. `apply_restriccion_persona_migration.py` DRY-RUN contra la BD real (el del desarrollo pasó; repetir en el servidor) y luego `--apply`.
2. Con la migración aplicada: registrar una restricción de prueba en un alumno de prueba, verificar banner, ícono de grilla, avisos, fila en `restriccion_persona_acceso` al abrir el detalle y el documento, y 404 desde otro colegio.
3. Adultos: matricular un alumno de prueba en 12146 y 1507 sin apoderado, confirmar que queda con titular propio (parentesco «Otro») y que la ficha de firma manual lleva la firma del estudiante. **No probado contra SIMPLE real**: confirmar con una firma real.

## Pendientes
- El dueño definirá qué otros colegios de adultos se suman (variable de entorno).
- Notificar a otros perfiles cuando se registra o revoca una restricción (hoy solo alerta en pantalla).
- Revisión jurídica del tratamiento de datos de órdenes judiciales (dato sensible).
