# Marcha blanca RBD 1520: checklist del dueño

Liceo Bicentenario Marítimo de Valparaíso (RBD 1520, `id_establecimiento` 17). Versión del frontend: `1.2.0-beta.1`.
Basado en los steering 02, 04, 05, 06, 09, 12, 18, 20, 21, 23, 24 y 25. Lo que no está confirmado se marca como **por verificar**.

## 1. Antes del deploy

1. Regenerar los PDF si cambiaron los manuales (el build los copia desde `docs/`, no los genera):
   ```
   python docs/manual_directores/generar_manual_directores.py
   python docs/manual_uatp/generar_manual_uatp.py
   python docs/guia_marcha_blanca/generar_guia_marcha_blanca.py
   ```
2. Confirmar que main incluye esta rama y la de `rgm-mejoras-uatp` (si ya se integró), y que `python -m pytest -q -p no:cacheprovider` pasa en `backend/`.

## 2. Deploy en el servidor

```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/pip install -r requirements.txt
# Migraciones pendientes según los steering 18, 20, 21, 22, 23, 24 y 25: DRY-RUN primero, luego --apply.
# Revisar cuáles ya están aplicadas en producción antes de correr cada una.
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30     # sin ImportError ni advertencias [CORREO] inesperadas
cd ../frontend-matriculas && npm ci && npm run build
ls dist/manuales                                 # deben aparecer los 3 PDF
```
Si falta algún PDF en `docs/`, `npm run build` falla en el paso `prebuild` y lo dice. Los cambios de esta tarea son solo de frontend más documentación: no hay migración de BD propia.

## 3. Variables de `backend/.env` (solo nombres; no pegar valores en documentos)

| Variable | Para qué |
|---|---|
| `ANIO_MATRICULA_SIGUIENTE_ABIERTO=true` | Permite operar el año 2027 (matrícula nueva). Sin ella el sistema responde 422 «el período de admisión aún no está abierto». Reiniciar el backend tras cambiarla. |
| `FRONTEND_URL` | Dominio de producción (`https://matricula.slepvalparaiso.gob.cl`). Los enlaces de correo y el QR de los certificados usan este valor. |
| `CORS_ORIGINS` | Los dominios de producción (steering 04). Sin ella el frontend queda bloqueado. |
| `EMAIL_REMITENTE`, `PASSWORD_APP`, `SMTP_SERVER`, `SMTP_PORT` | Correo saliente. Revisar el estado en Usuarios y perfiles (TI) y enviar el correo de prueba. |
| `CORREO_CONFIRMACION_MATRICULA` | Viene en `false`. Activar solo si se quiere que el apoderado reciba correo de confirmación. Decisión del dueño. |
| `PIN_INGRESO_OBLIGATORIO` | `false` = ingreso solo con aviso de privacidad; `true` = exige PIN de 6 dígitos. Decidir antes de invitar al colegio. |
| `FIRMA_*` | Solo si el colegio usará firma docente de asistencia o documentos (steering 24). `FIRMA_MINEDUC_VALIDOS` sigue por confirmar con una firma real. |

El Client ID de Google debe ser el mismo en backend y frontend (steering 02). Frontend: `VITE_API_URL` y `VITE_GOOGLE_CLIENT_ID` en `.env.production`.

## 4. Datos y accesos del 1520

- [ ] Las pre-matrículas 2027 del 1520 existen con estado «Por renovar» (se generan con `backend/apply_prematricula_2027.py`; DRY-RUN antes de `--apply`, ver `backend/produccion/05_piloto_bicentenario.md`). El piloto anterior dejó datos de prueba 2027: no volver a ejecutar herramientas destructivas sin la orden y el respaldo descritos en el steering 11.
- [ ] Los 11 accesos del 1520 (steering 02) están activos en `acceso_establecimiento` y entran con Google `@slepvalparaiso.cl`. UATP puede ajustarlos en Usuarios y perfiles.
- [ ] Profesores jefes con al menos un curso 2027 asignado (si se les da acceso).
- [ ] Oferta educativa del 1520 registrada (reconocimiento y capacidad por curso) para que los avisos del wizard sean útiles. Es opcional.

## 4b. Activación del proceso 2027 del 1520 (steering 28)
Antes de abrir Admisión Escolar al equipo, el Director/a del 1520 debe completar los cupos y confirmar la estructura. Orden del dueño (cada script: DRY-RUN primero, luego `--apply`; **ninguno está aplicado todavía**):
1. `backend/apply_proceso_anual_migration.py`.
2. `backend/produccion/21_prematricula_anual.py --rbd 1520`: revisar el diagnóstico de pares tipo/grado antes de `--apply`.
3. `backend/produccion/22_sembrar_estructura_1520.py`: deja el borrador de la directora (7° A; 8° A y B; 1° y 2° medio A a E; 3° y 4° medio A a D) sin cupos.
4. `backend/apply_aviso_resuelto_migration.py` (avisos de campana por paso, steering 28) y `backend/apply_solicitud_acceso_migration.py` (solicitudes de acceso del Director/a, steering 20): DRY-RUN primero, luego `--apply`, **ninguna aplicada todavía** y su DRY-RUN contra la BD aún no se ejecutó. Después, `backend/produccion/23_avisos_proceso_anual.py --anio 2027` (DRY-RUN, luego `--apply`) siembra los avisos iniciales. Sin la primera migración el asistente funciona pero la campana no avisa pasos; sin la segunda, la solicitud responde 503 nombrando el script.
Checklist del Director/a con el asistente (secciones 16 y 17 del manual de directores y sección 11 de la guía rápida):
- [ ] Entra a Admisión Escolar y ve el recuadro «Proceso de matrícula 2027» en «En configuración». Pulsa «Continuar configuración» (abre el primer paso pendiente en `/proceso-anual?paso=...`).
- [ ] Paso 1, Cursos y cupos: indica solo la capacidad autorizada de cada curso (máximo de estudiantes de la sala; las vacantes las calcula el sistema), revisa los avisos «agregó de más / de menos» y pulsa «Confirmar estructura».
- [ ] Paso 2, Lista SAE: la lista del 1520 está cargada (steering 27) o declarada «no aplica» con motivo.
- [ ] Paso 3, Régimen del calendario 2027: registrado en Calendario y cursos; vuelve solo al asistente con «Volver al asistente».
- [ ] Paso 4, Reconocimiento oficial (opcional).
- [ ] Paso 5, Revisión y activación: pulsa «Activar proceso 2027» (si está deshabilitado, el texto bajo el botón dice qué falta). UATP recibe un aviso.
- [ ] La campana muestra un aviso por cada paso pendiente y por cada alerta crítica; al completar el paso pasa a «Resueltos».
- [ ] Solicitud de acceso: el Director/a pide a su Encargado/a SAE en «Solicitar acceso para mi equipo» (o desde el paso 2); UATP lo aprueba en Usuarios y perfiles, pestaña «Solicitudes», y el Director/a recibe el aviso en la campana y por correo.
- [ ] Solo después, el dueño define si enciende `PROCESO_ANUAL_EXIGE_ACTIVACION=true` (por defecto `false`: el 1520 no se bloquea) y reinicia el backend.

## 5. Verificación previa (antes de enviar los links)

1. Entrar como Director/a del 1520: aparece «Ayuda y manuales» en el menú y en Inicio, y los tres PDF se abren y descargan.
2. Entrar como UATP: la ayuda muestra primero el manual UATP.
3. En Admisión Escolar 2027 se ve la insignia «Por renovar» y el botón «Confirmar renovación».
4. **Prueba de punta a punta con un apoderado real** (con su consentimiento):
   1. Confirmar la renovación de su pupilo; verificar que pasa a «Pendiente firma» y aparece el QR.
   2. El apoderado abre `https://tramites.slepvalparaiso.gob.cl/login/claveunica?redirect=https://tramites.slepvalparaiso.gob.cl/tramites/iniciar/59`, entra con Clave Única, escribe RUT del alumno y año 2027 y firma religión, Reglamento Interno, entrevistas y uso de imagen.
   3. Verificar que la matrícula pasa a «Firmada» sin intervención y que el apoderado recibió la copia de SIMPLE.
   4. Emitir el certificado, escanear el QR y comprobarlo en `/verificar`.
5. **Por verificar:** que el formulario del trámite 59 en SIMPLE tenga el mismo JS y los mismos nombres de campo que el trámite 27 (`.kiro/prototipos/matricula_post_js.js`) y el mismo `x-simple-token`. Si no, la firma llega con error 401 o 404.
6. Probar un caso de error: RUT de alumno mal escrito (debe dar 404) y firmante distinto del titular o suplente (409).

## 6. Qué observar los primeros días

- Panel de Control (Director/a): cuántas renovaciones están «Por renovar», «Pendiente firma» y «Firmada».
- Estudiantes que quedan en «Pendiente firma» varios días: contactar al apoderado.
- Apoderados sin Clave Única: no existe aún la vía de papel para renovaciones (steering 06, pendiente de validez legal). Anotar los casos y decidir con UATP.
- `sudo journalctl -u matriculas-backend -n 100`: errores 5xx, avisos `[CORREO]`, límites de correo.
- Trazabilidad y Auditoría (TI, UATP): cambios inesperados en fichas.

- Quitar un curso de la estructura con alumnos: el sistema pide elegir el curso destino del mismo grado (steering 28). «Imprimir ficha» (ficha del estudiante) y «Ficha en blanco» (Admisión Escolar) generan el PDF para completar a mano (steering 30).
## 7. Cómo reportar incidencias

El colegio escribe a `tecnologia@slepvalparaiso.cl` con: correo del funcionario, RBD, RUT del estudiante (no la ficha completa), pantalla, qué pulsó y el mensaje que apareció. Accesos y cursos: UATP. Para el dueño: registrar cada incidencia con fecha y resolución en este archivo o en el steering 12.

## 8. Pendientes conocidos (no bloquean la marcha blanca)

- Firma en papel para renovaciones y su validez legal (steering 06).
- URL del PDF firmado de SIMPLE llega vacía (steering 05).
- Badge `estado_firma` en la grilla (steering 05; hoy se ve `estado_renovacion`).
- Rotar secretos expuestos y usar un `SIMPLE_API_TOKEN` propio (steering 02 y 05).
