# Informe del exportador EDE — Registro de Matrícula (Libro de Clases Digital, V1)

Sistema RGM, SLEP Valparaíso. Paquete `backend/ede_export/` (rama `ede-exporter`). El exportador es **solo lectura** sobre la BD de producción (solo `SELECT`/`WITH`, sesión `readonly`), genera los CSV del modelo CEDS/EDE y se valida con el contenedor oficial `edemineduc/etl` (no se reimplementó ningún validador).

> Los CSV, ZIP y LOG contienen datos personales de menores. Viven en `csv pruebas/libro-digital/salida_ede/` (ignorado por git). Este informe y el repo solo llevan conteos.

## 1. Resumen ejecutivo

- Corrida real RBD 1520, año 2026, **aprobado** en fn2FA (matriculados = inscritos), 672 alumnos, 1.780 personas. Las 99 funciones del contenedor: **72 aprueban**, 14 rechazan, 13 sin datos.
- fn2* (13): 8 aprueban, 5 rechazan. fn3* (43): 38 aprueban, 1 rechazan, 4 sin datos.
- **Ninguna falla es bug del exportador.** Todas las que no aprueban son dato faltante del RGM (con conteo), V2 (docentes, asistencia, n.º de lista, OTP, calificaciones) o contradicción de la implementación oficial con el texto normativo.
- fn3F0, F1, F2, F3, F4, F5, F6, F8, F9, FA, FC, FD, FE, FF, E2..EF, C3, DD y C4 **aprueban**. No se genera `_ForenKeyErrors.csv` con contenido (fn3F1 aprobado, archivo vacío).
- La corrida diagnóstica (`--diagnostico-solo-completos`, nunca para entregar) hace aprobar **fn2EA, fn2CB, fn28A y fn28B**: con registros completos el exportador produce lo que el validador pide. Solo queda fn2DA (documentos escaneados no incrustados en V1).
- **`OrganizationCalendar` no es exigida por ninguna función**: el resultado con y sin esa fila es idéntico (ver §5).
- Los datos del local (dirección, teléfonos, correo, web) y el código postal/depto. de las personas salen de **rellenos marcados** (`--relleno-validador`). Con rellenos fn3DD, fn3C3, fn3FC y fn3FD aprueban; **no es una entrega real**. Hay que pedir los datos reales a cada colegio.

## 2. Cómo ejecutar

```powershell
# 1) Pruebas del paquete (sin BD)
cd C:\github\matricula\.worktrees\ede-exporter\backend
python -m pytest -q -p no:cacheprovider

# 2) Solo exportar los CSV (solo lectura; DATABASE_URL solo se lee del --env-file y nunca se imprime)
python -m ede_export --rbd 1520 --anio 2026 --salida <dir>\csv --env-file C:\github\matricula\backend\.env `
    [--datos-establecimiento <json>] [--relleno-validador] [--incluir-salud] [--incluir-prematricula] [--diagnostico-solo-completos]

# 3) Exportar + validar con el contenedor oficial (copia DockerEdeCode a salida_ede\run_<rbd>_<anio>[etiqueta], exporta, corre `insert` = check, extrae el LOG y arma resumen_check_*.json)
powershell -File ede_export\ejecutar_contenedor.ps1 -Rbd 1520 -Anio 2026 -EnvFile C:\github\matricula\backend\.env -RellenoValidador `
    [-DatosEstablecimiento <json>] [-DiagnosticoSoloCompletos] [-IncluirPrematricula] [-SinCalendario] [-Etiqueta _x]

# Equivalente manual del contenedor (sin -it; ruta entre comillas por el espacio de 'csv pruebas')
docker run --rm --name etl -v "<run>\DockerEdeCode:/usr/src/ede" -w /usr/src/ede edemineduc/etl python3 parseCSVtoEDE.py insert --time 900

# 4) Resumen del LOG (solo conteos, sin RUN ni ids)
python -m ede_export.resumen_check <run>\<ts>_LOG.txt --salida <run>\resumen_check.json
```

Requisitos: Docker Desktop en marcha y `docker pull edemineduc/etl`. Si el RBD es `1234-5` o `33425..33442` (jardines VTF) el CLI termina con código 2 sin abrir conexión. Sin `--datos-establecimiento` el local lleva placeholders; sin `--relleno-validador` el CLI exige los datos reales.
`insert` ya ejecuta el `check`: para repetir una función hay que repetir `insert` (la clave de la BD se genera por corrida y `_key.txt` se borra).

## 3. Mapeo RGM → CEDS

| CSV / tabla CEDS | Origen en el RGM | Reglas |
|---|---|---|
| `Organization` | `establecimiento` (rbd, nombre) + `matricula.cod_tipo_ensenanza/cod_grado/letra_curso` | Sostenedor (tipo 11), colegio K12School (tipo 10, `ShortName`=`RBD01520`), nodos 38..46 y curso (21) con los nombres oficiales de `listValidationData.xlsx`. Id desde 2 (el 1 es Mineduc, ya viene en la plantilla). |
| `OrganizationRelationship` | jerarquía derivada | Mineduc → sostenedor → colegio → modalidad → jornada → nivel → rama → sector → especialidad → tipo de curso → código de enseñanza → grado → curso (`RefOrganizationRelationshipId`=3). Un nodo por camino. |
| `OrganizationIdentifier` | `establecimiento.rbd` | `RBD01520`, sistema 48, tipo 17. |
| `Location`, `LocationAddress`, `OrganizationLocation` | JSON del colegio (no existe en el RGM) | Un `Location`; tipos 1/2/3 para el colegio y tipo 2 para cada curso. |
| `OrganizationEmail/Telephone/Website` | JSON del colegio | Correo tipo 3; teléfonos tipos 2 y 3 en `+56`; web con `https://`. |
| `OrganizationCalendar` | año escolar | Una fila por colegio. No la exige ninguna función (§5). |
| `Person` | `estudiante`, `apoderado` | Nombres/apellidos, fecha de nacimiento (`1900-01-01` = pendiente, se omite y se cuenta), sexo 1/2, pueblo originario → `RefTribalAffiliationId`. |
| `PersonIdentifier` | `run_ipe`, `documento_extranjero`, `numero_correlativo` | 51 RUN (módulo 11, ≤ 47.000.000), 52 IPE (≥ 100.000.000), 53 doc. extranjero, 55 n.º de matrícula (≤ 4 dígitos). RUN inválido o `PEND-*` no se exporta (se cuenta). No se emite 54 (n.º de lista, V2). |
| `PersonAddress` | `estudiante.calle/numero/sector/comuna/domicilio`; `apoderado.domicilio` | Una por persona. Comuna → `RefCountyId`/`RefStateId`; `City` = comuna (el RGM no tiene ciudad). Código postal `0000000` y depto. `S/N` solo con `--relleno-validador`. |
| `PersonTelephone` | `apoderado.telefono` | Solo `+56` + 9 dígitos exactos; el resto se descarta y se cuenta. |
| `PersonEmailAddress` | `apoderado.correo_electronico`, `estudiante.correo_*` | Formato validado; tipo 1 personal, 3 institucional. |
| `PersonBirthplace` | `estudiante.nacionalidad/pais_origen` | Nacionalidad usada como país de nacimiento (igual que el mapeo oficial, campo 64). |
| `OrganizationPersonRole` | `matricula` | Alumno: rol 6 en el curso, `EntryDate`=`fecha_matricula`, `ExitDate`=`fecha_retiro` (fecha larga con zona `-03:00`/`-04:00`). Apoderado: rol 15 en el colegio. |
| `PersonRelationship` | `id_apoderado_principal/suplente`, `relacion_estudiante` | Exactamente una relación 31 por alumno (titular, `PrimaryContactIndicator`=1); suplente = 23 (Other, prioridad 2). |
| `PersonStatus` | `matricula.estado`, `tipo_matricula`, `es_excedente` | 27 matrícula definitiva (nuevo), 28 promovido (tenía matrícula el año anterior), 29 provisoria, 30 retirado definitivo (con motivo), 24 excedente, 26 práctica. |
| `PersonDegreeOrCertificate` | `apoderado.nivel_educacional` | Básica 16/17, media 18/19, técnica superior 22/23, superior 24/25, postgrado 15. |
| `PersonHealth` | `ficha_salud` (solo `--incluir-salud`) | Apagado por defecto (dato sensible de menores). |
| `K12StudentEnrollment` | `matricula` activa | Una fila por matrícula activa (`RefEnrollmentStatusId`=2, `FirstEntryDateIntoUSSchool`) para fn2FA. |

**Documentos de respaldo (tabla `Document`, `fileScanBase64` en base64).** Se leen de `documento_matricula` (más las columnas legacy `ruta_documento_traslado` y `ruta_documento_resolucion`), se descargan de Storage en solo lectura (máx. 5 MB) y se incrustan así:

| Tipo RGM | Destino en el EDE | Regla del validador que lo usa |
|---|---|---|
| `certificado_promocion`, `certificado_traslado` | `PersonStatus` 27 (matrícula definitiva) con `fileScanBase64` = `documentId` | fn2DA |
| `convalidacion_estudios` | `PersonStatus` 34 con documento, `docNumber` (id del documento en el RGM) y `Description` (observación o texto fijo) | fn28A, fn28B |
| `declaracion_baja` | `PersonStatus` 30 con documento + `Incident` (`RefIncidentBehaviorId` 33) + `IncidentPerson` del apoderado titular (tipo 43, rol 5, con fecha) | fn2CA, fn2CB |
| `resolucion` | `PersonStatus` 24 con documento | ninguna (no hay regla; se incrusta por trazabilidad) |
| `informe_ausencia`, `otro` | no se incrustan | sin contraparte en el validador |
| `apoderado.ruta_documento_tutor` | no se incrusta (conteo `documentos_tutor_sin_destino_ede`) | ninguna |

Si un alumno tiene varios documentos para el mismo destino se elige uno (promoción antes que traslado, luego el más reciente) y el resto se cuenta como `documentos_sobrantes_mismo_destino`. No se exportan `Role` ni `Ref*` (ya vienen en la plantilla). Se excluyen matrículas `Anulada`, el RBD `1234-5` y los jardines VTF 33425..33442. Si el código de enseñanza no está en la lista oficial (p. ej. 218) la matrícula se omite y se cuenta.

## 4. Corridas del contenedor (RBD 1520)

Todas con `--env-file C:\github\matricula\backend\.env --relleno-validador` y `docker run ... insert --time 900`. Resúmenes en `salida_ede/<run>/resumen_check_*.json`.

| Corrida | Comando (script) | Aprobadas / Rechazadas / S-Datos (99 fn) | fn2* aprobadas | fn3* aprobadas | Resumen |
|---|---|---|---|---|---|
| 1. Completa 2026 (real) | `-Rbd 1520 -Anio 2026 -RellenoValidador` | 72 / 14 / 13 | 8/13 | 38/43 | `resumen_check_20261129_230859.json` |
| 2. Diagnóstica 2026 | `... -DiagnosticoSoloCompletos -Etiqueta _diag` | 77 / 9 / 13 | 12/13 | 38/43 | `resumen_check_20261129_230938.json` |
| 3. Sin OrganizationCalendar | `... -SinCalendario -Etiqueta _sincal` | 72 / 14 / 13 | 8/13 | 38/43 | `resumen_check_20261129_231014.json` |
| 4. 2027 con pre-matrícula | `-Rbd 1520 -Anio 2027 -RellenoValidador -IncluirPrematricula` | 74 / 11 / 14 | 10/13 | 37/43 | `resumen_check_20261129_230818.json` |

- La corrida **diagnóstica** descarta los alumnos con algún dato obligatorio incompleto: solo demuestra que fn2EA aprueba cuando los registros están completos. Nunca se usa para entregar.
- La corrida **2027** no aporta: las 469 pre-matrículas no tienen n.º de matrícula ni fecha firmada (fn2EA: «alumno sin matricula» 469; fn3F8 queda S/Datos). Se deja documentada, no se entrega.

## 5. Resultado por función (corrida 1: RBD 1520, 2026)

Clases: **a** bug del exportador (ninguno), **b** dato faltante del RGM, **c** V2 (necesita docentes, asignaturas, horarios, asistencia, calendario u OTP), **d** contradicción de la implementación oficial con el texto normativo.

### 5.1 fn2* (13) — Registro de matrícula

| Función | Condición | Estado | Clase | Causa |
|---|---|---|---|---|
| `fn28A` | Los estudiantes migrantes tienen su IPE y documento de convalidación de estudios. | Rechazado | b | 7 alumnos con IPE sin documento de convalidación de estudios escaneado (fn28A.py:84). |
| `fn28B` | Los estudiantes migrantes tienen su IPE y el documento de convalidación de estudios no es nulo. | Rechazado | b | Los mismos 7 alumnos IPE: documento de convalidación incompleto/nulo (fn28B.py:94). |
| `fn29A` | Los estudiantes en práctica han terminado al menos el primer semestre del tercer año. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn29B` | Si la práctica se realiza durante la jornada escolar o en vacaciones existe solo un registro de matricula para | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn29C` | Los estudiantes egresados de cuarto medio y que estén realizando su práctica tienen asignado un profesor tutor | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn2AA` | Existe cargada en el sistema la resolución que autoriza al estudiante de intercambio. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn2BA` | Existe cargada en el sistema la resolución que autoriza al estudiante excedente. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn2CA` | Existe la fecha, motivo y declaración jurada del requirente o su verificador de identidad cargado en el sistem | Aprobado |  | — |
| `fn2CB` | Todos los estudiantes retirados definitivamente tienen documento e indicente relacionado a la entrega de estos | Rechazado | b + c | 64 retirados (estado 30) sin documento de retiro ni incidente de entrega: el RGM no tiene incidentes ni entrega de documentos (V2) (fn2CB.py:132). |
| `fn2DA` | Todos los alumnos nuevos con matricula definitiva poseen documento. | Rechazado | b | Exige el PDF del documento de alta (`Document.fileScanBase64`) de los 142 alumnos nuevos (estado 27). `documento_matricula` está vacía y el V1 no incrusta escaneos (fn2DA.py:41-100). |
| `fn2DB` | Todos los estudiantes matriculados bajo el decreto 152 artículo 60 tienen su documento escaneado. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn2EA` | Los alumnos tienen todos sus datos obligatorios. | Rechazado | b + d | Datos faltantes del RGM (ver tabla de motivos); además exige código postal y depto. que la norma 5.2 no pide (fn2EA.py:187 y :216, ver 'Contradicciones'). |
| `fn2FA` | El total de alumnos matriculados menos las bajas, es igual a la suma de los estudiantes inscritos en los libro | Aprobado |  | — |

**Motivos de fn2EA (corrida 1)**, por persona y sin ids (alumnos con al menos un error: 668 de 672):

| Motivo | Corrida 1 (2026) | Corrida 4 (2027, pre-matrícula) | Clase |
|---|---|---|---|
| apoderado alumno sin region | 664 | 463 | b |
| apoderado alumno sin ciudad | 664 | 463 | b |
| apoderado alumno sin comuma | 664 | 463 | b |
| apoderado alumno sin direccion | 664 | 463 | b |
| apoderado alumno sin numero telefonico | 445 | 284 | b |
| apoderado alumno sin tipo de numero telefonico | 445 | 284 | b |
| apoderado alumno sin verificador de numero primario | 445 | 284 | b |
| apoderado alumno sin email | 78 | 64 | b |
| apoderado alumno sin tipo de email | 78 | 64 | b |
| apoderado alumno sin apellido materno | 27 | 22 | b |
| alumno sin region | 3 | 2 | b |
| alumno sin ciudad | 3 | 2 | b |
| alumno sin comuna | 3 | 2 | b |
| alumno sin dirección | 3 | 2 | b |
| El estudiante no tiene un apoderdo asignado | 1 | 0 | b |

Causa de fondo del bloque «apoderado sin región/ciudad/comuna/dirección» (664 de 672): `apoderado.comuna` está vacía en 614 de los 619 titulares del 1520 y solo existe `apoderado.domicilio` compuesto. Un 48 % de esos domicilios menciona una comuna en el texto, pero extraerla de ahí es heurística y no se hizo (punto abierto 4).

### 5.2 fn3* (43) — Integridad de datos

| Función | Condición | Estado | Clase | Causa |
|---|---|---|---|---|
| `fn3C3` | Las Organizaciones tienen bien definida su localización. | Aprobado |  | — |
| `fn3C4` | El campo MaximumCapacity cumple con la siguiente expresión regular: '^[1-9]{1}\d{1,3}$' y todas las organizaci | Aprobado |  | — |
| `fn3C5` | Verificador de identidad (OTP) cumple la expresión regular. | Rechazado | c | Clave aleatoria / verificador de identidad (OTP) de docentes: V2 (firma docente TOTP). |
| `fn3CA` | Existen campos relacionados a la asistencia. | S/Datos (False) | c | No hay campos de asistencia cargados (V2: asistencia diaria). |
| `fn3D0` | Cada asignatura se encuentra asociada a un curso. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn3D1` | Las asignaturas tienen una capacidad máxima. | Aprobado |  | — |
| `fn3D2` | El campo de Asistencia no se encuentra vacío. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn3D3` | Los ClassMeetingDays corresponden a los días de la semana, y los ClassPeriod a los bloques. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn3D9` | Las asignaturas tienen sus sesiones de calendario (cuándo será la clase) y sus asistencias. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn3DA` | Existe asistencia diaria y las tasas de asistencia estan bien calculadas. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn3DD` | El establecimiento tiene su información mínima ingresada. | Aprobado |  | — |
| `fn3E0` | Hay docentes registrados (vista personList filtrada por docente) | S/Datos (False) | c | No hay docentes registrados (V2). |
| `fn3E1` | Todos los docentes tienen su título y la institución de educación ingresados en el sistema. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn3E2` | Los establecimientos tienen su RBD (identificador) | Aprobado |  | — |
| `fn3E3` | El código identificador del establecimiento RBD es correcto de acuerdo al formato. | Aprobado |  | — |
| `fn3E4` | Los cursos tienen una organización, rbd, nivel, jornada, etc. | Aprobado |  | — |
| `fn3E5` | La modalidad de cada curso está dentro de la lista permitida. | Aprobado |  | — |
| `fn3E6` | La jornada está dentro de la lista permitida. | Aprobado |  | — |
| `fn3E7` | El nivel está dentro de la lista permitida. | Aprobado |  | — |
| `fn3E8` | La rama está dentro de la lista permitida. | Aprobado |  | — |
| `fn3E9` | El sector está dentro de la lista permitida. | Aprobado |  | — |
| `fn3EA` | La especialidad está dentro de la lista permitida. | Aprobado |  | — |
| `fn3EB` | Los tipos de curso están dentro de la lista permitida. | Aprobado |  | — |
| `fn3EC` | Los códigos de enseñanza están dentro de la lista permitida. | Aprobado |  | — |
| `fn3ED` | El grado está dentro de la lista permitida. | Aprobado |  | — |
| `fn3EE` | La letra del curso está dentro de la lista permitida. | Aprobado |  | — |
| `fn3EF` | Los id del curso son equivalentes en las tablas course y organization. | Aprobado |  | — |
| `fn3F0` | La conexión con la base de datos es exitosa | Aprobado |  | — |
| `fn3F1` | La integridad referencial de los datos es correcta. | Aprobado |  | — |
| `fn3F2` | Hay personas registradas en el sistema (vista personList). | Aprobado |  | — |
| `fn3F3` | Los RUT's ingresados son válidos de acuerdo al formato. | Aprobado |  | — |
| `fn3F4` | Los IPE ingresados son válidos de acuerdo al formato. | Aprobado |  | — |
| `fn3F5` | Los e-mails ingresados cumplen con el formato | Aprobado |  | — |
| `fn3F6` | La lista de teléfonos cumple con el formato. | Aprobado |  | — |
| `fn3F7` | El número de lista cumple con el formato | S/Datos (False) | c | No hay n.º de lista (nace en el libro de clases, V2). |
| `fn3F8` | El número de matrícula cumple con el formato | Aprobado |  | — |
| `fn3F9` | Las fechas ingresadas cumplen con el formato. | Aprobado |  | — |
| `fn3FA` | La lista de afiliaciones tribales se encuentra dentro de la lista permitida | Aprobado |  | — |
| `fn3FB` | La cantidad de #Matricula == #lista == #FechasIncorporaciones | S/Datos (False) | c + d | Sin n.º de lista devuelve False aunque loguee S/Datos (fn3FB.py:25,144,149); exige #lista = #matrícula = #estado 27/28/29/33 = #estado 32 (V2). |
| `fn3FC` | La cantidad de emails corresponde con los tipos de emails ingresados | Aprobado |  | — |
| `fn3FD` | La cantidad de teléfonos corresponde con los tipos de teléfonos ingresados. | Aprobado |  | — |
| `fn3FE` | Los estudiantes tienen sus datos de nacimiento | Aprobado |  | — |
| `fn3FF` | Todos los estudiantes tienen país, región y ciudad de nacimiento. | Aprobado |  | — |

### 5.3 Resto de funciones (no aplican en V1)

Corresponden a asistencia, docentes, calificaciones, convivencia, formación dual, etc. (libro de clases, V2). Las que aprueban lo hacen en vacío (S/Datos).

| Función | Condición | Estado | Clase | Causa |
|---|---|---|---|---|
| `fn0FA` | Cada estudiante tiene al menos una persona autorizada para retirarlo del establecimiento. | Rechazado | c | Personas autorizadas para retirar al alumno: el RGM no las registra (672 alumnos sin ninguna). |
| `fn0FB` | Cuando hay un retiro, está escaneado el documento o está registrado el verificador de identidad. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn1FA` | Los alumnos retirados tienen un incidente creado, fecha, registro de entrega de información, firma digital del | Aprobado |  | — |
| `fn1FB` | Los documentos de interés general fueron entregados a un apoderado, tutor, padre o madre. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn1FC` | A los alumnos retirados se les ha entregado a sus apoderados los documentos para continuidad de estudios. | Rechazado | b + c | Entrega de documentos de continuidad de estudios a los 64 retirados: sin registro en el RGM (V2). |
| `fn4FA` | Los estudiantes tienen sus datos mínimos. | Rechazado | c + d | Falta n.º de lista, estatus 32 y profesor jefe (V2). Además 'Estudiante sin nombre' (16 alumnos sin segundo nombre) es un artefacto: concatena `FirstName || ' ' || MiddleName || ...` y en SQLite un NULL anula todo (fn4FA.py:53,164). |
| `fn5D0` | No existen asistencias de Class/section duplicadas | S/Datos (False) | c | Firmas de asistencia por clase: V2. |
| `fn5E0` | El registro de asistencia bloque a bloque es válido. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn5E1` | Al final de la jornada existe el registro de alumnos matriculados en el curso y el total de la asistencia diar | S/Datos (False) | c | Registro de matriculados por curso al cierre de jornada: V2 (asistencia). |
| `fn5E2` | Cuando falta docente, existe la observación con los datos de éste | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn5E3` | La clase con reemplazante no idóneo no es contabilizada en el cumplimiento del plan de estudio. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn5E4` | La asistencia se encuentra tomada, es decir, cada estudiante tiene alguno de los siguientes estados: Presente, | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn5E5` | La hora del registro de control de subvenciones corresponde con la segunda hora del registro de control de asi | Rechazado | c | Hora del control de subvención: V2 (asistencia). |
| `fn5F0` | La información relacionada con el cumplimiento de los programas de estudio y asistencia de los estudiantes es  | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn680` | Los registros reportados semanalmente por la empresa se encuentran ingresados en el sistema | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn681` | Los estudiantes de formación dual se encuentran identificados en el sistema. | Aprobado |  | — |
| `fn682` | Los estudiantes de formación dual se encuentran identificados en el registro de control de asistencia y asigna | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn6B0` | Todas las correcciones realizadas al registro de asistencia y asignatura se registren indicando su fecha, hora | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn6C0` | Los estudiantes excedentes estan registrados en el control de asistencia solo para efectos pedagógicos | Aprobado |  | — |
| `fn6C2` | Los alumnos excedentes (con derecho a pago) que sustituyan a otros estudiantes retirados del establecimiento c | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn6D0` | Las bajas y altas realizadas en el transcurso del periodo escolar son identificadas y establecida su fecha com | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn6D1` | No se declara la asistencia de un estudiante dado de baja. | Aprobado |  | — |
| `fn6E0` | La hora del registro de control de asistencia corresponda con la segunda hora del registro de control de asign | Rechazado | c | Hora del control de asistencia vs. n.º de lista: V2. |
| `fn6E1` | Existe el justificativo de aquellos estudiantes que ingresaron con posterioridad a la 2da hora de clases. | Rechazado | c | Justificativos de ingreso tardío: V2 (asistencia). |
| `fn6E2` | La información es consistente en aquellos casos en los cuales se ha informado a la comunidad escolar la suspen | Aprobado |  | — |
| `fn6E3` | En los casos de suspensión de clases, existe ingresado en el sistema la aprobación del calendario de recuperac | Aprobado |  | — |
| `fn6E4` | Se encuentran bien registrados los cambios de actividades al calendario escolar. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn6F0` | Existe el registro de asistencia en aquellos casos en los cuales se realizó la clase al estudiante. | S/Datos (False) | c | Registro de asistencia de clases realizadas: V2. |
| `fn6F1` | El registro contiene la información mínima | Rechazado | c | Información mínima del registro (n.º de lista): V2. |
| `fn7F0` | Las evaluaciones de los estudiantes estan todas clasificadas en formativas o sumativas. | S/Datos (False) | c | Evaluaciones: V2. |
| `fn7F1` | Las calificaciones de las evaluaciones sumativas son representadas en una escala de 1 a 7 hasta con un decimal | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn7F2` | La calificación final mínima de aprobación del estudiante es un 4.0. | Rechazado | c | Calificación final de los promovidos: V2 (calificaciones). |
| `fn7F3` | verificar que se encuentre cargado en el sistema la cantidad de calificaciones y ponderaciones que se utilizan | S/Datos (False) | c | Calificaciones y ponderaciones: V2. |
| `fn7F4` | Los cambios realizados a las escalas o ponderaciones tienen el verificador de identidad del docente y del jefe | S/Datos (False) | c | Cambios de ponderaciones: V2. |
| `fn7F5` | Existe un registro de los objetivos y contenidos de materias o actividades que son entregados por el docente e | S/Datos (False) | c | Objetivos y contenidos: V2. |
| `fn8F0` | Existe registro de la siguiente información
- Anotaciones negativas de su comportamiento
- Citaciones a los ap | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn8F1` | La aplicación y seguimiento de medidas disciplinarias relacionadas con el reglamento interno es correcto. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn8F2` | El contenido de cada registro de convivencia es correcto | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn8F3` | Las entrevistas con el apoderado y su contenido se encuentran ingresados en el sistema. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn9F0` | La información del equipo de docentes y profesionales relacionados con la formación del estudiante se encuentr | S/Datos (False) | c | Equipo docente y profesionales: V2. |
| `fn9F1` | La planificación del proceso formativo del estudiante se encuentra registrada en el sistema. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |
| `fn9F2` | El registro de la implementación y evaluación del proceso formativo del estudiante se encuentra en el sistema. | S/Datos (False) | c | Implementación y evaluación del proceso formativo: V2. |
| `fn9F3` | El registro de actividades con la familia y la comunidad se encuentra en el sistema. | Aprobado (vacuo: S/Datos) |  | Aprueba sin datos (dominio V2: no hay registros que validar). |

## 6. Brechas de datos

### 6.1 Liceo 1520 (conteos de `resumen_exportacion.json`, 2026)

| Brecha | Conteo |
|---|---|
| Adultos (apoderados) sin comuna resoluble (solo `domicilio` compuesto) | 1104 |
| Teléfonos de adultos descartados (no son `+56` + 9 dígitos; la mayoría tiene 8) | 782 |
| Adultos sin correo | 512 |
| Adultos con RUN inválido (no se exporta el RUN) | 44 |
| Adultos con RUN pendiente (`PEND-*`) | 38 |
| Adultos sin teléfono | 19 |
| Adultos con correo inválido | 10 |
| Alumnos sin comuna resoluble | 3 |
| Alumnos sin apoderado titular | 1 |
| Alumnos sin relación 31 | 1 |
| Alumnos con IPE (sin documento de convalidación) | 7 |
| Retirados (estado 30) sin documento ni incidente de entrega | 64 |
| Alumnos nuevos (estado 27) sin documento escaneado | 142 |
| Alumnos sin segundo nombre (afecta solo a fn4FA) | 16 |

Teléfonos de los 619 titulares del 1520 por largo (solo dígitos): 8 dígitos 385 (331 sin prefijo 9 + 54 con 9), 9 dígitos 197, 10 dígitos 20, ≥ 11 dígitos 12, ≤ 7 dígitos 5.

### 6.2 Todos los colegios (RBD, año 2026)

Corrida del exportador (solo lectura) para cada colegio no excluido; se descartaron los CSV y se conservan solo los conteos (`salida_ede/brechas_2026/brechas_por_colegio.json`). `—` = el colegio no tiene alumnos exportables en 2026.

| RBD | Alumnos exportados | Adultos sin comuna | Teléf. descartados | Adultos sin teléf. | Adultos sin correo | RUN adulto inválido/pend. | Alumnos sin comuna | Alumnos sin titular | Matr. omitidas (curso no mapeable) |
|---|---|---|---|---|---|---|---|---|---|
| 12146 | 479 | 147 | 27 | 10 | 98 | 26 | 6 | 344 | 0 |
| 14300 | — | — | — | — | — | — | — | — | — |
| 14678 | 114 | 149 | 9 | 12 | 38 | 26 | 1 | 2 | 0 |
| 1502 | 868 | 1430 | 916 | 30 | 458 | 312 | 38 | 57 | 0 |
| 1504 | 1222 | 1469 | 1259 | 72 | 820 | 206 | 11 | 333 | 1 |
| 1506 | 176 | 274 | 122 | 3 | 136 | 58 | 0 | 0 | 1 |
| 1507 | 515 | 0 | 0 | 0 | 0 | 0 | 23 | 515 | 0 |
| 1508 | 64 | 92 | 74 | 1 | 33 | 14 | 4 | 8 | 116 |
| 1509 | 35 | 67 | 3 | 5 | 22 | 14 | 0 | 0 | 17 |
| 1510 | — | — | — | — | — | — | — | — | — |
| 1511 | 118 | 100 | 22 | 9 | 78 | 27 | 1 | 52 | 17 |
| 1514 | 196 | 96 | 1 | 1 | 9 | 8 | 91 | 92 | 0 |
| 1515 | 1343 | 2076 | 164 | 771 | 566 | 37 | 223 | 125 | 0 |
| 1516 | 440 | 512 | 259 | 82 | 350 | 123 | 46 | 95 | 0 |
| 1517 | 546 | 755 | 430 | 46 | 306 | 252 | 37 | 43 | 0 |
| 1518 | 306 | 451 | 309 | 25 | 199 | 114 | 1 | 2 | 0 |
| 1519 | 174 | 322 | 179 | 67 | 108 | 97 | 1 | 7 | 0 |
| 1520 | 672 | 1104 | 782 | 19 | 512 | 82 | 3 | 1 | 0 |
| 1521 | 458 | 119 | 38 | 9 | 67 | 13 | 13 | 395 | 0 |
| 1522 | 453 | 665 | 43 | 12 | 302 | 64 | 1 | 1 | 0 |
| 1523 | 372 | 413 | 311 | 19 | 91 | 76 | 1 | 4 | 0 |
| 1524 | 212 | 65 | 8 | 4 | 38 | 10 | 106 | 173 | 0 |
| 1525 | 856 | 1314 | 1193 | 43 | 615 | 144 | 28 | 23 | 0 |
| 1526 | 200 | 145 | 116 | 7 | 10 | 19 | 12 | 24 | 0 |
| 1528 | 273 | 410 | 153 | 6 | 165 | 96 | 0 | 13 | 0 |
| 1529 | 493 | 743 | 349 | 56 | 320 | 201 | 4 | 31 | 0 |
| 1533 | 178 | 285 | 29 | 3 | 139 | 173 | 7 | 16 | 0 |
| 1534 | 498 | 695 | 73 | 26 | 318 | 279 | 19 | 52 | 0 |
| 1536 | 317 | 461 | 162 | 27 | 420 | 154 | 6 | 13 | 0 |
| 1537 | 248 | 384 | 291 | 22 | 109 | 114 | 10 | 21 | 0 |
| 1538 | 134 | 196 | 19 | 4 | 61 | 37 | 2 | 4 | 0 |
| 1540 | 97 | 120 | 10 | 7 | 33 | 28 | 4 | 7 | 0 |
| 1541 | 145 | 226 | 27 | 18 | 141 | 98 | 6 | 7 | 0 |
| 1542 | 367 | 296 | 13 | 7 | 131 | 47 | 330 | 9 | 0 |
| 1543 | 207 | 177 | 12 | 5 | 37 | 29 | 3 | 4 | 0 |
| 1547 | 129 | 190 | 23 | 3 | 41 | 50 | 0 | 1 | 0 |
| 1548 | 107 | 157 | 104 | 9 | 70 | 24 | 2 | 5 | 0 |
| 1549 | 755 | 842 | 53 | 3 | 72 | 6 | 52 | 107 | 0 |
| 1550 | 162 | 144 | 14 | 4 | 20 | 22 | 1 | 2 | 0 |
| 1551 | 181 | 199 | 33 | 9 | 62 | 35 | 11 | 56 | 0 |
| 1553 | 229 | 350 | 183 | 19 | 190 | 95 | 5 | 14 | 0 |
| 1554 | 234 | 310 | 133 | 8 | 145 | 75 | 6 | 29 | 0 |
| 1555 | 154 | 132 | 6 | 1 | 20 | 13 | 2 | 4 | 0 |
| 1556 | 71 | 97 | 37 | 4 | 16 | 11 | 1 | 5 | 0 |
| 1557 | 189 | 268 | 9 | 20 | 193 | 81 | 4 | 7 | 0 |
| 1563 | 82 | 76 | 14 | 8 | 24 | 17 | 10 | 31 | 0 |
| 1567 | 91 | 116 | 14 | 5 | 43 | 26 | 5 | 10 | 0 |
| 1568 | 175 | 279 | 88 | 10 | 250 | 30 | 0 | 0 | 0 |
| 1569 | 379 | 606 | 459 | 2 | 20 | 121 | 1 | 8 | 0 |
| 1570 | 263 | 225 | 95 | 7 | 79 | 38 | 6 | 7 | 0 |
| 1571 | 41 | 16 | 5 | 2 | 6 | 2 | 6 | 31 | 0 |
| 1573 | 152 | 207 | 25 | 6 | 51 | 69 | 7 | 7 | 0 |
| 1577 | 267 | 360 | 22 | 18 | 184 | 52 | 14 | 32 | 0 |
| 1578 | 237 | 397 | 57 | 52 | 277 | 128 | 4 | 9 | 0 |
| 2009 | 169 | 241 | 0 | 7 | 41 | 40 | 1 | 3 | 0 |
| **Total** | **16843** | **20970** | **8777** | **1625** | **8534** | **3913** | **1176** | **2841** | **287** |

Además hay 39 matrículas con código de enseñanza fuera de la lista oficial (p. ej. 218 Discapacidad Múltiple), omitidas y contadas.

## 7. Rellenos usados (`--relleno-validador`, no entregar)

- Datos del local: dirección, teléfonos, correo, sitio web, latitud/longitud, jornada. Ejemplo en `backend/ede_export/datos/establecimiento.ejemplo.json`. Sin ellos fn3DD, fn3C3, fn3FC y fn3FD no aprueban.
- Código postal `0000000` y depto. = `sector` o `S/N` en las direcciones de personas (fn2EA los exige; la norma no).
- La corrida diagnóstica además descarta los registros incompletos.

## 8. Particularidades de la plantilla y del contenedor

- La plantilla ya trae `Organization` id 1 (Mineduc), `Role` (6 Estudiante, 15 Apoderado, 17 Tutor práctica) y los `Ref*` poblados: no se exportan y no se usa `OrganizationId=1`.
- `insert` carga TODOS los `./csv/*.csv` por nombre de tabla; un CSV cuyo nombre no es tabla se ignora (`resumen_exportacion.json` viaja dentro del zip sin efecto); una columna inexistente rompe ese archivo.
- `_key.txt` se borra al final; la clave se genera por corrida. `PRAGMA cipher_compatibility = 3` para abrir la BD cifrada.
- Nivel técnico-profesional: el nombre oficial lleva paréntesis (`07:Enseñanza Media Técnico Profesional y Artística (Jóvenes)`), el CSV de mapeo lo trae con coma.
- La vista `jerarquiasList` usa INNER JOIN en toda la cadena: si falta un nivel intermedio el curso desaparece de fn3E4..fn3EF.
- `fn2EA` es una consulta con `GROUP BY p.PersonId` (fn2EA.py:124) y `OUTER LEFT JOIN` de direcciones (:94, :103): SQLite elige una fila arbitraria si hay varias. El exportador emite exactamente una dirección, un teléfono y un correo por adulto y una relación 31 por alumno.
- `fn3FE`/`fn3FF` registran `len(estudiantes): 142` (no los 608 activos): su consulta excluye retirados y hace joins adicionales; no se investigó por qué quedan 142.
- La dirección de `PersonRelationship` es `PersonId` = adulto, `RelatedPersonId` = alumno.
- Docker en Windows: el contenedor escribe `__pycache__` en la carpeta montada; el script usa `PYTHONDONTWRITEBYTECODE=1` y reintenta el borrado.

## 9. Contradicciones entre la implementación oficial y el texto normativo (clase d)

1. **fn3FB devuelve False con S/Datos** (fn3FB.py:25 `_r = False`, :144 `S/Datos`, :149 retorna `_r`), mientras las demás funciones aprueban en vacío. Además exige #lista = #matrícula = #estados 27/28/29/33 = #estado 32, que mezcla datos del libro de clases (V2) con el registro de matrícula.
2. **fn3FF es vacua**: `_lCL` es una lista de un booleano y `len(_lCL) > 0` es siempre verdadero (fn3FF.py:82 y :87); la regla «todos los estudiantes tienen país, región y ciudad de nacimiento» aprueba aunque falten.
3. **fn2EA exige código postal y depto.** (fn2EA.py:187 y :216 y los campos `ApartmentRoomOrSuiteNumber`/`PostalCode` de la consulta, líneas ~63-76) que el punto 5.2 de la Res. Exenta 0030/2021 no incluye (pide domicilio y datos de contacto). Obliga a rellenar un valor ficticio o a fallar.
4. **fn4FA concatena nombres con `||`** (fn4FA.py:53): un alumno sin segundo nombre queda con nombre NULL y se informa «Estudiante sin nombre» (fn4FA.py:164). 16 alumnos del 1520.
5. **fn2FA** compara matriculados contra inscritos en libros: en V1 el exportador emite una `K12StudentEnrollment` por matrícula activa, de modo que aprueba por construcción. El cuadre real contra libros de clases es V2.

## 10. Puntos abiertos (decisión del dueño, no resueltos en silencio)

1. **Colegios con varios locales.** El RGM no distingue local por matrícula (`establecimiento` solo tiene rbd, nombre y tipo de local). V1 usa un único local por RBD (el del JSON). Hay que decidir de dónde sale el local de cada curso si un RBD tiene más de uno.
2. **`OrganizationCalendar`.** Se emite una fila por colegio. Corridas con y sin ella dan resultado idéntico (corridas 1 y 3: mismas 72 aprobadas, 14 rechazadas, 13 sin datos). Ninguna función del contenedor la exige hoy. Decidir si se mantiene (por el modelo CEDS y futuro calendario escolar V2) o se quita.
3. **Reglas cuya implementación contradice el texto**: ver §9 (fn3FB, fn3FF, fn2EA, fn4FA). Conviene consultarlo con el SEREMI / EDE antes de la entrega oficial, en vez de rellenar valores ficticios.
4. **Comuna del apoderado.** Solo existe `apoderado.domicilio` compuesto. Se podría inferir la comuna del texto (≈ 48 % de los titulares del 1520 la mencionan) o pedirla al capturar; hoy no se infiere.
5. **Teléfonos de 8 dígitos** (385 de 619 titulares del 1520): probablemente móviles sin el 9 inicial. No se reconstruye el número; decidir si se normaliza `+569` + 8 dígitos.
6. **Salud.** `--incluir-salud` está apagado; el director debe decidir si se envía y con qué texto (dato sensible de menores).
7. **Excedente con/sin subvención.** El RGM solo tiene `es_excedente`; se reporta como estado 24 (sin derecho a subvención). Falta el dato para distinguir el 31.
8. **Nivel educacional HC vs TP.** El RGM no distingue enseñanza media humanístico-científica de técnico-profesional: se usa un único tipo de grado.
9. **Ciudad = comuna.** El RGM no tiene ciudad; `City` se llena con la comuna.
10. **Documentos escaneados** (fn2DA, fn2CA, fn28A/B, fn2CB, fn1FC): ya se incrustan (§3 y §12). Quedan abiertos, sin decidir:
    - **Campos del documento que el RGM no guarda.** `documento_matricula` solo tiene tipo, ruta, `fecha_documento`, observación y fecha de carga. No existe número ni fecha de resolución. Hoy `docNumber` (fn28B) se rellena con el id interno del documento y `Description` con la observación o un texto fijo; si el SEREMI espera el número real del documento de convalidación, hay que capturarlo en la subida.
    - **Catálogo de tipo de documento.** Ninguna de las seis reglas lee un tipo de documento: se identifican por `RefPersonStatusTypeId` (27, 34, 30) y, en retiro, por `RefIncidentBehavior` / `RefIncidentPersonType`. No hace falta un valor de catálogo de tipo de documento; confirmar con el SEREMI si la carga oficial lo exige.
    - **fn1FC** busca un incidente «Entrega de información para continuidad de estudios», distinto del de retiro (33) que hoy emite el exportador. El RGM no registra esa entrega: decidir si se captura.
    - **fn2CA es vacuamente verdadera hoy.** Su consulta de «cumplen» se usa como exclusión y aprueba cuando ningún retirado cumple (64 retirados sin documento: aprobada). Si se incrustan documentos solo para una parte de los retirados, puede pasar a rechazada. Revisar con el EDE antes de subir declaraciones de baja de forma parcial.
    - **fn2DA** exige documento a todos los alumnos con estado 27 (matrícula definitiva = alumno nuevo), salvo parvularia y TEL.
    - **fn28A/B** solo miran alumnos con IPE (sistema 52). Un extranjero con RUN no entra en la regla aunque tenga documento de convalidación.
11. **Correlativo 2026 duplicado por curso** (38 grupos en el 1520): fn3F8 solo valida el formato, pero el registro no cumple 5.1; la regla por nivel rige desde 2027.

## 11. Verificación

- `cd backend; python -m pytest -q -p no:cacheprovider` → 344 passed (256 previos + 84 de FEAT-001 + 4 de `test_ede_resumen_check.py`).
- `docker run --rm edemineduc/etl echo ok` → `ok`.
- Corridas 1 a 4 de la sección 4 (script `ede_export/ejecutar_contenedor.ps1`).

## 12. Corrida con documentos incrustados (RBD 1520, 2026, `-Etiqueta _docs`)

Mismo comando de la corrida 1 (`-Rbd 1520 -Anio 2026 -RellenoValidador`). Resultado: **72 aprobadas / 14 rechazadas / 13 sin datos**, igual que la corrida 1. Comparación función por función contra la corrida base: 0 diferencias (sin regresiones en las 72 aprobadas).

Descarga: 8 documentos leídos de Storage; 6 incrustados en `Document`; 1 documento de alta no incrustado (el alumno no tiene estado 27 que lo reciba) y 1 sobrante del mismo destino. `PersonStatus` pasa de 736 a 740 filas.

Hallazgo corregido: con `--env-file` el CLI solo leía `DATABASE_URL`. En un worktree sin `backend/.env` la configuración de Storage (`S3_*`) no se cargaba, el servicio caía a disco local y las 8 descargas fallaban con `FileNotFoundError` (la corrida terminaba igual, sin documentos). Ahora el CLI carga el mismo `--env-file` antes de leer Storage.

Datos del 1520 en el CSV exportado: 672 alumnos; 142 con estado 27, 2 con documento; 5 con IPE; 4 filas de estado 34 (2 de alumnos con IPE y 2 de alumnos con RUN); 64 retirados con estado 30, ninguno con documento ni incidente.

| Regla | Resultado | Motivo |
|---|---|---|
| fn2DA | Rechazada | Exige documento en los 142 alumnos con estado 27; solo 2 lo tienen. |
| fn28A | Rechazada | Cuenta solo alumnos con IPE: 5; solo 2 tienen estado 34 con documento. Los alumnos de prueba con convalidación tienen RUN (sistema 51), no entran en la regla. |
| fn28B | Rechazada | Mismos 5 alumnos con IPE; `docNumber` y `Description` completos solo en 2. |
| fn2CB | Rechazada | 64 retirados sin documento ni `Incident`/`IncidentPerson`. |
| fn1FC | Rechazada | 64 retirados sin incidente de entrega de información para continuidad de estudios. |
| fn2CA | Aprobada | Vacuamente: ningún retirado cumple y la regla compara contra ese conjunto (punto abierto 10). |

Para aprobar fn28A/B faltan 3 alumnos con IPE sin convalidación; para fn2DA, 140 alumnos nuevos sin certificado; para fn2CB, la declaración de baja de los 64 retirados.