# Oferta educativa (reconocimiento oficial, capacidad, cupos y vacantes)

Estado: IMPLEMENTADO en la rama `oferta-suspensiones`. Las migraciones NO están aplicadas (las ejecuta el dueño en el deploy).
Todo vive en el schema `matriculas`. Hasta aplicar la migración, las rutas de oferta responden 503 y el resto del sistema sigue igual.

## Qué resuelve
El Director/a (dueño del dato) registra por curso y año si tiene reconocimiento oficial (con resolución), su capacidad autorizada y los
cupos que ofrece. El sistema calcula matriculados y vacantes. El nivel central (UATP, Planificación SLEP, Visualizador SLEP, TI) monitorea
todos los colegios con un semáforo y exporta a Excel. El wizard de matrícula avisa, sin bloquear, si el curso destino no tiene reconocimiento
o está en o sobre su capacidad.

## Modelo: `matriculas.oferta_educativa`
Llave natural única `(id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra)` (la misma de `curso`, SIN FK a `curso` para
poder registrar cursos que aún no tienen matrículas). Columnas: `curso_etiqueta`, `reconocimiento_oficial` (NULL = no registrado),
`rex_reconocimiento_numero`, `rex_reconocimiento_fecha`, `capacidad_autorizada` (>= 0), `cupos_ofrecidos` (>= 0), `observaciones`,
`actualizado_por`, `actualizado_en`. CHECK: `reconocimiento_oficial = true` exige número de resolución. RLS y trigger `fn_auditoria_registro`.
Migración: `backend/apply_oferta_educativa_migration.py` (DRY-RUN por defecto, `--apply`; aborta si falta `fn_auditoria_registro`).

## Definiciones (reglas puras en `backend/reglas_oferta.py`)
- **Matriculado**: matrícula del año y colegio con `estado` Activa o Pendiente Retiro, `fecha_retiro` NULL y que no sea pre-matrícula.
- **En proceso**: pre-matrículas (`estado_renovacion` "Por renovar" o "Pendiente firma", o estado "Pendiente Firma"). No descuentan vacantes
  ni cuentan para "sobre capacidad" en el semáforo.
- **Vacantes** = capacidad autorizada - matriculados (puede ser negativa; NULL si no hay capacidad registrada). Holgura de capacidad = capacidad - matriculados.
- **Solo capacidad (dic 2026)**: el Director/a ingresa SOLO la `capacidad_autorizada` (máximo de estudiantes de la sala; es el límite de bloqueo del sobrecupo). «Cupos que ofrece» ya no es un campo editable: los cupos y vacantes los calcula el sistema. La columna `cupos_ofrecidos` se **mantiene** (consultas, reportes, exportación y CHECK) y `reglas_oferta.validar_fila_oferta` la escribe SIEMPRE igual a la capacidad (una fila legada sin capacidad pero con cupos toma esos cupos como capacidad; lo que envíe el cliente en `cupos_ofrecidos` se ignora). Todos los usos (semáforo, contador, wizard, proyección, monitoreo) toman `limite_cupos(capacidad, cupos)`.
- **Columnas calculadas** (`reglas_oferta.anexar_vacantes`, espejo `utils/vacantesCurso.ts`): «Continúan (por confirmar)» (en proceso), «Nuevos SAE» (alumnos `nuevo` de la lista SAE sin matrícula del año, por grado), «Matriculados», «Vacantes» = capacidad - matriculados - por confirmar - nuevos SAE y «Vacantes hoy» = capacidad - matriculados. El SAE asigna por grado sin letra: con un solo curso en el grado los nuevos se descuentan de él; con varios, «Vacantes» es la del grado completo y la pantalla lo marca «(del grado)». Se muestran en Oferta educativa y en Proceso de matrícula > Cursos y cupos, con texto de ayuda y glosario («Capacidad autorizada», «Cupos ofrecidos», «Vacantes», «Continúan», «Nuevos SAE», «Vacantes hoy»).
- **Datos existentes**: `backend/produccion/34_capacidad_como_total.py` (DRY-RUN por defecto, `--apply` con respaldo JSON `respaldo_34_*.json`, NO aplicado): copia cupos a capacidad si falta y deja `cupos_ofrecidos = capacidad_autorizada` en las filas del año; informa por colegio cuántas cambian y qué cursos tienen capacidad menor que matriculados + por confirmar (probables errores de configuración; solo RBD, curso y conteos).
- **Semáforo** (prioridad en este orden): `sin_datos` (gris: nada registrado) > `sin_reconocimiento` (rojo: reconocimiento "No", o sin
  registrar pero con otros datos) > `sobre_capacidad` (rojo: matriculados > capacidad) > `en_capacidad` (amarillo: matriculados = capacidad) > `ok` (verde).
- **Los cursos listados** salen de `matriculas.curso` (hay que haber corrido `produccion/13_poblar_cursos.py`) más las filas de oferta ya guardadas.
  Matriculados y en proceso se cuentan con `m.curso = ANY(c.curso_textos)` (patrón de steering 21). Una fila sin ningún dato no se guarda y sigue "sin datos".

## Permisos
| Perfil | Oferta de su colegio | Monitoreo SLEP y exportación |
|---|---|---|
| TI (`admin_slep`) | Lee y escribe (con `establecimiento_id`) | Sí |
| Colegio (Director/a) | Lee y escribe solo su colegio (403 en otro) | 403 |
| Visualizador_Colegio | Lee su colegio | 403 |
| Matriculador, Docente_Jefe | No ven la pestaña `oferta` | 403 |
| UATP, Planificacion_SLEP, Visualizador_SLEP | No aplica | Solo lectura y exportación (403 al escribir) |

Escribir exige `roles.puede_registrar_oferta` (Colegio, admin_slep). La pestaña `oferta` está en `PESTANAS_SIN_ALCANCE`. `id_usuario` sale siempre del JWT.

## Decisiones (no re-decidir)
1. **Aviso no bloqueante en el wizard**: un dato que el colegio aún no registró no puede impedir matricular a un niño. El aviso es amarillo
   (en capacidad) o rojo (sobre capacidad o sin reconocimiento); nunca deshabilita el botón ni pide justificación. Para el aviso se suma
   matriculados + en proceso: igual a la capacidad es amarillo, mayor es rojo. Sin datos no hay aviso. El flujo de sobrecupo con resolución existente no se toca.
2. **Sin copia automática entre años**: el botón explícito "Copiar del año anterior" (Director/a) inserta solo las filas que faltan
   (reconocimiento, capacidad, cupos) y no sobrescribe nada. Evita presentar datos viejos como vigentes.
3. **Sin migración el wizard no se rompe**: `GET /oferta/curso-destino` responde 200 con estado `sin_datos` y `no_disponible = true`.
4. La exportación no incluye datos personales y queda en `auditoria_exportacion` (tipo `monitoreo_oferta`).

## API (`routers/oferta.py`, prefijo `/oferta`)
- `GET /oferta` y `PUT /oferta` (`establecimiento_id` solo para TI), `POST /oferta/copiar-anio-anterior`.
- `GET /oferta/monitoreo` y `GET /oferta/monitoreo/exportar` (Excel: RBD, colegio, curso, reconocimiento, resolución, capacidad, cupos,
  matriculados, en proceso, vacantes, semáforo). Pestaña `oferta` y rol de nivel central.
- `GET /oferta/curso-destino` (pestaña `matriculas`, acotado a su colegio): solo conteos, estado y `avisos[]`.

## Frontend
`features/oferta/OfertaColegio.tsx` (grilla editable para Director/a y TI; solo lectura para Visualizador_Colegio) y `MonitoreoOferta.tsx`
(vista SLEP con filtros, resumen por colegio y Exportar Excel). Rutas `/oferta` y `/oferta/monitoreo`. El menú vive en `config/navegacion.ts`
(campo `vistaOferta`: `colegio` para perfiles de colegio y TI, `central` para el nivel central); TI ve ambas vistas. Aviso en el paso 3 de
`NuevaMatricula.tsx` (`alertasOferta`). El selector de colegio del monitoreo es un campo numérico de `id_establecimiento`.

## Ocupación de sala = Oferta educativa (fix-ux-oferta-pin)
- La grilla de Admisión Escolar (filtrada por año, tipo y curso) y el paso 3 del wizard usan **la misma fuente**: `GET /oferta/curso-destino`. La capacidad es la
  `capacidad_autorizada` registrada en `oferta_educativa` para ese curso y año (campo `capacidad_registrada`); matriculados y en proceso usan las definiciones de
  arriba. La grilla muestra «Ocupación en sala: matriculados / capacidad», «En proceso (pre-matrículas)» y la fuente. Sin capacidad registrada muestra el
  valor referencial heredado (`capacidad_oferta` o 45) con la indicación «Capacidad no registrada en Oferta educativa» (nunca presenta el 45 como autorizado).
- Wizard: el aviso, «Vacantes» y la marca de excedente comparan **matriculados + en proceso** con la capacidad de la oferta (igual que `avisos_wizard`).
- Los conteos unen matrícula y curso por `curso_textos` **o** por clave normalizada (`filtros_curso.sql_clave`), así las variantes de texto no se pierden.

## Cursos sin duplicados en los filtros (fix-ux-oferta-pin)
- `matricula.curso` es texto libre. Los desplegables de curso (Estudiantes, Admisión Escolar, Libro de Matrícula y descarga Excel) listan solo cursos del **año y tipo
  de enseñanza elegidos** (`opciones-filtro` devuelve `cursos_por_anio_plan`) y deduplican por clave (`filtros_curso.py`, igual a `alcance_cursos.clave_curso`);
  filtrar por un curso compara por esa clave, así «3° Medio A» trae todas sus variantes. El conteo por curso suma variantes bajo la etiqueta canónica.
- `produccion/17_normalizar_texto_curso.py` (DRY-RUN por defecto): informa por año y colegio los textos no canónicos de todo el sistema y con `--apply` escribe
  **solo 2027 del RBD 1520** (también agrega el texto canónico a `curso.curso_textos`). Decisión: el histórico 2022-2026 NO se reescribe salvo orden del dueño
  (`--anios`, `--rbd` o `--todos-los-colegios`, con `--confirmo-respaldo` para años anteriores a 2027); como los filtros ya deduplican por clave, no hace falta para
  que la pantalla funcione. `apply_prematricula_2027.py` ahora genera el texto canónico.

## Relación con otros documentos
Perfil `Planificacion_SLEP` y matriz de permisos: steering 20. Suspensión de clases en trámite (mismo despliegue): steering 21.

## ORDEN DE DESPLIEGUE (migraciones ANTES del restart)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
# Cada migración: DRY-RUN primero, luego --apply. Orden:
./venv/bin/python apply_rol_planificacion_migration.py         # y con --apply
./venv/bin/python apply_suspension_clases_migration.py         # y con --apply
./venv/bin/python apply_oferta_educativa_migration.py          # y con --apply
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Requisitos previos: `apply_auditoria_registro_migration.py` y las migraciones del libro de clases (steering 21), y `produccion/13_poblar_cursos.py`
para que existan los cursos. Dar el perfil `Planificacion_SLEP` es una acción de TI en Usuarios y perfiles > Usuarios SLEP.

## Pendientes
- Alertas de reconocimiento oficial por vencimiento de resolución (hoy solo se registra el número y la fecha).
- Catálogo de colegios para los selectores numéricos de monitoreo y seguimiento.
- Integrar la oferta con cupos del SAE (fuente de datos por definir, ver steering 07).
## Anulación y ocupación (dic 2026)
Una matrícula `Anulada` queda fuera de las definiciones de «Matriculado» y «En proceso» (solo cuentan Activa y Pendiente Retiro sin retiro, y las pre-matrículas), así que anular **libera el cupo** en la grilla, el wizard y el monitoreo sin tocar `reglas_oferta`. Ver steering 26.

## Relación con la lista SAE (dic 2026, steering 27)
La lista SAE aporta, por colegio, los alumnos «nuevo» que deberían matricularse. El resumen SAE los cruza con las matrículas y muestra los **nuevos pendientes** y las **pre-matrículas fuera de la lista**, útiles para anticipar la ocupación. No cambian las definiciones de matriculado, en proceso ni vacantes de esta oferta: los nuevos pendientes no descuentan cupos hasta que se matriculan. Una excepción SAE no altera la capacidad: si el curso queda sobre ella, el aviso de oferta sigue igual (sin bloquear).

## Estructura confirmada del proceso anual (dic 2026, steering 28)
La estructura de cursos y cupos que el Director/a confirma para el año se guarda en `oferta_educativa` (capacidad y cupos obligatorios al confirmar; reconocimiento oficial sigue opcional). La pantalla `/proceso-anual` precarga la estructura desde el año anterior y, al confirmar, las filas pasan a ser la oferta vigente del año: alimentan la grilla, el aviso del wizard y el monitoreo de esta oferta sin cambiar las definiciones de matriculado, en proceso ni vacantes.

## Bloqueo de sobrecupo en el servidor (cambia la decisión 1 solo para este caso)
- Decisión del dueño: «bloquea en servidor, que el Director/a se encargue de matricular en esos casos». Si el curso destino tiene `capacidad_autorizada` registrada y la matrícula lo dejaría sobre ella (matriculados + en proceso + 1 > capacidad, el mismo conteo del aviso), `crear_nueva_matricula_db` y el cambio de curso responden **409** a Matriculador y Docente_Jefe: «el curso no tiene vacantes ... debe realizarla el Director/a».
- Pueden matricular igual el Director/a (`Colegio`) y TI (`admin_slep`), con el flujo de sobrecupo con resolución existente (`roles.puede_matricular_sobre_capacidad`, espejo `puedeMatricularSobreCapacidad`).
- No bloquea: curso sin capacidad registrada, sin tablas de oferta o fallo de lectura (SAVEPOINT); confirmar la renovación de una pre-matrícula ya existente (ya está en «en proceso»); reasignar a un alumno ya contado en el mismo curso.
- Regla pura en `reglas_oferta.bloquea_sobrecupo` y `mensaje_sobrecupo`; servicio `oferta_service.exigir_vacante_curso`. El wizard (`NuevaMatricula.tsx`) muestra un aviso rojo y no deja avanzar a esos roles; el servidor es la autoridad. Para el resto de los avisos la decisión 1 sigue igual (no bloqueantes).

## Sobrecupo por matriculados reales, contador por curso y «No renueva» general (rama `ocupacion-curso`, marcha blanca 2027)
Estado: IMPLEMENTADO en la rama `ocupacion-curso`. Sin migración. Problema real: pre-matrículas de alumnos antiguos que no volverán dejaban el curso «lleno» (matriculados + en proceso) y bloqueaban a los alumnos nuevos del SAE (409 a Matriculador y Docente_Jefe).
- **Regla nueva (reemplaza la del bloque anterior; la decisión 1 de aviso no bloqueante sigue)**: Matriculador y Docente_Jefe reciben 409 **solo si los matriculados reales** (definición de arriba: Activa o Pendiente Retiro sin retiro y que no sea pre-matrícula, incluidas las firmadas) **ya llegaron al límite de cupos** (`reglas_oferta.bloquea_matricula_por_cupos`, `mensaje_sin_vacantes`; `oferta_service.exigir_vacante_curso`). Si matriculados < cupos pero matriculados + por confirmar >= cupos: aviso amarillo no bloqueante `por_confirmar` («Hay N pre-matrículas por confirmar en este curso; si todas confirman, quedará en sobrecupo.»). Confirmar la renovación de una pre-matrícula en su mismo curso nunca se bloquea (`ya_cuenta`). Director/a, TI y Admisión SLEP siguen matriculando sobre capacidad (`puede_matricular_sobre_capacidad`).
- **Qué número manda (límite)**: `reglas_oferta.limite_cupos` = `capacidad_autorizada` registrada (criterio vigente) y, si no hay capacidad, `cupos_ofrecidos`. Se usa en el bloqueo, los avisos, el contador y la tabla. En 62 de 338 filas 2027 `cupos_ofrecidos` < `capacidad_autorizada`; si el dueño prefiere que mande «cupos ofrecidos», es un cambio de una línea en `limite_cupos`.
- **`SQL_ES_MATRICULADO` excluye `estado_renovacion = 'No renueva'`**: antes una pre-matrícula Activa marcada «No renueva» (14 en 2027) contaba como matriculada. `bloquea_sobrecupo` (regla anterior, matriculados + en proceso + 1) queda solo para la reasignación masiva por letra del proceso anual.
- **API**: `GET /oferta/curso-destino` agrega `por_confirmar` (= `en_proceso`, que se mantiene), `cupos`, `vacantes_hoy` (= cupos − matriculados), `vacantes_si_confirman` (= cupos − matriculados − por confirmar) y `ocupacion` (`sin_vacantes`|`no_alcanza`|`ok`|`sin_datos`). `GET /oferta/ocupacion?anio&establecimiento_id` (pestaña `matriculas`, solo conteos, filtra por el alcance por curso) devuelve esos números por curso del colegio y año. La grilla acepta `estado=por_confirmar` (misma definición `SQL_ES_EN_PROCESO`).
- **Frontend**: `ContadorOcupacionCurso` («Cupos X · Matriculados Y · Por confirmar Z · Vacantes hoy V») en el paso 3 del wizard y en Confirmar renovación (bloquea solo el cambio de curso o repitente hacia un curso sin vacantes, igual que el servidor); `OcupacionPorCurso` (sección colapsable en Admisión Escolar: rojo sin vacantes hoy, amarillo si no alcanza para los por confirmar, enlace «Ver por confirmar» que filtra la grilla). `es_excedente` del wizard ahora se activa con matriculados reales >= cupos.
- **«No renueva» general**: ver steering 27 (sección «No renueva general»). Sin plazo automático de expiración (decisión del dueño).

## Barra del curso filtrado en Admisión Escolar (rama `reportes-proceso`)
Al elegir un curso (y año) en el filtro de la grilla aparece sobre la lista `BarraCursoFiltrado`: «curso · Capacidad · Matriculados · Por confirmar · Vacantes hoy · Vacantes si todos confirman», con los colores de la tabla «Ocupación por curso» (`COLOR_OCUPACION`). Usa la misma consulta (`GET /oferta/ocupacion`) que la tabla, compartida por el hook `useOcupacionPorCurso`: solo consulta cuando la tabla está abierta o hay un curso filtrado. No exige haber elegido el plan de estudio (la barra de «Ocupación en sala» existente sí). Un curso fuera de la oferta muestra «sin capacidad registrada». El curso se compara con la clave normalizada (`claveCurso`).
