# Admisión SAE: lista de resultados y reglas defensivas de matrícula

Estado: IMPLEMENTADO en la rama `sae-admision` (FEAT-001 a FEAT-003). La migración `apply_sae_admision_migration.py` y la carga de la lista **NO están aplicadas** (solo pruebas con cursores simulados y el parser contra el archivo real, sin BD). Todo vive en el schema `matriculas`. Hasta aplicar la migración el sistema se comporta como antes (sin lista = comportamiento actual).

## Origen del pedido
La directora del RBD 1520 pidió que el sistema impida matricular a quien el Sistema de Admisión Escolar (SAE) no asignó a su colegio: un alumno nuevo que no postuló, o uno propio que figura «alumno se va», no se puede matricular y hoy el colegio debe explicárselo al apoderado en persona.

## Fuente y formato del archivo
- Archivo de resultados del SAE por colegio, fuera de git: `csv pruebas/libro-digital/lista-sae/ListaResultadoAdmision1520_Año_2027 (6).xlsx`. NO se versiona ni se copia al repo.
- **RBD y año salen del nombre del archivo** (`...Admision1520_Año_2027...` = 1520 / 2027). Sin ellos: el año se pide como parámetro y el RBD no se puede validar (422 pidiendo no renombrar). El RBD debe coincidir con `establecimiento.rbd` del colegio destino (422 si no).
- Una hoja (`Table 1`), encabezado detectado buscando `Ens.` y `RUT` (no por índice fijo). **Cada alumno ocupa dos filas**: la segunda solo trae `Email: ...` en la columna Contactos (puede ser «No ingresado»; el celular puede faltar). Columnas: Ens., Nom. Gr./Jornada/Especialidad, SEDE, RUT, Nombre, Estado, Nombre del apoderado, Contactos.
- RUT: a veces `RUN (IPE-DV)` (se usa el RUN) o un IPE con DV (`100587549-4`), que se guarda como el sistema guarda los IPE: solo dígitos, sin DV. Los RUN se comparan normalizados, y el IPE también sin DV.
- Grado: `7° básico - mañana tarde - no definido` -> `cod_grado` (número dentro del nivel: 7 y 8 básica, 1 a 4 media), jornada y texto. `cod_tipo_ensenanza` es el valor `Ens.` del archivo (110 básica, 310 media), igual a `catalogo_tipo_ensenanza`.
- Archivo real de prueba: 615 alumnos, 453 continúa, 146 nuevo, 16 se va, 0 desconocidos, 0 filas inválidas.
- Parser puro: `services/sae_parser.py` (`leer_lista_sae`); reglas puras: `reglas_sae.py`.

## Tablas (migración `apply_sae_admision_migration.py`, DRY-RUN por defecto, `--apply`; aborta sin `fn_auditoria_registro`)
| Tabla | Contenido |
|---|---|
| `sae_carga` | Bitácora: año, colegio, archivo, `sha256`, estado `vigente`/`reemplazada` (una vigente por año y colegio), conteos por estado, `n_invalidas`, usuario (JWT), fecha. Nunca guarda contactos. |
| `sae_resultado` | Una fila por alumno de la lista vigente: `run`, nombre, `estado_sae` (CHECK), `estado_original`, `cod_tipo_ensenanza`, `cod_grado`, `grado_texto`, `jornada`, apoderado (nombre, celular, email). `UNIQUE(anio, id_establecimiento, run)`. Auditoría con `fn_auditoria_registro('id','ocultar')`. |
| `sae_excepcion` | Excepciones del Director/a: `run`, `anio`, colegio, `estado` solicitada/autorizada/rechazada/usada, motivo, solicitante, resolutor, `id_matricula`. Índice único parcial: una abierta (solicitada o autorizada) por año, colegio y RUN. |
Las tres con RLS (sin políticas) y trigger de auditoría.

## Reglas defensivas (servidor, `reglas_sae.evaluar`)
Se aplican solo si hay lista vigente para (año, colegio). Sin lista o sin tabla: se permite y se informa `lista_no_cargada` (nunca error).
| Caso | Resultado |
|---|---|
| a. Alumno que no es del colegio y no figura en la lista | **Bloquea** (409, `no_postulo`) |
| b. Figura `se_va` | **Bloquea** (409, `se_va`) |
| c. Figura `nuevo` o `continua` | Permite |
| d. Grado elegido distinto del que indica el SAE | Advierte (`grado_distinto`), no bloquea |
| e. Figura `continua` sin pre-matrícula del año | Aviso amarillo (`continua_sin_prematricula`), no bloquea |
| Estado no reconocido (`desconocido`) | **Bloquea** (409) con el texto original |
| Del colegio y no figura en la lista | Permite con aviso (`no_figura_del_colegio`) |
«Del colegio» = matrícula no `Anulada` del colegio en año-1, o pre-matrícula del año. Un bloqueo con excepción autorizada vigente se permite (`excepcion_autorizada`). Las reglas viven en `crear_nueva_matricula_db` (después de `detectar_prematricula_pendiente`, antes del correlativo) y `confirmar_renovacion_db` (después del bloque idempotente), dentro de la transacción: el 409 hace rollback. NO se aplican en `actualizar_estado_matricula_db`, cambio de curso ni carga masiva SIGE (histórico).

## Decisiones (no re-decidir)
1. Estado se normaliza sin tildes ni mayúsculas: contiene `se va` -> `se_va`; `nuevo`; `continua`; cualquier otro -> `desconocido` (bloquea, con la misma excepción). La carga no se rechaza por estados desconocidos: la vista previa los cuenta como advertencia.
2. `continua` sin pre-matrícula no bloquea; se informa en el wizard y en el resumen.
3. Un alumno del colegio que no figura en la lista no se bloquea (aviso); las pre-matrículas ausentes salen en el resumen.
4. Sin segmentación por nivel: lo que queda fuera del SAE (por ejemplo adultos o especial) se resuelve con la excepción (motivo «fuera del SAE»).
5. Excepción de un solo uso, con trazabilidad: al crear la matrícula o confirmar la renovación pasa a `usada`, guarda `id_matricula` y agrega `[Excepción SAE] <motivo>` a `matricula.observaciones` (sin ALTER de `matricula`). La grilla muestra el badge uniendo `GET /sae/excepciones` por `id_matricula` en el cliente.
6. Retención de contactos: celular y correo del apoderado solo en `sae_resultado`. Salen únicamente por `GET /sae/precarga` (alumno `nuevo`, usuario con escritura en ese colegio). Se ponen en NULL al crearse la matrícula o confirmarse la renovación, al recargar la lista (las filas viejas se borran) y con `produccion/19_cargar_lista_sae.py --purgar-contactos --anio N` (ejecutarlo a más tardar el 31 de marzo del año escolar). Nunca se listan ni exportan.
7. Nombre `NOMBRES APELLIDO_P APELLIDO_M` en una sola cadena: la precarga propone nombres y apellidos con heurística (con 3 o más palabras, las dos últimas son apellidos), editable y marcada «sugerido desde SAE». El SAE no trae el RUN del apoderado: el frontend lo sigue pidiendo por el flujo normal de identidad.
8. Carga con reemplazo en una transacción: la `sae_carga` anterior pasa a `reemplazada`, sus resultados se borran y se insertan los nuevos. Mismo `sha256` vigente = «sin cambios». Filas inválidas (RUT no válido, estado vacío, RUT duplicado) se informan y no se cargan; si todas son inválidas, 422.
9. **No renueva (SAE)**: `POST /sae/matricula/{id}/no-renueva` deja `estado_renovacion='No renueva'` y agrega `[No renueva - SAE]` a observaciones, solo sobre pre-matrícula `Por renovar` o `Pendiente firma` de un alumno `se_va`. No cambia `estado` ni borra nada.
10. Errores: bloqueos 409 con mensaje en español pensado para explicar al apoderado; archivo o motivo inválido 422; permisos 403; sin migración en escritura 503 nombrando el script; nunca 401.

## Permisos (helpers en `backend/roles.py` y espejo en `config/roles.ts`)
| Capacidad | Roles |
|---|---|
| Cargar lista (`puede_cargar_lista_sae`) | Colegio (su colegio), UATP, Admision_SLEP y admin_slep (con `establecimiento_id`) |
| Ver resumen y exportar (`puede_ver_resumen_sae`) | Colegio, Visualizador_Colegio, Matriculador sin alcance por curso, UATP, Planificacion_SLEP, Visualizador_SLEP, Admision_SLEP, admin_slep. Un perfil acotado por curso recibe 403 |
| Autorizar excepción y aprobar/rechazar (`puede_autorizar_excepcion_sae`) | Colegio (su colegio), admin_slep, Admision_SLEP (cualquier colegio) |
| Solicitar excepción (`puede_solicitar_excepcion_sae`) | Matriculador, Docente_Jefe (este solo para alumnos de sus cursos) |
| No renueva (SAE) | Colegio, admin_slep |
| `GET /sae/evaluar` | Cualquier rol con la pestaña `matriculas` de ese colegio (sin contactos) |
| `GET /sae/precarga` | Quien escribe en ese colegio y no está acotado por curso |

## API (`routers/sae.py`, prefijo `/sae`, actor siempre del JWT)
- `POST /carga` (multipart `archivo`, `establecimiento_id`, `anio`, `aplicar=false` vista previa; máx 2 MB; 413 si excede), `GET /cargas`.
- `GET /resumen` (nivel central sin colegio: conteos por colegio; con colegio: conteos y listas `se_va`, `desconocido`, `nuevos_pendientes`, `se_va_con_prematricula_abierta`, `continua_sin_prematricula`, `prematriculas_fuera_de_lista`), `GET /resumen/exportar` (Excel sin contactos, registrado en `auditoria_exportacion`, tipo `resumen_sae`; 404 si el colegio no tiene lista).
- `GET /evaluar?rut&anio&establecimiento_id&cod_grado&cod_tipo_ensenanza`: decisión, mensaje, avisos, grado sugerido y excepción.
- `GET /precarga?rut&anio&establecimiento_id`: solo alumno nuevo; única salida de contactos.
- `POST /excepciones` (Director/a y TI autorizan directo; Matriculador y Docente_Jefe solicitan y se avisa a los Directores del colegio), `GET /excepciones`, `POST /excepciones/{id}/aprobar` y `/rechazar` (motivo de 10 a 500 caracteres).
- `POST /matricula/{id}/no-renueva`.
Avisos internos nuevos (`aviso_service`): `sae_excepcion_solicitada` y `sae_excepcion_resuelta`.

## Frontend
`features/sae/`: `hooks/useSae.ts` (evaluación con debounce, precarga, grilla), `hooks/useResumenSae.ts`, `BannerSae.tsx` (bloqueo rojo con el mensaje para el apoderado, avisos amarillos, formulario de motivo), `ModalNoRenuevaSae.tsx`, `ModalSolicitudesSae.tsx`, `ModalCargaSae.tsx` (vista previa y luego aplicar), `ResumenSae.tsx` (ruta `/sae`, entrada «Lista SAE» en Trabajo diario; usa la pestaña `matriculas`, no hay pestaña nueva). El wizard consulta `/sae/evaluar` al buscar el RUN (antes de crear al alumno) y al elegir curso; Confirmar renovación evalúa al abrir; el botón de avanzar o confirmar se deshabilita con bloqueo. El servidor sigue siendo la autoridad. La carga del nivel central usa el ID numérico del colegio (como Oferta educativa).

## ORDEN DE DESPLIEGUE (migración ANTES del restart; NO aplicada)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/python apply_sae_admision_migration.py            # DRY-RUN
./venv/bin/python apply_sae_admision_migration.py --apply
# copiar el xlsx al servidor solo para la carga (datos de menores; no se versiona)
./venv/bin/python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx>"          # DRY-RUN (READ ONLY)
./venv/bin/python produccion/19_cargar_lista_sae.py --archivo "<archivo.xlsx>" --apply
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
`19_cargar_lista_sae.py --solo-parser` no abre la BD. Alternativa a la carga por script: pantalla `/sae` (vista previa y aplicar). Requisito previo: `apply_auditoria_registro_migration.py` y, para los avisos, `aviso_usuario` (steering 26). Hasta cargar la lista, el comportamiento es el actual.

## Bloqueo por nivel de enseñanza y aviso de edad (rama `sae-nivel-edad`)
Origen: en el RBD 1521 una alumna con SAE «nuevo» 1° medio (310, grado 1) se matriculó en pre-kínder por el wizard; solo salía el aviso `grado_distinto`.
- **Un solo bloqueo nuevo**: en la **matrícula nueva** (`crear_nueva_matricula_db`, que llama a `exigir_permiso_matricula(..., validar_nivel=True)`) y en la vista previa del wizard (`GET /sae/evaluar?validar_nivel=true`), si el alumno figura en la lista vigente del colegio y el nivel elegido difiere del nivel SAE, responde 409 con código `nivel_distinto` («El SAE asignó a este alumno a Educación Media (1° medio); no se puede matricular en Educación Parvularia. Si corresponde, el Director/a puede autorizar una excepción SAE.»). Niveles en `backend/reglas_nivel_edad.py`: parvularia (10), básica (110), media (310 y TP 410/510/610/810 = mismo nivel). Especial, adultos y otros códigos no se comparan. Nunca se comparan letras; otro grado dentro del mismo nivel sigue siendo solo `grado_distinto`.
- **Excepción**: el flujo `sae_excepcion` existente lo permite. `POST /sae/excepciones` acepta `cod_tipo_ensenanza` y `cod_grado` opcionales (el wizard los envía) para poder excepcionar el bloqueo por nivel, que solo existe con el curso elegido.
- **No cambia**: confirmar renovación, traslados, repitente, cambio de curso, actualizar estado, carga SIGE (no piden `validar_nivel`), alumnos fuera de la lista, colegios sin lista (`lista_no_cargada`).
- **Aviso de edad (nunca bloquea)**: edad al 31 de marzo del año escolar fuera de ±2 años (`TOLERANCIA_EDAD_ANIOS`) de la esperada: pre-kínder 4, kínder 5, 1° básico 6 … 8° básico 13, 1° medio 14 … 4° medio 17. No aplica a especial (212-218), adultos (165/167/363/463/563/663), sin fecha de nacimiento ni grados de parvularia sin regla. `GET /sae/evaluar` lo devuelve en `aviso_edad` (lee `estudiante.fecha_nacimiento`) y el paso del curso del wizard lo muestra en amarillo. Confirmar renovación no cambia el grado (solo letra o tipo de media), por eso no lo muestra.

## Pendientes
- Aplicar la migración y probar los flujos contra una BD con ella; ejecutar `--purgar-contactos` a más tardar el 31 de marzo.
- Listas SAE de los otros colegios (hoy solo el RBD 1520); el nivel central ya tiene su vista.
- Las reglas no cubren el cambio de curso ni la carga masiva SIGE.
- Selector de colegio por nombre (hoy ID numérico) en la carga y el resumen del nivel central.
- La precarga no preselecciona el curso (solo muestra el grado sugerido).

## Brechas conocidas y decisiones pendientes del dueño
- **SIMPLE no consulta el SAE.** La Edge Function `sync-matricula` no se toca. Una pre-matrícula «se va» que siga en «Por renovar» puede ser firmada por el apoderado con Clave Única directamente en SIMPLE hasta que el Director/a la marque «No renueva». `confirmar_renovacion_db` sí la bloquea, pero no impide la firma directa. Decisión pendiente: marcar «No renueva» a los «se va» al cargar la lista, o validar el SAE en la Edge Function.
- **Fuera de las reglas por decisión del plan (decisión 4):** `actualizar_estado_matricula_db`, el cambio de curso y la carga masiva SIGE no evalúan la lista SAE.
- **Listas nominales de menores.** El resumen por colegio y su Excel incluyen RUN y nombre del alumno (sin contactos) y los pueden ver los perfiles centrales (Visualizador_SLEP, Planificacion_SLEP, UATP) y Visualizador_Colegio, como permite la decisión 7 del plan. Los steering 10 y 12 piden una decisión de privacidad para listas nominales de menores. Decisión pendiente del dueño: aceptar este alcance o limitar a conteos a los perfiles centrales que no actúan sobre la lista (no se cambió el comportamiento).
- **Auditoría:** `sae_resultado` y `sae_excepcion` usan `fn_auditoria_registro('id', 'ocultar')` (solo nombres de campo, sin RUN, nombre ni motivo). El script 19 no imprime RUN de filas inválidas.

## Nuevos SAE en la proyección del proceso anual (dic 2026, steering 28)
La demanda proyectada de cada grado suma la continuidad y los alumnos `nuevo` de la lista SAE vigente que aún no tienen matrícula del año (sin doble conteo). Sin lista cargada el paso SAE del checklist queda pendiente y aparece la alerta crítica `sin_lista_sae`, salvo que el Director/a declare que el SAE no aplica al colegio (motivo obligatorio). Las reglas defensivas de este documento no cambian.

## Formato CSV, carga por carpeta y colegios sin SAE (dic 2026, rama `sae-todos`)
Estado: IMPLEMENTADO. La carga contra la BD de producción y el script 26 **NO están ejecutados** (los DRY-RUN contra la BD son un paso posterior).
- **CSV de la descarga masiva** (`lista_admision_<RBD>_<fecha>.csv`, UTF-8 con BOM o latin-1, separador `;`, una fila por alumno; columnas `rbd;ens;grado;curso;run;nombre;estado;apoderado;celular;email;contactos_raw;sede`). `services/sae_parser.leer_lista_sae(contenido, nombre, anio=None)` lo detecta por extensión `.csv`. El RBD sale de la columna `rbd` y debe coincidir con el del nombre (422 si no, o si hay más de un RBD). **El año del nombre es la fecha de descarga: el año escolar se pasa como parámetro** (`--anio 2027` en el script, campo «Año» en la pantalla; sin año 422). `ens` es el tipo de enseñanza, `grado` es el `cod_grado` (con parvularia 10: grados 4 y 5), `curso` trae el texto «7° básico - mañana tarde - no definido» (jornada y `grado_texto`), `celular` y `email` son los contactos (vacío o «No ingresado» = sin dato). RUN, IPE y estados se normalizan igual que en el XLSX. El XLSX no cambia (RBD y año desde el nombre).
- **Carpeta**: `python produccion/19_cargar_lista_sae.py --carpeta "<carpeta>" --anio 2027 [--apply]` carga cada archivo en su colegio por RBD, cada uno en su propia transacción (un error no detiene a los demás), y al final imprime un resumen por colegio (conteos por estado, inválidas, «RBD no encontrado», «sin cambios»). No imprime RUN, nombres ni contactos. `--solo-parser` no abre la BD. Con una carpeta `--establecimiento` se ignora.
- Lectura de prueba de los 46 CSV del 9-12-2026 con `--solo-parser`: 12.372 alumnos, 0 inválidas, 0 errores (sin tocar la BD). El RBD 1520 no viene en esa carpeta y conserva su carga del XLSX.
- **Pantalla `/sae`** (`ModalCargaSae.tsx`): acepta `.xlsx` y `.csv`; con CSV el año es obligatorio.
- **Colegios que no participan del SAE**: los colegios con matrículas que no tienen lista vigente del año no participan; el script `26_sae_no_aplica.py` (steering 28) deja su paso «Lista SAE» cumplido con `no_aplica`. **No es bloqueante**: sin lista vigente `reglas_sae.evaluar` y `sae_service.evaluar_alumno`/`exigir_permiso_matricula` devuelven `permitir` con `lista_no_cargada` (nunca 409), cubierto por `tests/test_sae_csv_y_no_aplica.py`. Si después se carga una lista a un colegio marcado `no_aplica`, `escribir_carga` pasa su `sae_estado` a `cargada` (borra el motivo, deja el evento `sae_cargada`, no cambia el `estado` del proceso). La lista vigente ya mandaba en el checklist y la proyección.
- Los contactos de los CSV siguen la decisión 6 (solo en `sae_resultado`, se purgan con `--purgar-contactos --anio 2027` a más tardar el 31 de marzo).

## «No renueva» general (rama `ocupacion-curso`, steering 23)
`POST /matriculas/{id}/no-renueva` (`{motivo}`, 10 a 500 caracteres) marca «No renueva» **cualquier** pre-matrícula vigente `Por renovar` o `Pendiente firma`, no solo los «se va» del SAE. Solo Director/a (su colegio), TI y Admisión SLEP (`roles.puede_marcar_no_renueva`, espejo `puedeMarcarNoRenueva`); Matriculador, Docente_Jefe y el resto reciben 403. Deja `estado_renovacion='No renueva'` y agrega `[No renueva] <motivo>` a observaciones; no borra nada ni cambia `estado`; la matrícula deja de contar como «por confirmar» y libera el cupo. 409 si no es una pre-matrícula vigente (Firmada, Anulada, retirada o ya «No renueva»), 422 motivo inválido, 404, nunca 401. Auditoría: trigger `fn_auditoria_registro` de `matricula` más la nota en observaciones. Servicio `services/no_renueva_service.py`. `POST /sae/matricula/{id}/no-renueva` (exige lista SAE y «se va», sin motivo) no cambia. Frontend: ítem «No renueva» del menú «…» de la fila (`ModalNoRenueva.tsx`; para un alumno «se va» sigue el ítem «No renueva (SAE)») y enlace «Ver por confirmar» en la tabla «Ocupación por curso».

## Equivalencia de media: la lista SAE trae 310 y el colegio imparte t?cnico-profesional (dic 2026, rama `sae-tp-y-monitoreo`)
Estado: IMPLEMENTADO; sin migraci?n. El SAE registra a los alumnos de media con `cod_tipo_ensenanza = 310` (humanista-cient?fico, formaci?n general), pero liceos como el RBD 1504 (Liceo T?cnico de Valpara?so) y el 1516 (Liceo Tecnol?gico Alfredo Nazar Feres) imparten la media como t?cnico-profesional (410 a 810) y no tienen cursos 310 en esos grados.
- **Regla (servidor y avisos en vivo)**: si el colegio NO tiene cursos 310 en un grado de media en su estructura del a?o (`oferta_educativa`; si no hay estructura, la tabla `curso`) pero S? cursos de un tipo TP en ese grado, la demanda registrada como 310 (nuevos SAE y continuidad) se cuenta en el grupo TP del grado. Si el grado tiene varios tipos TP, todos forman un solo grupo ?N? medio t?cnico-profesional? (representado por el tipo TP menor). Con 310 y TP en el mismo grado no cambia nada para el 310. Un grado sin cursos TP tampoco cambia. Funci?n pura `reglas_proyeccion.construir_grupos_media` (espejo `config/equivalenciaMedia.ts`).
- **D?nde aplica**: `proyeccion_service.proyeccion_cur` (tabla de demanda, alertas del proceso, monitoreo SLEP y avisos de campana, que salen de las mismas alertas), columna ?Nuevos SAE? por curso (`reglas_oferta.anexar_vacantes`, que agrupa igual) y los avisos en vivo de `EstructuraAnual.tsx` (recalculados con la estructura que se est? editando). La respuesta de la proyecci?n agrega `demanda_cruda` (conteos por tipo y grado sin reubicar) para ese rec?lculo.
- **Lo que NO cambia**: las reglas defensivas de matr?cula (`reglas_sae.evaluar`) siguen comparando por RUN y no por tipo de ense?anza; el resumen SAE, la carga y la lista no se modifican (el 310 sigue guardado tal cual lo trae el archivo).
- **Diagn?stico de solo lectura**: `python produccion/35_diagnostico_sae_tp.py [--anio 2027] [--rbd N]` lista por RBD los grados afectados (nuevos SAE 310 y continuidad 310 en grados donde el colegio solo tiene TP) y las pre-matr?culas de 8? b?sico marcadas ?Egresa del establecimiento? en colegios con media TP. Solo conteos. Resultado al implementar (BD de producci?n, 2027): RBD 1504 (1? medio: 263; 2? medio: 26), RBD 1516 (1? medio: 12; 2? medio: 4), RBD 1518 (2? medio: 2), RBD 1519 (2? medio: 4); egresos por corregir: ninguno.

## Nuevos SAE por matricular en Admisión Escolar (dic 2026, rama `nuevos-sae-admision`)
Los alumnos `nuevo` del SAE **no** reciben pre-matrícula automática (el SAE no trae fecha de nacimiento ni RUN del apoderado y el colegio debe verificar con el apoderado presente). Por eso los cursos formados por nuevos (p. ej. pre-kínder) se veían vacíos. Ahora Admisión Escolar los muestra sin crearlos:
- **Endpoint** `GET /sae/nuevos-por-matricular?anio&establecimiento_id[&cod_tipo_ensenanza&cod_grado]` (`proyeccion_service.nuevos_sae_por_matricular`): misma definición de «nuevos SAE sin matricular» de la proyección (lista vigente, `nuevo`, sin matrícula no Anulada del año en el colegio, sin educación especial) y la equivalencia 310/TP del steering 28 al filtrar por grado. Devuelve `total`, `total_grado`, `por_grado` e `items` (RUN, nombre, grado del SAE; **nunca contactos**). Sin lista vigente: `lista_no_cargada`.
- **Permisos**: `puede_ver_resumen_sae` ve el conteo; `items` solo para `puede_ver_nuevos_sae_pendientes` (Director/a, Matriculador sin alcance por curso, TI, Admisión SLEP). Perfil acotado por curso: 403 (el frontend oculta el aviso). El botón «Matricular» solo aparece con `puedeEscribir`; nunca 401.
- **UI**: contador «Nuevos SAE por matricular: N» (con InfoTip) en la barra del curso filtrado, aviso «Tiene N alumnos nuevos asignados por el SAE sin matricular» en el banner del proceso y modal con la lista. «Matricular» abre `/matriculas/nueva` con `state {rutNuevoSae, anioNuevoSae}`: el asistente fija el año, busca el RUN y, si no existe en el RGM, abre el registro como estudiante nuevo con la precarga de `GET /sae/precarga`.
- Sin migración. Pre-kínder RBD 1522 (2027), verificado de solo lectura: 20 nuevos en la lista, 1 matriculado, 19 por matricular.

## Etapa «Anótate en la lista» y declaración de admisión del colegio (dic 2026, rama `declaracion-anotate`)
Sin migración ni ALTER. Hay DOS etapas de ingreso. (1) **SAE**: los colegios con lista vigente cruzan al alumno contra ella. (2) **«Anótate en la lista»** (abierta para todos, también los colegios con lista SAE): los cupos que quedan se llenan desde la lista propia de cada colegio, a la que el SLEP no tiene acceso y que no tiene carga masiva. Un alumno que no figura en el SAE puede estar legítimamente en esa lista, y el colegio es «testigo de fe»: declara que lo vio confirmado. Motivo: evitar multas de la Superintendencia por no seguir los procesos; el SLEP no puede validarlo.
- **Interruptor**: `ANOTATE_LISTA_ACTIVO` (defecto `true`, `config.py`, `.env.example`). `GET /sae/declaraciones-admision` y `GET /sae/evaluar` devuelven `anotate_lista_activo`.
- **Alcance (decisión del dueño)**: la declaración existe SOLO en colegios **con lista SAE vigente** del año. Los colegios sin lista (no participan del SAE o `sae_estado = no_aplica`) no tienen ninguna exigencia nueva: se comportan como siempre (`lista_no_cargada` = permitir). La primera versión (rama `declaracion-admision`) la exigía también a colegios sin lista; esa exigencia se retiró.
- **Cuándo se exige** (`reglas_declaracion_admision.requiere_declaracion`, solo `crear_nueva_matricula_db`), todas a la vez: (a) hay lista SAE vigente del año, (b) el alumno es nuevo en el colegio (no es «del colegio»: sin matrícula no anulada del año anterior ni matrícula o pre-matrícula del año), (c) no figura en la lista (el caso `no_postulo`), (d) tipo de enseñanza regular (10, 110, 310, 410, 510, 610, 810; un tipo desconocido no se excluye) y (e) `ANOTATE_LISTA_ACTIVO` en true. **No se exige** si figura como `nuevo` o `continua`, ni a renovaciones, cambio de curso, retiros, carga masiva, especial o adultos. `se_va` y `desconocido` **siguen bloqueados (409)**: la declaración no los desbloquea.
- **Efecto en las reglas SAE**: `reglas_sae.evaluar(..., anotate_activo)` devuelve acción `declarar` (código `no_postulo`, mensaje ámbar) en lugar de `bloquear` para ese caso; reemplaza el bloqueo y el rodeo de la excepción del Director/a (una excepción abierta no se consume). `exigir_permiso_matricula` solo acepta `declarar` con `admite_declaracion=True` (la matrícula nueva); en cualquier otro flujo sigue siendo 409. Con la etapa apagada, tipos no regulares o `se_va`/`desconocido`, el bloqueo 409 original (`MSG_NO_POSTULO`) y la excepción SAE funcionan igual que antes. `crear_excepcion` responde 409 «no necesita excepción» si la acción es `declarar`.
- **Solicitud**: `declaracion_admision {opcion: anotate_lista|fuera_proceso, motivo (10-500, obligatorio en fuera_proceso), version}`. Si se exige y falta o es inválida: 422 en español. Quién acepta (correo y rol) sale solo del JWT.
- **Registro**: línea al final de `matricula.observaciones` (auditada por el trigger): `[Declaración admisión «Anótate en la lista» v2 · no figura en SAE] aceptada por <correo> (<rol>) el AAAA-MM-DD HH:MM` o `[Declaración admisión: ingreso fuera del proceso v2 · no figura en SAE] <motivo> — aceptada por ...`.
- **Texto y versión** (un solo bloque en `reglas_declaracion_admision.py`, `VERSION = 'DADM-2026-12-v2'`): «El/la estudiante {nombre} ({run}) no figura en la lista del SAE de este colegio. Como establecimiento declaro que verifiqué que participó del proceso «Anótate en la lista» de este establecimiento y figura como confirmado/a en la lista final. Reconozco que el SLEP Valparaíso no administra ni accede a esa lista, y que esta declaración queda registrada con mi usuario, fecha y hora.» Opción `fuera_proceso`: «Ingreso fuera del proceso de admisión (por ejemplo, traslado durante el año)» con motivo. Aviso ámbar del paso 1: «El estudiante no figura en la lista del SAE de este colegio. Si ingresó por «Anótate en la lista», podrá matricularlo declarando que lo verificó en la lista final del proceso.» Una versión vieja (v1) recibe 422 pidiendo recargar.
- **Wizard**: `BannerSae` muestra el aviso ámbar (`data-testid="sae-declarar"`, sin formulario de excepción) para la acción `declarar`; `estaBloqueadoSae` no la cuenta como bloqueo. El panel `DeclaracionAdmision.tsx` aparece en el último paso y el botón final queda deshabilitado hasta aceptar. La solicitud de excepción se sigue mostrando para `se_va`/`desconocido` y con la etapa apagada.
- **Monitoreo** (sin UI): `GET /sae/declaraciones-admision?anio=` (TI, UATP, Visualizador_SLEP, Planificacion_SLEP, Admision_SLEP): conteo por colegio y opción (por la marca, cuentan v1 y v2; excluye anuladas) más `anotate_lista_activo`, sin datos personales.
- **Pendiente**: apagar `ANOTATE_LISTA_ACTIVO` cuando cierre la etapa; las matrículas ya registradas con declaración conservan su línea.
