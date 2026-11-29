# Fase 0 — Brechas del Registro de Matrícula digital (EDE) vs RGM actual

Solo lectura. Fuentes: mapeo EDE (65 campos), funciones de verificación (13 de matrícula + 43 de
integridad), esquema real `matriculas.*` y medición del RBD 1520 (piloto), nov 2026.
Leyenda: **OK** existe · **PARCIAL** existe pero incompleto o en otro formato · **FALTA** no existe.

## 1. Medición del piloto (RBD 1520, año 2026, 672 matrículas no anuladas)
| Dato | Resultado |
|---|---|
| Sin correlativo | 0 |
| Sin apellido materno / sexo / fecha nac. / domicilio / comuna | 0 |
| Sin apoderado principal | 1 |
| Apoderado con RUT pendiente (`PEND-`) | 6 |
| Apoderado sin correo | 70 |
| Retiros sin fecha o motivo | 0 |
| Alumnos IPE | 5 |
| Sin nacionalidad | 2 |
| Matrículas 2027 (pre-matrícula del piloto) | 0 — se borraron en la limpieza; hay que regenerarlas |

Global: en 2026 hay 2.243 grupos (colegio, año, código) con correlativo repetido, porque hoy se
numera por curso. Sexo viene mezclado (`Masculino`/`M`, `Femenino`/`F`): normalizable.

## 2. Campos del mapeo
| # | Campo | Estado | Dónde está hoy / qué falta |
|---|---|---|---|
| 1 | Correlativo de matrícula | PARCIAL | `matricula.numero_correlativo`, pero por curso. Debe ser por nivel EDE (decidido: desde 2027) |
| 2–3 | RUN / IPE | OK | `estudiante.run_ipe` (IPE = empieza con 100). Falta tipo de identificador explícito (51/52) → se deriva |
| 4–5 | Primer y segundo nombre | PARCIAL | `nombres` es un solo campo; se separa por el primer espacio (riesgo en nombres compuestos) |
| 6–7 | Apellidos paterno / materno | OK | |
| 8 | Sexo | OK | Normalizar a RefSex 1/2. **Nombre social (Ley 21.120): FALTA** |
| 9 | Fecha de nacimiento | OK | `1900-01-01` = pendiente: debe marcarse como dato faltante |
| 10–11 | Nivel / Curso | OK | `cod_tipo_ensenanza`, `cod_grado`, `letra_curso`. Falta construir la jerarquía Organization |
| 12 | Local escolar | PARCIAL | `establecimiento.tipo_local`; falta dirección del local y local por matrícula (principal/anexo) |
| 13–15 | Fecha matrícula / retiro / motivo | OK | |
| 16, 40 | Domicilio y comuna del alumno | OK | Texto + estructurado (calle/número/sector/comuna) |
| 17 | Observaciones | PARCIAL | `observaciones` y `motivo_cambio_curso` existen; falta registro sistemático de cambio de apoderado/curso/nombre social |
| 18–23 | Padre y madre (domicilio, teléfono, correo) | PARCIAL | Solo hay apoderado titular y suplente con `relacion_estudiante`; padre/madre que no son apoderados no se registran |
| 24 | Procedencia (libro físico) | FALTA | Derivable de la matrícula del año anterior en el RGM |
| 25–26 | Nivel educacional padre/madre | FALTA | **Las planillas de los colegios lo traen** y no se guarda |
| 27 | Con quién vive (vínculo) | FALTA | |
| 28 | Tipo de estudiante | PARCIAL | `es_excedente`, `es_alumno_practica`; falta intercambio y otros |
| 29 | Documento de identidad del país de origen | PARCIAL | `documento_extranjero`, `pais_origen` (texto libre) |
| 30 | Tipo de matrícula (provisoria/definitiva) | FALTA | |
| 31 | N° y fecha de resolución | PARCIAL | Solo excedente (`numero/fecha_resolucion_excedente`) y sobrecupo (`ruta_documento_resolucion`) |
| 32–33 | RBD / nombre establecimiento | OK | Formato EDE `RBD` + 5 dígitos (ej. `RBD01520`) |
| 34 | Modalidad (regular/especial/adulto) | OK | Derivable del código de enseñanza |
| 35 | Año escolar | OK | |
| 36–39 | Profesor jefe | FALTA | No hay docentes en el sistema (llega con el rol Docente) |
| 41–46 | Apoderado o tutor | OK | `nombres` en un campo; 6 con RUT `PEND-` y 70 sin correo en el 1520 |
| 47 | Salud | OK | `ficha_salud` (mapear a PersonHealth / PersonAllergy) |
| 48 | Excedente: resolución | PARCIAL | Número y fecha sí; archivo escaneado no siempre |
| 49 | Intercambio | FALTA | |
| 50 | Otro dato de interés (ej. PIE, prioritario) | FALTA | `ficha_salud.nee` cubre parte |
| 51–63 | Formación dual (empresa, tutor) | FALTA | Solo aplica a liceos TP con dual |
| 64 | Nacionalidad | PARCIAL | `pais_origen` texto libre; falta catálogo de países (RefCountry) |
| 65 | Etnia | FALTA | **Las planillas lo traen** y no se guarda |

Resumen: 65 campos → **OK 30 · PARCIAL 16 · FALTA 19**. De los que faltan, 13 son formación dual
(solo TP dual) y profesor jefe (V2).

## 3. Reglas de verificación del registro de matrícula (13)
| Regla | Qué verifica | Estado |
|---|---|---|
| fn2EA | Datos obligatorios completos | PARCIAL (brechas de la tabla anterior) |
| fn2FA | Matriculados − bajas = inscritos en libros de clases | Requiere libro (V2). Hoy se puede cuadrar contra SIGE |
| fn2CA | Baja con fecha, motivo y declaración jurada o verificador | PARCIAL: falta el documento/verificador |
| fn2CB | Retirados con documento entregado registrado | FALTA |
| fn2DA | Altas definitivas con documento (certificado de promoción) | FALTA (solo hay adjunto de traslado) |
| fn2DB | Matrícula por Decreto 152 art. 60 con documento escaneado | FALTA |
| fn2BA | Excedente con resolución cargada | PARCIAL |
| fn2AA | Intercambio con resolución | FALTA |
| fn28A/B | Migrantes con IPE y documento de convalidación | PARCIAL: IPE sí, convalidación no |
| fn29A/B/C | Alumnos en práctica (semestre, matrícula única, tutor) | PARCIAL: marca sí, tutor no |

## 4. Reglas de integridad (43) — agrupadas
| Grupo | Reglas | Estado |
|---|---|---|
| Estructura CEDS, integridad referencial, conexión | fn3F0, fn3F1, fn3EF, fn3F2 | Se cumplen al construir el schema `ede` (V1 fase 2) |
| Establecimiento: RBD, formato, localización, info mínima | fn3E2, fn3E3, fn3C3, fn3DD | PARCIAL: falta dirección del local |
| Curso: nivel, modalidad, código, grado, letra, tipo | fn3E4, fn3E5, fn3E7, fn3EB, fn3EC, fn3ED, fn3EE | OK derivable de catálogos |
| Curso: jornada, rama, sector, especialidad (TP) | fn3E6, fn3E8, fn3E9, fn3EA | FALTA (no se registran) |
| Formatos: RUT, IPE, correo, teléfono, fechas, n° lista, n° matrícula | fn3F3–fn3F9 | Implementable en el validador; n° de lista llega con V2 |
| Conteos: #matrícula = #lista = #fechas de incorporación; correos/teléfonos con tipo | fn3FB, fn3FC, fn3FD | PARCIAL (n° de lista V2; falta tipo de correo/teléfono) |
| Persona: nacimiento con país, región y ciudad; etnia en lista | fn3FE, fn3FF, fn3FA | FALTA región/ciudad de nacimiento y etnia |
| Verificador de identidad (OTP) | fn3C5 | FALTA → PIN de 6 dígitos (decidido) |
| Docentes con título e institución | fn3E0, fn3E1 | FALTA (V2) |
| Asignaturas, horarios, sesiones, asistencia | fn3C4, fn3CA, fn3D0–fn3D3, fn3D9, fn3DA | FALTA (V2) |

## 5. Trazabilidad (Circular 5.1 y ORD 1355)
- `auditoria_matricula`: 4.893 eventos (INSERT/UPDATE) con usuario y fecha, escritos por la aplicación.
  **No hay trigger** en `matricula` (cambios hechos por otra vía no quedan), **no guarda motivo ni IP**,
  y la tabla **se puede modificar/borrar** (no es append-only).
- `sige_carga_cambio` sí es inmutable (trigger) y sirve de modelo.
- Falta auditar igual `estudiante` y `apoderado` (hoy parcial, steering 17).

## 6. Propuesta de alcance V1 (para decidir)
**Imprescindible para el piloto 2027 (1520):**
1. Correlativo EDE por (colegio, año, nivel EDE) desde 2027, único y con bloqueo.
2. Auditoría append-only por trigger en `matricula`, `estudiante`, `apoderado`, con usuario, IP y motivo.
3. Aviso de privacidad + PIN de 6 dígitos (verificador fn3C5).
4. Campos nuevos: nombre social, tipo de matrícula (provisoria/definitiva), etnia, nivel educacional
   de padres, con quién vive, procedencia (derivada), región/ciudad de nacimiento, catálogo de países.
5. Documentos de altas y bajas (certificado de promoción, declaración de baja, convalidación de
   migrantes) con el patrón de adjuntos que ya existe.
6. Baja por ausencia prolongada (Res. 0432): registro del procedimiento y del informe.
7. Schema `ede` con las tablas CEDS del mapeo + validador de las 13 + 43 reglas + exportación.
8. Regenerar la pre-matrícula 2027 del 1520 (`apply_prematricula_2027.py`).

**Fuera de la V1:** profesor jefe, docentes, asignaturas, horarios, asistencia (V2); formación dual
(solo si algún liceo TP la tiene: confirmar); jornada/rama/sector/especialidad (cargar desde SIGE
cuando se tenga la fuente).

## 7. Decisiones del dueño (nov 2026)
1. **Formación dual**: PENDIENTE de validar (puede que algún liceo la tenga). Se diseña después.
2. **Padre y madre**: se agregan. Son obligatorios salvo que el funcionario marque una casilla
   "No se cuenta con datos del padre / de la madre" (caso borde: no existe, se desconoce). Si no marca
   la casilla, debe llenarlos.
3. **Etnia, nivel educacional de padres y nacionalidad**: se cargan desde las planillas ya subidas.
4. **Jornada / especialidad TP**: el dueño las pedirá o las obtendrá de reportes SIGE u otra fuente.

## 8. Preguntas originales
1. ¿Algún liceo del SLEP tiene formación **dual**? Si no, esos 13 campos quedan "no aplica".
2. ¿Se registran **padre y madre** aunque no sean apoderados (la Circular los pide), o basta titular y suplente?
3. ¿Cargamos **etnia, nivel educacional de padres y nacionalidad** desde las planillas ya subidas?
4. **Jornada / especialidad TP**: ¿están en las nóminas SIGE o hay que pedirlas?
