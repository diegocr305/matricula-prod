# Integración con el web service SIGE (Mineduc, interoperabilidad)

Estado: IMPLEMENTADO en la rama `sige-ws` como cliente listo para usar. NO hay credenciales ni acceso a la red de
Mineduc: el convenio está en trámite en SECREDUC. Todo se probó con respuestas simuladas (pytest, sin red). La
migración de la bitácora NO está aplicada. Cuando lleguen las credenciales solo se configuran variables de entorno.

> Los documentos fuente (`csv pruebas/libro-digital/sige-web-service/Especificaciones - WS SIGE.pdf` y
> `Orientaciones IO - WS SIGE.pdf`) son de **2017**. Los namespaces, las URLs, el WSDL y el XSD pueden haber
> cambiado. Pedir a **interoperabilidad@mineduc.cl** el WSDL/XSD vigente y las URLs de certificación y producción
> antes de la prueba técnica. Por eso las URLs y los namespaces son configurables (`SIGE_WS_URL_*`, `SIGE_WS_NS_*`).

## Qué incluye
- Cliente SOAP en `backend/services/sige_ws/`: `xml_builders.py` (un sobre por operación, lxml, valores escapados),
  `xml_parsers.py` (parser endurecido, sin entidades ni red), `codigos.py` (tablas de códigos con glosa),
  `errores.py` (errores tipados), `cliente.py` (semilla, timeouts, reintento), `asistencia_envio.py` (armado del
  envío desde `asistencia_diaria`) y `servicio.py` (casos de uso y bitácora).
- Tabla `matriculas.sige_envio` (bitácora) y migración `backend/apply_sige_envio_migration.py` (DRY-RUN por defecto).
- Endpoints `/sige/*` solo TI (`security.requiere_ti`): cualquier otro perfil recibe 403.
- Pestaña "Integración SIGE" dentro de "Usuarios y perfiles" (solo TI): estado, probar conexión, envío de un día y bitácora.
- Script `backend/produccion/15_validar_alumnos_sige.py` (validación en lote contra ValidaAlumnoSige).

## Operaciones del servicio (spec 2017)
| Operación | Elemento de entrada | Respuesta | URL de certificación (defecto) |
|---|---|---|---|
| getSemillaServicios | `EntradaSemillaServicios` (ClienteId, ConvenioId, ConvenioToken) | `ValorSemilla` | `http://certificacion.mineduc.cl/semilla` |
| getValidación | `EntradaValidaAlumnoSige` (Run numero/dv, Nombres, ApellidoPaterno, ApellidoMaterno, Semilla) | `ExisteFichaAlumno` 1..7 | `.../validaAlumno` |
| addTipoEnsenanza | `EntradaAddTipoEnsenanzaSige` | `CodigoRespuestaTipoEnsenanza` 1..7 | `.../tipoEnsenanzaSige` |
| addCurso | `EntradaAddCursoSige` | `CodigoRespuestaCurso` 1..7 | `.../cursoSige` |
| addAsistencia | `EntradaAddAsistenciaSige` | `CodigoRespuestaAsistencia` 1..7 + `CodigoEnvioAsistencia` | `.../asistencia` |
| getReporteEnvioAsistencia | `EntradaGetReporteEnvioAsistenciaSige` (RBD, CodigoEnvioAsistencia, Semilla) | `CodigoRespuestaReporteEnvioAsistencia` 1..10 | `.../asistencia` (misma URL) |

Namespaces del PDF: `http://wwwfs.mineduc.cl/Archivos/Schemas/` (semilla y valida alumno) y
`http://dido.mineduc.cl/Archivos/Schemas/` (tipo de enseñanza, curso, asistencia, reporte). El PDF no indica
`SOAPAction`: se envía vacío (`""`). Si el WSDL vigente lo exige, es un cambio en `cliente._post`.
Códigos: la semilla caducada es 6 en las tablas de validación y operaciones, y 9 en la del reporte.

## Variables de entorno (solo nombres; los valores van en `backend/.env` del servidor, nunca en el repo)
| Variable | Uso |
|---|---|
| `SIGE_WS_AMBIENTE` | `certificacion` (defecto) o `produccion`. |
| `SIGE_WS_CLIENTE_ID`, `SIGE_WS_CONVENIO_ID` | Enteros mayores que 0 del convenio. |
| `SIGE_WS_CONVENIO_TOKEN` | Clave del convenio. Secreto. |
| `SIGE_WS_URL_SEMILLA`, `SIGE_WS_URL_VALIDA_ALUMNO`, `SIGE_WS_URL_TIPO_ENSENANZA`, `SIGE_WS_URL_CURSO`, `SIGE_WS_URL_ASISTENCIA`, `SIGE_WS_URL_REPORTE_ASISTENCIA` | Override por servicio. Vacío = defecto de certificación. En `produccion` NO hay defecto: si falta una, la integración cuenta como no configurada. |
| `SIGE_WS_NS_FS`, `SIGE_WS_NS_DIDO` | Override de los namespaces XML. |
| `SIGE_WS_TIMEOUT_S` (20), `SIGE_WS_PAUSA_S` (0.5) | Timeout de lectura y pausa entre llamadas en lote. |

Sin `SIGE_WS_CLIENTE_ID`, `SIGE_WS_CONVENIO_ID` y `SIGE_WS_CONVENIO_TOKEN` (y las URLs del ambiente) toda ruta que
llama a SIGE responde 503 "Integración SIGE no configurada." `GET /sige/estado` responde siempre y solo informa si
cada variable está definida, nunca su valor. Credenciales y semillas no se guardan en BD, logs, errores ni respuestas.

## Comportamiento del cliente
- La semilla vive en memoria del proceso (una instancia compartida). Ante el código de semilla caducada se renueva
  UNA vez y se repite la llamada; un segundo código 6 lanza `SigeSemillaCaducada` (502).
- Timeout (conexión, lectura) configurable. Reintento acotado: hasta 2 reintentos con espera creciente, solo ante error
  de red o HTTP 5xx. Los códigos de negocio nunca se reintentan. HTTP 4xx no se reintenta.
- Un reintento tras un timeout de lectura de `addAsistencia` podría repetir un envío ya recibido. Es aceptable: la
  asistencia es por curso y fecha y SIGE la procesa off-line; cada envío queda en la bitácora con su `CodigoEnvioAsistencia`.
- Errores: red/HTTP/XML inválido/semilla caducada -> 502; no configurado -> 503; día no enviable o fecha fuera del mes -> 422.

## Decisiones de diseño
- **Fechas**: `YYYY-MM-DD` sin hora (formato impreso en los ejemplos del PDF), en `xml_builders.formatear_fecha()`.
  Horarios `HH:MM:SS`, `00:00:00` si no hay dato. Un test fija el formato; cambiarlo es una línea.
- **Mes en curso**: SIGE solo acepta el año y mes escolar en curso. `asistencia_envio.validar_fecha_mes_en_curso`
  rechaza (422) cualquier fecha fuera del mes de hoy. Nunca se envía un día no lectivo ni un día sin asistencia tomada
  (`asistencia_diaria_curso`, `id_bloque = 0`). El curso debe tener letra (SIGE la exige) y ser del año de la fecha.
- **Alumnos con IPE**: el servicio solo define `Run` (numero + dv). Un valor que no pase el validador de RUN
  (IPE, DV incorrecto, vacío) NO se envía nunca ni con un RUN inventado: se omite, se cuenta (`omitidos_sin_run`) y
  queda en el texto de la bitácora. El script 15 hace lo mismo y los cuenta aparte.
- **Alumnos sin registro**: un alumno del curso sin fila en `asistencia_diaria` no se envía; se cuenta como `sin_registro`.
- **Grano del envío**: RBD + tipo de enseñanza + grado + fecha, con todas las letras en `Cursos/Curso/LetraCurso`.
  Un envío por grado; `POST /sige/asistencia/enviar` acepta un curso o todos los de un colegio y agrupa solo.
  Un curso rechazado (no lectivo, no tomado) no impide enviar los demás; se informa en `rechazados`. Si se pide un
  curso suelto y no se puede enviar, responde 422 con el motivo.
- **Tipos de enseñanza y cursos** (`addTipoEnsenanza`, `addCurso`): el cliente y los endpoints existen y están probados,
  pero NO se envían automáticamente. `POST /sige/tipos-ensenanza/enviar` y `POST /sige/cursos/enviar` son `dry_run=true`
  por defecto (muestran qué enviarían). El sistema no guarda la resolución de autorización: TI la indica en cada llamada.
  `addCurso` omite (y lista) los cursos sin `jornada` o sin RUN válido de profesor jefe; nunca se inventan (steering 21).
  Hay que enviarlos antes que la asistencia: son necesarios para la aprobación técnica.
- **Bitácora**: `sige_envio` guarda operación, RBD, colegio, curso (solo si el envío es de un curso), fecha, código y
  glosa de respuesta, `codigo_envio`, estado del reporte, mensajes (conteos y mensajes de validación de SIGE) y el
  usuario (siempre del JWT). Un fallo de red también deja fila (sin código de respuesta).

## ORDEN DE DESPLIEGUE (migración ANTES del restart)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/python apply_sige_envio_migration.py             # DRY-RUN, revisar
./venv/bin/python apply_sige_envio_migration.py --apply
# Cuando lleguen las credenciales: agregar las SIGE_WS_* a backend/.env (chmod 600)
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Requisitos previos: `apply_auditoria_registro_migration.py` y las migraciones del libro de clases (steering 21).
Sin credenciales todo sigue funcionando: la pestaña muestra "Integración SIGE no configurada" y las rutas responden 503.

## Cómo ejecutar la prueba cuando lleguen las credenciales (certificación primero)
1. Pedir a interoperabilidad@mineduc.cl el WSDL/XSD vigente y confirmar URLs y namespaces. Ajustar `SIGE_WS_URL_*` y `SIGE_WS_NS_*`.
2. Configurar `SIGE_WS_AMBIENTE=certificacion` y las tres credenciales; reiniciar el backend.
3. Entrar como TI a Usuarios y perfiles > Integración SIGE. "Probar conexión" debe responder correcto.
4. Recorrer el checklist de abajo. Mineduc exige los cinco ítems funcionando en el ambiente de prueba dentro de
   5 días hábiles desde la entrega de las credenciales: dejar los datos de prueba (RBD, alumnos) listos antes.
5. Solo después pasar a `produccion` con las URLs entregadas por Mineduc.

## Checklist de aprobación técnica (5 ítems)
| # | Ítem | Cómo ejecutarlo |
|---|---|---|
| 1 | Autenticación (semilla) | Pestaña "Probar conexión" o `POST /sige/probar-semilla`. Renovación ante código 6 cubierta por el cliente. |
| 2 | Validación de alumnos | `POST /sige/validar-alumno` (un alumno) y `python produccion/15_validar_alumnos_sige.py --apply --establecimiento <id>` (lote; CSV con códigos 2, 4 y 5 en `produccion/salida/`). |
| 3 | Tipos de enseñanza | `POST /sige/tipos-ensenanza/enviar` con `dry_run=false` (datos de la resolución indicados por TI). |
| 4 | Cursos | `POST /sige/cursos/enviar` con `dry_run=false`; revisar antes los `omitidos` (sin jornada o profesor jefe). |
| 5 | Asistencia | Tomar la asistencia de un día lectivo del mes en curso, `POST /sige/asistencia/enviar` (o el botón de la pestaña) y luego "Consultar reporte" hasta ver "procesada". |

## Script 15 (validación en lote)
`python produccion/15_validar_alumnos_sige.py [--anio N] [--establecimiento ID] [--limite N] [--pausa S] [--salida RUTA] [--apply]`.
Sin `--apply` solo lee la base (transacción READ ONLY) y muestra cuántos alumnos y de qué colegios consultaría: no
construye el cliente, no necesita credenciales y no hace llamadas de red. Con `--apply` y sin credenciales termina con
error. Con credenciales consulta uno por uno respetando la pausa y escribe el CSV (`run, nombres, rbd, curso, codigo,
glosa`) con los códigos 2, 4 y 5. No escribe en la base. La carpeta `backend/produccion/salida/` está fuera de git
(datos de menores).

## Pendientes
- Procedimiento definitivo del envío mensual (decisión del dueño: se definirá después). Hoy el envío es manual, por día y por TI.
  Opciones a evaluar: un envío por día lectivo, o un recorrido de fin de mes de los días del mes en curso (SIGE no acepta meses rezagados).
- Confirmar con el WSDL vigente: `SOAPAction`, namespaces, formato de fechas y el nombre exacto del elemento de mensajes de validación
  (el PDF no lo detalla; el parser toma cualquier elemento cuyo nombre contenga "Mensaje").
- Rol/perfil que podría operar el envío además de TI (hoy solo `admin_slep`).
- Integrar el estado del reporte a un aviso en la ficha del colegio y reintentos de envíos con error.
