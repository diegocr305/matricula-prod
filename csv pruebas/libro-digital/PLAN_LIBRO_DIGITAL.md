# Plan Libro de Clases Digital — SLEP Valparaíso (BORRADOR para decidir)

Estado: propuesta basada en la lectura de los documentos. Nada implementado. Las estimaciones son
de orden de magnitud (1 desarrollador + asistente IA), a confirmar tras la Fase 0 de la V1.

## 1. Fuentes leídas
| Documento | Qué aporta |
|---|---|
| Res. Ex. 0030/2021 + modificación Res. Ex. 0432/2023 (Circular de registros, OCR) | Qué registros existen, contenido mínimo, reglas del formato digital, baja por ausencia prolongada |
| ORD 1355/2023 (SIE) | Aclaraciones: digital es voluntario, no coexisten formatos, exportable, trazabilidad, SIE no certifica proveedores |
| Res. Ex. 3.355/2020 y 917/2021 (Estándar de Datos, EDE) | Basado en CEDS 7.1; protocolo de traspaso (BD oficial cifrada) |
| Res. Ex. 0700 (registros de Educación Parvularia, OCR) | Variante para parvularia: libro técnico pedagógico, planificación, evaluación para el aprendizaje |
| Mapeo EDE (65 campos, registro de matrícula) | Especificación campo a campo contra tablas CEDS |
| Funciones de verificación (99 reglas fn*) | Lo que el validador del Mineduc revisa |
| NDS Reference 7.1 (916 tablas CEDS) | Modelo destino; se usa un subconjunto |

Textos OCR en `referencias/extraido/` (script `ocr_pdfs.py`). Las figuras escaneadas no son legibles.

## 2. Reglas legales que condicionan el diseño
1. **Orden obligatorio**: solo puede usarse libro de clases digital si el establecimiento ya opera el
   **registro de matrícula digital** (Circular punto 6; ORD 1355). => la V1 es requisito de todo lo demás.
2. **No coexisten formatos**: mientras el libro sea digital, el papel no vale. Y quien opte por un formato
   debe usarlo "en los mismos términos respecto de todos los registros". => un colegio no puede declarar
   oficial el libro digital hasta tener los 6 registros. Antes de eso, las V2–V4 se usan en **marcha
   blanca** (el papel sigue siendo oficial).
3. Usar la versión vigente del estándar (CEDS 7.1), **todo exportable**, y entregable a la SIE en la visita.
4. **Trazabilidad**: toda creación/modificación/eliminación registra usuario inequívoco, fecha, hora y
   **motivo**. Correcciones de asistencia antes de declarar a SIGE.
5. **Firma del docente** por clase/bloque con un "verificador de identidad".
6. Documentos de respaldo (resoluciones, justificativos, autorizaciones, certificados) **escaneados y
   cargados** en el sistema.
7. Retención: libro de clases **5 años**; demás antecedentes al menos **3 años**.
8. La SIE no certifica proveedores: el SLEP (sostenedor) responde por completitud y veracidad.

## 3. Los registros que exige la Circular
| Registro | Contenido mínimo | Reglas fn* | Versión |
|---|---|---|---|
| Registro general de matrícula | Correlativo por nivel/modalidad, RUN/IPE, identificación, sexo (Ley 21.120), fecha nac., nivel, curso, local, fecha matrícula, domicilio, apoderados y contacto, retiro con fecha y motivo, observaciones | 13 | **V1** |
| Integridad de datos (transversal) | Consistencia entre tablas CEDS | 43 | V1 en adelante |
| a. Antecedentes generales por curso | N° de lista, N° de matrícula, datos del alumno y apoderado (deben coincidir con el RGM) | 1 | V2 (derivado del RGM) |
| b. Control de asignatura | Día, hora pedagógica, asignatura, presentes/ausentes/atrasados, observaciones, firma docente; asistencia bloque a bloque | 8 | **V2** |
| c. Control mensual de asistencia (subvenciones) | Matriz día x alumno; totales diarios y mensuales; vale la 2ª hora; altas/bajas con fecha; excedentes no cuentan; justificativos; formación dual | 15 | **V2** |
| Registro de salidas o retiros | Fecha, alumno, curso, hora salida/regreso, quién retira, firma, personas autorizadas | 2 | **V2** |
| d. Evaluaciones y sectores (leccionario) | Calificaciones 1.0–7.0 con ponderaciones; objetivos y contenidos por clase ordenados por fecha | 6 | **V3** |
| e. Anotaciones de convivencia | Anotaciones +/-, citaciones, medidas disciplinarias, reconocimientos, entrevistas | 4 | **V4** |
| f. Atención de profesionales / PIE | Equipo de aula, planificación, apoyos, logros, trabajo con familia | 4 | **V4** |
| Entrega de información | Documentos entregados con recepción conforme | 3 | V4 |
| Parvularia (Res. 0700) | Libro técnico pedagógico: planificación, evaluación para el aprendizaje, organización del tiempo | — | V4 (variante) |

## 4. Versiones propuestas
### V1 — Registro de matrícula digital conforme a EDE (base de todo)
Lo que ya hay: RGM con datos oficiales SIGE 2022–2026, auditoría, Libro de Matrícula PDF/XLSX.
Brechas conocidas: correlativo por nivel/modalidad; observaciones (cambio de apoderado, curso, nombre
social); local escolar; motivo en la auditoría; documentos de alta/baja escaneados; procedimiento de baja
por ausencia prolongada (Res. 0432/2023); proyección a tablas CEDS y exportación; validador fn*.
Fases: 0 brechas (solo lectura) · 1 correlativo · 2 schema `ede` · 3 validador (13 + 43 reglas) ·
4 exportación y validador oficial. Piloto RBD 1520. **Estimación: 4–6 semanas.**

### V2 — Asistencia diaria y control de asignatura (+ registro de salidas)
Requiere crear: catálogo de asignaturas por plan, horario y bloques por curso, **rol Docente** con
asignación curso–asignatura (`id_curso` en accesos, steering 08), firma por bloque (login Google +
confirmación), pantalla de toma de asistencia para sala (tablet/celular), control mensual derivado,
justificativos adjuntos, correcciones con motivo y visación del director, exportación de asistencia.
Bonus: alertas de ausencia de 20 y 40 días hábiles para el procedimiento de baja de la Res. 0432.
**Estimación: 8–12 semanas + marcha blanca.**

### V3 — Leccionario y calificaciones
Objetivos/contenidos por clase (idealmente desde las bases curriculares), evaluaciones con ponderaciones,
promedios por período y anual, apoyo a la promoción (notas + 85% de asistencia, Decreto 67).
**Estimación: 6–8 semanas.**

### V4 — Convivencia, PIE, entrega de información y parvularia
Anotaciones, citaciones, entrevistas y medidas; anexo PIE; registro de documentos entregados; variante
parvularia (Res. 0700). Con V2–V4 completas un colegio puede declarar el libro digital como oficial.
**Estimación: 6–8 semanas.**

Total hasta libro oficial completo: del orden de **6 a 9 meses**, más capacitación y piloto.

## 5. Decisiones del dueño (nov 2026)
1. **Piloto 1520** (datos ya limpios). **Correlativo**: el registro digital será oficial desde el inicio
   del año escolar **2027** (sin traspaso a mitad de año). 2022–2026 NO se renumeran: el registro oficial
   de esos años fue el papel y los números importados de SIGE se conservan como históricos. Para 2026 se
   calcula el correlativo EDE solo como referencia/validación, sin sobrescribir. Desde 2027 el correlativo
   se asigna por (establecimiento, año, nivel EDE 01–08) con bloqueo y único.
2. **Acceso**: al iniciar sesión se muestra un **aviso de protección de datos personales y
   confidencialidad** (Ley 19.628/21.719), que el usuario debe aceptar (se registra versión, fecha, IP).
   **Segundo factor**: PIN de 6 dígitos creado por el usuario en su primer ingreso (guardado con hash,
   bloqueo tras intentos fallidos, reinicio por TI). El mismo PIN sirve de verificador de identidad para
   la firma docente por bloque (V2). Entra en la V1 (transversal).
3. Docentes **tienen equipo y conexión** en sala: la V2 se diseña para uso en línea desde el aula.
4. **Asignaturas**: se obtienen de SIGE por establecimiento. **Horarios**: no existen en SIGE, se
   cargarán por colegio (definir en V2). **Notas**: hay PDFs oficiales de SIGE hasta 2025; su extracción
   con Python y carga histórica va en una etapa posterior (V3). 2026 aún no cierra.
5. **Jardines VTF fuera** por ahora. **Sí entran los niveles de parvularia de las escuelas**
   (código 10), con su variante de la Res. 0700 cuando corresponda.
6. Validación jurídica antes de declarar oficial cualquier registro digital: entendida, se avanza.

7. **Firma docente (V2) — decidido nov 2026**: el PIN de 6 dígitos queda SOLO como segundo factor del
   login. La firma por bloque usa TOTP (6 dígitos / 30 s) con DOS vías válidas, para no depender solo de la API:
   - **Firma Mineduc**: el docente obtiene su QR en tramites.mineduc.cl y el código se verifica con
     `apiede.mineduc.cl/otp/verify-otp` (rut, otp, DateWithTimeZone).
   - **TOTP propio del RGM** (respaldo): el docente registra un secreto generado por el sistema en Google
     Authenticator con su cuenta institucional, o en una extensión de navegador (recomendada:
     Authenticator-Extension, MIT) en un computador institucional NO compartido. Se valida localmente.
   Si la API del Mineduc falla, se acepta el TOTP propio y se registra qué vía validó cada firma.
   Capacitación: cifrado y respaldo de la extensión, perfil de navegador personal, reloj en hora automática.

## 6. Pendientes abiertos
- **Firma en SIMPLE (trámite 27), validaciones defensivas**: si la Edge Function rechaza (RUT de alumno
  inexistente, sin matrícula del año, firmante ≠ apoderado), el trámite debe mostrarlo al apoderado y no
  terminar como firmado. Revisar también por qué el JS del trámite no llamó a `sync-matricula` en la prueba
  de nov 2026 (la función responde bien con el token: probado con evento `ingreso`).
- **Apoderado sobrescrito**: al crear matrícula con un RUT de apoderado existente, el nombre quedó mezclado
  ("Diego Amones" en 24096448-1). Revisar el ON CONFLICT de crear estudiante/apoderado.
- Asistencia en marcha blanca: ¿por bloque completo o solo la 2ª hora (subvención)? (V2)
- Formato de los PDFs de notas SIGE (traer muestras para diseñar el extractor). (V3)
