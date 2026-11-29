# Contexto y prompt para el agente: Libro de Clases Digital (EDE/CEDS), fase 1 = Registro de Matrícula

## 0. Contexto real del proyecto (leer antes de proponer nada)
- Sistema RGM del SLEP Valparaíso. Backend FastAPI + psycopg2 (SQL crudo, sin ORM) en `backend/`.
  Frontend React/Vite en `frontend-matriculas/`. BD Supabase PostgreSQL, schema **`matriculas`**.
  El schema `public` lo usan otros sistemas: NO tocarlo.
- El sistema YA ESTÁ EN PRODUCCIÓN con datos reales (~92k matrículas, 34k estudiantes, 66 colegios).
  Tablas: `estudiante`, `matricula`, `apoderado`, `ficha_salud`, `establecimiento`, `catalogo_grado`,
  `catalogo_tipo_ensenanza`, `usuario`, `acceso_establecimiento`, `auditoria_matricula`,
  `asistencia_mensual`, `firma_matricula`, `encuesta_retiro`, `auditoria_exportacion`.
- Ya existe el Libro de Matrícula (PDF/XLSX): `backend/services/libro_matricula_service.py`
  (columnas según Res. Ex. 0030/2021 punto 5.2).
- Correlativo hoy: `matricula.numero_correlativo` (entero), calculado en
  `matricula_service.py` con `SELECT MAX(numero_correlativo)+1` filtrando por
  `(id_establecimiento, anio_escolar, curso)`. Sin bloqueo (riesgo de duplicados concurrentes).
- Migraciones: scripts idempotentes `backend/apply_*.py` (DRY-RUN por defecto, `--apply`).
  Toda columna/tabla nueva debe ir en uno de esos scripts.
- Tests: `cd backend; python -m pytest -q` (108 pasan). Deben seguir pasando.

## 1. Material en `csv pruebas/libro-digital/` (inspeccionar primero)
- `Mapeo de datos Libro de clases digital (EDE) - Registro de matrícula.csv`: campo de la
  Circular -> consulta/JSON sobre tablas CEDS (Person, PersonIdentifier, Organization,
  OrganizationPersonRole). ES LA ESPECIFICACIÓN A CUMPLIR.
- `Descripción de Funciones de Verificación - Hoja 1.csv` y `Funciones de Verificación - Diccionario
  de datos - Diccionario.csv`: reglas fn* que el validador del Mineduc ejecuta (ej. fn2EA datos
  obligatorios, fn2FA matriculados - bajas = inscritos en libros, fn2CA bajas con fecha/motivo/
  declaración, fn28A migrantes con IPE + convalidación, fn2DA altas con documento).
- `NDS-Reference-v7_1.xlsx - NDS Tables.csv`, `reference - tables.csv`, `CEDS-V7_1-with-Extend (2).xlsx`.
- `CEDS/`: CEDS-V13, guía del modelo 7.0 (PDF), diccionarios de ejemplo (Connecticut), plantilla v14.
- `Documentacion_Integracion_SIGE_RGM_SLEP.md`: plan de carga/conciliación SIGE -> RGM (staging).
- Página oficial: https://www.ede.mineduc.cl/desarrolladores (Bases de datos, Web Services, Seguridad,
  Libro de clases digital, Foro). El flujo oficial es: (1) mapear el modelo propio a CEDS,
  (2) ejecutar el script Python de validación del Mineduc, (3) ejecutar el contenedor local.

## 2. Hallazgos de diseño ya identificados (no los re-descubras, valídalos)
1. EDE define el correlativo como un **identificador** en `PersonIdentifier` con
   `RefPersonIdentificationSystemId = 55` (RUN = 51, IPE = 52). El estándar NO impone formato.
   La Circular exige correlativo por nivel/modalidad, único y cronológico.
2. Un formato tipo `RBD-1A-1` (curso en el código) es mala idea: el curso cambia, el correlativo no.
   Decisión propuesta: almacenar entero, único por (establecimiento, año, tipo de enseñanza/modalidad);
   el texto `RBD-AÑO-NNNN` es solo presentación derivada, no clave.
3. Roles CEDS usados por el mapeo: `RoleId = 6` estudiante. Tipos de organización:
   40 nivel, 42 sector, 43 especialidad, 44 tipo curso, 45 código enseñanza, 46 grado, curso = letra.
   Niveles 01–08 (parvularia, básica niños/adultos, especial, media HC y TP jóvenes/adultos).
4. Sexo EDE: RefSexId 1 (M) / 2 (F). Fecha nac. `yyyy-mm-dd`.

## 3. Reglas de trabajo (NO DESTRUCTIVO)
- No modificar ni eliminar tablas, columnas ni endpoints existentes. Nada de renombrar.
- Todo lo nuevo en un schema separado **`ede`** (o vistas en `matriculas`), derivado/proyectado
  desde las tablas actuales. La app actual sigue leyendo `matriculas.*` sin cambios.
- Primero SOLO LECTURA y documentación: describe lo que observas antes de cambiar nada.
- Entregar por fases, cada una con script idempotente DRY-RUN/`--apply` y tests nuevos.
- No ejecutar nada contra producción sin confirmación del dueño. Los tests no deben escribir en la BD real.

## 4. Fases
- **Fase 0 (solo lectura)**: inventario de los archivos de `libro-digital/`; tabla de brechas
  "campo de la Circular -> columna actual del RGM -> existe / parcial / falta". Salida: `GAP_MATRICULA.md`.
- **Fase 1 (correlativo)**: proponer cambio mínimo: índice UNIQUE parcial
  (id_establecimiento, anio_escolar, cod_tipo_ensenanza, numero_correlativo), asignación con
  bloqueo (advisory lock o tabla de contadores), y reporte de duplicados/huecos existentes
  ANTES de crear el índice. No renumerar datos históricos sin aprobación.
- **Fase 2 (vistas EDE)**: vistas de proyección `ede.person`, `ede.person_identifier`,
  `ede.organization`, `ede.organization_person_role` para matrícula, reproduciendo las consultas
  del CSV de mapeo. Sin copiar datos.
- **Fase 3 (validador)**: implementar en Python las fn* de matrícula (fn2EA, fn2FA, fn2CA, fn28A,
  fn2DA, fn2DB, fn2AA, fn2BA) como reporte de calidad por colegio; luego correr el script oficial del Mineduc.
- **Fase 4 (auditoría inmutable)**: evaluar si `auditoria_matricula` cumple append-only (sin
  UPDATE/DELETE para el rol de la app, con usuario, IP, motivo, valor anterior/nuevo). Proponer solo lo que falte.
- **Fase 5 (exportación)**: generar el JSON EDE desde las vistas; luego diseñar asistencia y notas.

## 5. Entrega esperada de tu primera respuesta
Descripción de lo observado, tabla de brechas, riesgos, y la propuesta de Fase 1. Sin cambios.
