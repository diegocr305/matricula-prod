# Gestión documental (actas, memorándum, verificador público y documentos institucionales)

Estado: IMPLEMENTADO en la rama `gestion-documental`. La migración `apply_gestion_documental_migration.py` NO está aplicada
(la ejecuta el dueño en el deploy); solo se corrió en DRY-RUN. Hasta aplicarla, `/gestion-documental/*` responde 503 nombrando el script,
los certificados siguen emitiéndose con el código legado `VLP-` y `/publico/verificar` solo valida códigos `VLP-`.
Todo vive en el schema `matriculas`.

## Qué incluye
- **Motor único** `matriculas.documento` para actas y memorándum (el tipo define el esquema de `contenido` JSONB). Tipos: `acta_entrevista_apoderado`,
  `acta_consejo_profesores`, `acta_reunion_apoderados`, `acta_consejo_escolar`, `acta_compromiso`, `memorandum`.
- **Firma** con la OTP del Mineduc (reutiliza `services/firma_service.verificar_firma`, steering 24), solo por la vía Mineduc: el respaldo TOTP NO firma documentos (el cierre es inmutable y no hay ratificación; via=totp_rgm responde 422). El respaldo sigue vigente solo para la asistencia (steering 24).
- **Verificador público** `/verificar` (sin sesión) y registro de certificados con código `RGM-XXXX-XXXX-XXXX`.
- **Certificados rediseñados** (matrícula, retiro, cambio de curso, comprobante): logo E02 al pie, QR, sello «Firma electrónica simple», negritas, «Dirección» y nombre del establecimiento, sin marca de agua.
- **Correos HTML** multipart con logo SLEP por CID (`services/email_html.py`); todos salen por `correo_limitador.enviar`.
- **Seguimiento de acuerdos** de actas.

## Modelo de datos y metadatos mínimos
Tablas (migración aditiva, RLS, `fn_auditoria_registro`, trigger `fn_documento_inmutable`): `documento`, `documento_firmante`, `documento_destinatario`,
`documento_acceso`, `documento_evento` (bitácora append-only), `documento_acuerdo`, `documento_folio_contador`, `documento_verificacion`.
Metadatos mínimos por documento: identificador (id + folio), tipo, fecha, autor (redactor), firmantes, estado, huella (`huella_contenido`, `huella_pdf`), versión.
`documento.id_estudiante` queda NULL en V1 (preparación del expediente, ver más abajo).
Código: `backend/reglas_documental.py` (reglas puras), `services/documento_gestion_service.py`, `services/documento_repo.py`,
`services/pdf_documento_service.py`, `services/pdf_institucional.py`, `services/verificacion_publica_service.py`, `services/limitador_publico.py`,
`routers/gestion_documental.py` (`/gestion-documental`), `routers/publico.py` (`/publico/verificar`).

## Flujo y estados
`borrador` -> `en_firma` -> `firmado` (cerrado, inmutable). `en_firma` -> `rechazado` (cualquier firmante, con motivo).
`borrador|en_firma|firmado` -> `anulado` (solo Director/a del colegio, con motivo). `en_firma` bloquea el contenido; el redactor puede retirar de firma a borrador si nadie firmó.
Un `rechazado` o `anulado` no se reabre: no se duplica desde el sistema: el redactor crea un borrador nuevo y copia el contenido (no existe endpoint de duplicar). Un borrador solo lo ve su redactor.
- **Folio**: se asigna al enviar a firma (los borradores no consumen folio, sin huecos). Contador atómico `documento_folio_contador (id_establecimiento, anio, tipo)`
  con `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`. Formato `{SIGLA}-{RBD}-{AÑO}-{NNNN}`: `ACT-ENT-1520-2027-0001`, `MEM-1520-2027-0003`.
- **Cierre** (al firmar el último firmante, en una transacción): estado `firmado`, `huella_contenido` (SHA-256 de JSON canónico), PDF final con sello y QR,
  `huella_pdf`, PDF a `storage_service` (`documentos/{rbd}/{anio}/{folio}.pdf`), código público, evento de bitácora. El trigger SQL impide UPDATE de
  contenido, huellas, folio, tipo y colegio con estado `firmado` o `anulado`.
- **Firmantes**: personas del mismo colegio con rol que firma (`roles.puede_tomar_asistencia`: Colegio, Matriculador, Docente_Jefe) y RUN en `firma_docente_perfil`.
  Por defecto redactor + Director/a (si es el mismo, firma solo él). Se validan al enviar a firma (422 con quienes no tienen RUN). El código se verifica FUERA de la transacción de escritura.
  Un código incorrecto responde 422, nunca 401 (el frontend cierra sesión ante cualquier 401).
- **Adenda**: documento nuevo con `id_documento_origen` y `es_adenda`, mismo flujo, solo desde un original `firmado`. Folio `<folio origen>-A1`, `-A2` (no consume folio de tipo). El PDF cita folio, código y huella del original.
- **Anulación y retención**: nada se borra salvo un borrador sin folio (por su redactor). Un anulado conserva contenido y PDF; el verificador lo muestra «anulado».
- **Acuerdos**: al cerrar el acta cada acuerdo (responsable, plazo) se copia a `documento_acuerdo`; `GET /gestion-documental/acuerdos` y marcar cumplido (responsable o Director/a).

## Permisos y visibilidad
Pestaña `documentos` (`roles.TAB_DOCUMENTOS`, espejo en `roles.ts`; NO está en `PESTANAS_SIN_ALCANCE`: Matriculador y Docente_Jefe acotados usan el módulo, los documentos son por colegio).
Crear: Colegio, Matriculador, Docente_Jefe. Firmar: los mismos. Anular: solo Colegio (Director/a). Visualizador_Colegio lee.
- Colegio ajeno: 404 uniforme («Documento no encontrado.»).
- **No sensible**: lo ve todo funcionario del colegio con la pestaña.
- **Sensible** (casilla «documento sensible»): solo redactor, firmantes, destinatarios internos, accesos explícitos y el Director/a.
- **Nivel central** (UATP, Planificacion_SLEP, Visualizador_SLEP, admin_slep): NO ve nada por defecto. Solo ve lo compartido mediante `documento_acceso` (por usuario o por rol central),
  concedido por el Director/a o un destinatario interno. `documento_acceso` es el punto de extensión para reglas finas futuras.
- Todo acceso (ver, descargar, compartir, revocar) queda en `documento_evento` y en la auditoría. La bitácora la leen solo redactor y Director/a.

## Distribución de memorándum
Memorándum firmado: `POST /{id}/distribuir`. No sensible: correo HTML con PDF adjunto (hasta 5 MB) a internos y externos, en segundo plano vía `email_service` -> `correo_limitador`.
Sensible: solo destinatarios internos y sin adjunto (el correo pide ingresar al sistema, enlace `{FRONTEND_URL}/documentos/{id}`); con un destinatario externo responde 422.
Las descargas internas pasan por un endpoint autenticado que transmite el PDF; no hay enlaces públicos de descarga.

## Verificador público
`GET /publico/verificar?codigo=` sin autenticación, y la página `/verificar` del frontend (fuera del Layout, lee `?c=` del QR).
- Código mal formado o inexistente: misma respuesta (HTTP 200, `valido=false`, mismo mensaje y cuerpo): sin enumeración.
- Límite de tasa por IP en memoria (15/min y 120/hora, tope global 600/min; 429 con `Retry-After`). IP desde `CF-Connecting-IP`, luego `X-Real-IP`, luego `request.client.host`.
- Cabeceras `Cache-Control: no-store` y `X-Robots-Tag: noindex, nofollow`. Nunca 401.
- Datos mínimos: tipo, colegio, fecha de emisión, estado (vigente/anulado), huella y, solo en certificados, iniciales del alumno. Los códigos legados VLP- devuelven solo válido, estado y tipo (sin colegio ni iniciales). Un documento sensible solo devuelve `valido`, `estado` y huella.
- `GET /documentos/verificar?rut&codigo` (devuelve el PDF) sigue existiendo, con 404 uniforme y el mismo limitador, pero ya no tiene UI.
- Limitaciones: el código legado `VLP-` tiene solo 24 bits (mitigado por el limitador; no expone colegio ni iniciales); el limitador es por proceso (un solo uvicorn). CF-Connecting-IP y X-Real-IP solo se aceptan si la conexión llega de 127.0.0.1 (Nginx); una conexión directa usa su IP de socket.

## Correos y PDF
- `services/email_html.py`: `EmailMessage` multipart/alternative (texto + HTML), logo por CID, colores #25306B/#006BB9/#FF1D3D, pie con tecnologia@slepvalparaiso.cl y aviso de correo automático. Migradas las 9 funciones de `email_service.py`; PIN y prueba siguen urgentes.
- PDF con reportlab (QR con `reportlab.graphics.barcode.qr`, sin dependencias nuevas). Logo E02 en `backend/static/logo-valparaiso-linea-negro.png` y `frontend-matriculas/public/images/`.
- **Punto de extensión del logo por establecimiento**: `pdf_institucional.logo_establecimiento(id_establecimiento)` devuelve hoy `None` (se usa el logo genérico del SLEP). Para usar el logo de cada colegio, devolver su ruta/bytes ahí.
- La fecha del sello del pie es la de generación del PDF final.
- Muestras con datos ficticios: `python produccion/generar_muestras_documentos.py <carpeta> --png` (sin BD ni correo; salidas no versionadas).

## Marco legal
Ley 21.180 (Transformación Digital del Estado), Ley 19.799 (documentos electrónicos y firma electrónica; aquí firma electrónica **simple**), Ley 19.880 (procedimiento administrativo) y la norma técnica de documentos y expedientes electrónicos:
**Decreto 10 de 2023 del Ministerio Secretaría General de la Presidencia** (promulgado 19-may-2023, publicado 17-ago-2023, Diario Oficial 43629), verificado en el XML de bcn.cl (idNorma 1195123,
«Establece norma técnica de documentos y expedientes electrónicos para la gestión de procedimientos administrativos»). El Decreto 7 es la norma de seguridad de la información y ciberseguridad (no es esta). Constante `reglas_documental.NORMA_TECNICA`.
La leyenda del pie de los PDF usa hoy la referencia genérica a esa norma; puede citar «Decreto 10 de 2023 (SEGPRES)».
**La validez jurídica de la firma electrónica simple para cada tipo de documento debe confirmarla el área jurídica del SLEP.**

## Preparación del expediente del estudiante (V2, no implementado)
`documento.id_estudiante` (NULL en V1) permitirá vincular documentos a un alumno. En V2: tabla `expediente` (documentos ordenados, foliación e índice electrónico del expediente según la norma técnica). Hoy solo está documentado.

## Decisiones (no re-decidir)
1. Cualquier funcionario con escritura crea y envía a firmar; firman redactor + Director/a (más los que se agreguen).
2. Memorándum externo se firma igual que uno interno: firma solo el remitente; los destinatarios no firman.
3. Formato de folio `{SIGLA}-{RBD}-{AÑO}-{NNNN}`; la adenda agrega `-A{n}`.
4. Los asistentes externos (apoderados) constan como texto y no firman en el sistema; su firma en papel se adjunta fuera de V1.
5. Retención: nada se borra (salvo un borrador sin folio); anulado conserva el PDF.
6. Sin enlaces públicos de descarga; el verificador solo confirma autenticidad.
7. El nivel central no ve documentos por defecto: solo lo compartido.
8. Logo institucional genérico del SLEP; el logo por establecimiento queda como extensión.

## Pendientes
- Aplicar la migración y probar el flujo completo contra una BD con ella (el SQL de `documento_repo.py` y el trigger solo se probaron con DRY-RUN del DDL y repositorio en memoria).
- Ratificación de firmas de respaldo en documentos: no aplica, el respaldo TOTP no firma documentos.
- Correo de memorándum sensible: lleva solo folio, remitente y botón al sistema (sin materia, cuerpo ni código).
- Auditoría: documento, documento_destinatario y documento_acuerdo usan fn_auditoria_registro(..., 'ocultar') (solo nombres de campo, no el contenido).
- Un certificado reutiliza su código si se emite el mismo día, con el mismo tipo y los mismos datos. «Vigente» en el verificador significa emitido por el sistema y no anulado; no informa la situación actual del alumno.
- Un funcionario que nunca inició sesión no existe en `usuario` y no puede ser firmante.
- Expediente electrónico V2; logo por establecimiento; confirmación jurídica de la firma electrónica simple.

## ORDEN DE DESPLIEGUE (migración ANTES del restart)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/python apply_gestion_documental_migration.py          # DRY-RUN
./venv/bin/python apply_gestion_documental_migration.py --apply
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Requisitos previos: `apply_auditoria_registro_migration.py` y `apply_firma_docente_migration.py` aplicadas; `FRONTEND_URL` definido en `backend/.env` (el QR apunta a `{FRONTEND_URL}/verificar?c=<codigo>`).

## Nginx: IP real para el limitador del verificador
El backend solo confía en `CF-Connecting-IP` / `X-Real-IP` cuando la conexión viene de 127.0.0.1. En el server block de matricula, antes del `location /api/`:
```
# rangos de https://www.cloudflare.com/ips-v4 y ips-v6 (uno por línea)
set_real_ip_from 173.245.48.0/20;   # ... resto de rangos de Cloudflare
real_ip_header CF-Connecting-IP;
location /api/ {
    proxy_set_header X-Real-IP $remote_addr;    # IP ya resuelta por real_ip
    proxy_set_header CF-Connecting-IP $remote_addr;
    proxy_pass http://127.0.0.1:8000/;
}
```
Así una cabecera enviada por el cliente nunca llega al backend sin pasar por Nginx. Validar con `sudo /opt/bitnami/nginx/sbin/nginx -t` antes de reiniciar.
## Cambios de dic 2026 (rgm-mejoras)
- **Certificado adjunto al correo de matrícula firmada** (steering 05 y 26): el PDF lleva código `RGM-` y QR registrados en `documento_verificacion`; verificable en `/verificar`.
- **Anulación**: al anular una matrícula, sus certificados registrados en `documento_verificacion` pasan a `anulado` en la misma transacción (si la tabla existe) y el verificador los muestra como anulados. Los códigos legados `VLP-` no se tocan.
- **Texto legal definitivo** del aviso y página pública `/terminos`: ver steering 02 y 26. El marco normativo del texto coincide con el de este documento (Ley 21.180, Ley 19.799, Ley 19.880, Decreto 10/2023).
- Nota de revisión: el texto legal (aviso, términos y política de privacidad) es un BORRADOR redactado como «este sistema se rige por / se ajusta a» y debe ser revisado por el área jurídica del SLEP antes de darse por definitivo. No afirma certificaciones.

## Sello, RBD, logo y certificado de alumno regular (rama certificado-sello-rbd)
- **Diseño**: el logo E02 pasó del pie al **encabezado, arriba a la derecha** (reemplaza el texto «SERVICIO LOCAL DE EDUCACIÓN PÚBLICA VALPARAÍSO / Ministerio de Educación · Gobierno de Chile»); el logo Mineduc sigue a la izquierda, ambos centrados en la misma altura (`pdf_institucional.dibujar_encabezado`). El pie ya no tiene logo.
- **Sello circular de firma electrónica simple** (`backend/static/sello-firma-electronica-simple.png`, 600x600, fondo transparente, derivado del PNG del dueño): ~94 pt (3,3 cm) centrado sobre la línea de «Dirección» en certificados de matrícula, retiro y cambio de curso (`dibujar_sello_circular`); en el comprobante de ingreso va al pie del contenido; en actas y memorándum va a la derecha de la tabla de firmas con la leyenda «Establecimiento · RBD». Solo se dibuja si el documento tiene código (no en vista previa).
- **RBD**: título «LICEO ... · RBD 1520», cuerpo, ficha resumen (curso, año, establecimiento) y bloque de firma «Dirección · Liceo ... · RBD 1520» (`pdf_institucional.con_rbd`). Las actas y memorándum lo llevan bajo el nombre del colegio.
- **Regla de emisión del certificado de alumno regular** (solo tipo `MATRICULA`; `reglas_certificado_regular.py`, servicio `certificado_regular_service.py`):
  1. Fecha de habilitación = fecha fijada por el colegio para ese año, si no, hito `inicio_clases` del calendario (steering 21) según el régimen del colegio.
  2. Desde esa fecha: «Alumno (a) Regular». Años anteriores al actual: siempre regular.
  3. **Antes** (decisión: lo normativamente más seguro es no afirmar la condición de regular antes de que comience el año escolar, pero tampoco dejar a la familia sin respaldo): por defecto se emite el **Certificado de matrícula** «matriculado para el año escolar AAAA» sin la frase «Alumno Regular» y con la fecha desde la que podrá emitirse el de alumno regular. El colegio puede elegir **bloquear** (409 con mensaje claro).
  4. Sin calendario cargado ni fecha del colegio: año futuro = «antes de inicio» con aviso; año en curso = regular con aviso (no hay base para bloquear).
  5. La variante queda en el código: la huella incluye `variante` solo si es anticipada; el verificador regenera el PDF con la fecha de emisión del código (`verificacion_publica_service.fecha_emision`), así un certificado emitido en febrero no cambia de texto en marzo.
- **Configuración** `matriculas.certificado_regular_config (id_establecimiento, anio)`: `fecha_habilitacion`, `antes_de_inicio` (`certificado_matricula`|`bloquear`), `envio_automatico`. Migración `apply_certificado_regular_migration.py` (DRY-RUN por defecto, `--apply`; **NO aplicada**). Sin la tabla se usan los valores por defecto y guardar responde 503 nombrando el script. API `/certificado-regular`: `GET/PUT /config` (lectura cualquier perfil con la pestaña de matrículas de su colegio; escritura Director/a y TI), `GET /estado-matricula/{id}` (lo usa el modal de emisión). UI: Libro de clases > Calendario y cursos > «Certificado de alumno regular» (muestra desde qué fecha se habilita) y aviso en el modal de emisión.
- **Envío por correo**: `POST /documentos/emitir` acepta titular y/u otro correo (validados, sin repetidos, 422 si alguno es inválido), en segundo plano, con la plantilla HTML institucional (`email_service.enviar_certificado_matricula`: logo SLEP, PDF adjunto con QR y código, botón de verificación, sin datos de salud ni RUN en el cuerpo) y siempre por `correo_limitador`. Cada envío queda en `auditoria_exportacion` (`tipo_exportacion='envio_certificado'`, formato `correo`; en `filtros`: matrícula, tipo, destinatarios, resultado, automático; usuario y fecha en la fila).
- **Envío automático** (decisión: significa «al emitir»; NO se implementa envío masivo al inicio de clases): con la opción activa (configuración del colegio, o bandera `CERTIFICADO_ENVIO_AUTOMATICO` si el colegio no tiene fila; **apagado por defecto**) al emitir el certificado de matrícula se agrega el correo registrado del titular aunque no se indiquen destinatarios. No se repite el envío al mismo correo el mismo día (bitácora) además del dedupe de 10 minutos del limitador. Si algún día se pide un envío masivo, debe ser manual por Director/a, con vista previa.
- **Despliegue**: `apply_certificado_regular_migration.py` (DRY-RUN, luego `--apply`) antes del restart; no hay variables obligatorias nuevas (`CERTIFICADO_ENVIO_AUTOMATICO` es opcional). Muestras: `python produccion/generar_muestras_documentos.py <carpeta> --png`.
- **Tope de destinatarios del envío manual**: `POST /documentos/emitir` admite como máximo 3 destinatarios (el titular y hasta 2 correos adicionales; `reglas_certificado_regular.MAX_DESTINATARIOS_CERTIFICADO`, cuenta también el titular agregado por envío automático). Si se excede responde 422. Espejo en `useModalEmisionDocumento.ts`.

## Editor de texto enriquecido (Tiptap) en actas y memorándum (rama ux-ayuda-tiptap)
Estado: IMPLEMENTADO en la rama `ux-ayuda-tiptap`. Sin migración: el formato vive dentro del `contenido` JSONB existente.
- **Editor**: Tiptap 3 (licencia MIT), solo paquetes del registro público de npm: `@tiptap/react`, `@tiptap/pm`, `@tiptap/starter-kit` (negrita, cursiva, subrayado, títulos, listas, deshacer/rehacer), `@tiptap/extension-table` y `@tiptap/extension-placeholder`. Enlaces desactivados. Corre 100% en el navegador: no hay Tiptap Cloud, colaboración, extensiones Pro, IA, conversión ni claves o cuentas; el contenido solo viaja a nuestro backend. Componente `features/documentos/gestion/components/EditorTexto.tsx` (barra en español: Negrita, Cursiva, Subrayado, Título, Subtítulo, listas, tabla simple con +/- fila y columna, Deshacer, Rehacer).
- **Campos con editor**: `temas[].desarrollo`, `observaciones` (actas) y `cuerpo` (memorándum). Título del tema, acuerdos y motivo de adenda siguen siendo texto simple. La adenda se edita con el mismo editor.
- **Plantillas por tipo de acta** (`plantillasActa.ts`): al crear un acta, los temas llegan con sus secciones ya armadas (entrevista, consejo de profesores con tabla, reunión de apoderados, consejo escolar, compromiso); el memorándum parte con un saludo. Se reemplazan al cambiar el tipo solo si el redactor no escribió desarrollo.
- **Formato guardado**: HTML dentro de los mismos campos y la marca `contenido.formato_texto = "html"`. **Compatibilidad**: un documento sin la marca es texto plano (como antes): se muestra y se imprime escapado, sin interpretar etiquetas, y no se modifica. Al editarlo, el editor convierte el texto plano a párrafos y guarda con la marca. Una marca distinta de `html` se elimina y `validar_contenido` la rechaza.
- **Sanitización (servidor, `services/texto_rico.py`)**: lista blanca. Etiquetas `p, br, strong, em, u, h2, h3, ul, ol, li, blockquote, table, thead, tbody, tr, th, td, a` (alias b, i, h1, h4-h6, div). Único atributo permitido: `a[href]` con http, https o mailto (rel fijo). Sin `style`, `class`, `id`, `on*`, `data-*`, `src`; sin imágenes ni iframes; `script`, `style`, `svg`, etc. se descartan con su contenido; `javascript:`, `data:` y esquemas con espacios o control se eliminan. Se aplica (1) antes de guardar (`_validar_borrador`: crear, editar, adenda), (2) al entregar el documento (`_doc_publico`) y (3) antes de generar el PDF. Es idempotente, así la huella no cambia. El cliente aplica una segunda barrera (`textoRico.ts`) al mostrar.
- **Límites**: 20.000 caracteres de HTML por campo enriquecido (`texto_rico.MAX_HTML`); el texto plano mantiene 5.000. Un cuerpo de memorándum sin texto visible (`<p></p>`) cuenta como vacío al enviar a firma.
- **PDF** (`pdf_documento_service.py`): reproduce párrafos, negrita, cursiva, subrayado, títulos, listas (anidadas), citas y tablas simples (fila de encabezado repetida); enlaces solo como texto con enlace seguro. Mantiene sello circular de firma electrónica simple (600 px), QR, código, RBD y leyenda. La huella sigue siendo SHA-256 del JSON canónico del `contenido` guardado (ya sanitizado).
- **Bloqueo e inmutabilidad**: sin cambios. El editor solo se abre en `borrador` (`permisos.editar`); `en_firma`, `firmado`, `rechazado` y `anulado` bloquean el contenido y el trigger SQL protege el `firmado`.
- **Muestras**: `python produccion/generar_muestras_documentos.py <carpeta> --png` genera además `acta_rica.pdf` (contenido ficticio con formato, dos páginas; `generar_rica`). Tests: `backend/tests/test_texto_rico.py`.
- **Pendientes**: imágenes y enlaces en el editor (hoy no se permiten); combinar celdas de tabla; revisión de los PDF antiguos no es necesaria (se imprimen como antes).
