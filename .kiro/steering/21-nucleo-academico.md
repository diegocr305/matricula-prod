# Núcleo académico (libro de clases): calendario, cursos, asistencia diaria y calificaciones

Estado: IMPLEMENTADO en la rama `nucleo-academico`. Las migraciones y las cargas NO están aplicadas
(ni en desarrollo ni en producción): el dueño las ejecuta en el deploy. Todo vive en el schema
`matriculas`; no se toca `public`. Hasta aplicar cada migración, el módulo responde 503 y el resto del
sistema sigue funcionando.

## Qué incluye
- **Calendario escolar** (REX regional 2027 + régimen del colegio + modificaciones con REX).
- **Estructura**: tabla `curso` (un curso de un colegio en un año), catálogo de asignaturas, planes de estudio.
- **Asistencia diaria** por curso (toma del día, grilla mensual formato SIGE, exportación Excel/CSV).
- **Calificaciones finales históricas** (nómina SIGE) y pestaña "Calificaciones" en la ficha del alumno.

## Modelo de datos
| Tabla | Contenido |
|---|---|
| `calendario_periodo` | Hitos regionales por año/régimen (inicio y fin de clases, vacaciones, recesos). |
| `calendario_dia_especial` | Feriados, sin clases, planificación, receso, cambio de actividad con asistencia. |
| `colegio_regimen` | Régimen del colegio por año (semestral/trimestral, JEC, EPJA, receso trimestral, REX). |
| `calendario_modificacion` | Día trabajado o no trabajado por colegio/curso, siempre con número de REX. |
| `curso` | `(anio, id_establecimiento, cod_tipo_ensenanza, cod_grado, letra)` único. `curso_textos text[]` guarda los textos exactos de `matricula.curso`; se une con `m.curso = ANY(c.curso_textos)` sin tocar `matricula`. `jornada` NULL permitido (no se inventa). |
| `asignatura`, `plan_estudios`, `plan_asignatura`, `curso_asignatura` | Catálogo SIGE y planes (tablas listas; sin loader de planes). |
| `asistencia_diaria` | Una fila por alumno/curso/fecha/bloque con estado P o A. `id_bloque = 0` es el día completo. |
| `asistencia_diaria_curso` | Marca que el día fue tomado (distingue "Sin asistencia" de "todos presentes"). |
| `calificacion_final` | Nota final anual por alumno, año y subsector. `nota numeric(2,1)` NULL, `concepto` (MB/B/S/I), `eximido`. Único `(id_estudiante, anio, cod_subsector)`. CHECK: debe haber nota, concepto o eximido. |

Triggers `fn_auditoria_registro` en `curso`, `asistencia_diaria`, `calendario_modificacion`, `colegio_regimen`
y `calificacion_final`. Crecimiento futuro a notas parciales: tabla aparte `calificacion_parcial` con `periodo`
(no se crea ahora).

## Decisiones (no re-decidir)
1. **Estado inicial del día**: la pantalla precarga a todos como Presente y NADA se guarda hasta "Guardar asistencia". Un día lectivo sin fila en `asistencia_diaria_curso` se ve como "Sin asistencia".
2. **Ventana de edición**: Profesor jefe y Matriculador editan hoy y los 3 días lectivos anteriores (`VENTANA_EDICION_DIAS_LECTIVOS = 3` en `reglas_asistencia.py`). Director/a edita cualquier día lectivo pasado del año en curso. Nadie edita fechas futuras ni días no lectivos. TI, UATP y Visualizadores solo leen.
3. **Ingreso/retiro a mitad de mes**: celdas `P`, `A`, `NL` (no lectivo), `NM` (no matriculado: antes del ingreso o después del retiro), `SA` (sin asistencia). `NM` no entra en el denominador del %.
4. **Jornada** del curso sin dato: NULL, la edita Director/a o TI. No se usa en cálculos.
5. **Acta PDF**: no se parsea. La nómina XLS ya trae la nota final; el PDF solo agrega promedio, % de asistencia, situación final y profesores.
6. **Vínculo curso ↔ `matricula.curso`**: `curso_textos` (ver modelo). El alcance por curso compara `alcance_cursos.clave_curso` contra todos los textos del curso.
7. **Pestaña `academico`** (Libro de clases) para Colegio, Matriculador, Docente_Jefe, Visualizador_Colegio, Visualizador_SLEP, UATP y admin_slep. No está en `PESTANAS_SIN_ALCANCE`: los perfiles acotados la usan y el servidor filtra por su alcance. Escribe asistencia: `roles.puede_tomar_asistencia` (Colegio, Matriculador, Docente_Jefe). Configura calendario/cursos: `roles.puede_configurar_calendario` (Colegio y admin_slep).
8. **Docente de asignatura**: no se implementa. `id_bloque` ya permite asistencia por bloque más adelante.
9. **Exportación** de la grilla: Excel y CSV con formato SIGE, registrada en `auditoria_exportacion`. Un perfil acotado exporta solo sus cursos.

## Calificaciones históricas (FEAT-003)
- Origen: nómina de calificaciones SIGE (`csv pruebas/libro-digital/sige-web-service/acta-notas/`). Es HTML con extensión `.xls`, codificado latin-1. Parser puro: `services/nomina_notas_parser.py` (devuelve filas y errores, no lanza por una fila mala).
- Reglas: Calificación 0 con Nota Conceptual (MB/B/S/I) se guarda como `concepto` y nota NULL (nunca 0). Decimal con coma o punto. Duplicado alumno-subsector y filas inválidas se informan como error.
- Carga: `backend/produccion/14_cargar_notas_historicas.py` (DRY-RUN por defecto, `--apply`; `--archivo` acepta un archivo o una carpeta). Resuelve estudiante por RUN, colegio por RBD, crea los cursos y asignaturas que falten y hace UPSERT por lotes. El DRY-RUN solo lee (transacción READ ONLY).
- Archivo de ejemplo (2025, RBD 1520): 5.107 notas, 465 alumnos, 17 cursos, 32 asignaturas, 370 conceptuales, 0 errores, 0 alumnos sin match.
- Endpoint: `GET /academico/estudiantes/{rut}/calificaciones?anio=`. Guard `requiere_pestana(TAB_ESTUDIANTES)`, `verificar_acceso_estudiante_db` y `exigir_estudiante_en_alcance` (un Profesor jefe o Matriculador acotado no ve alumnos fuera de su curso). Un perfil de colegio solo ve notas de su establecimiento y recibe 403 si el alumno no tiene matrícula ni notas en él. SLEP ve todo. Promedio: solo notas numéricas. Sin datos de salud.
- Frontend: `features/estudiantes/components/CalificacionesAlumno.tsx` + `hooks/useCalificacionesAlumno.ts`, bajo el Historial RGM de la ficha. Un 503 se muestra como "Calificaciones no disponibles aún" y la ficha abre igual.

## Permisos resumidos
| Perfil | Ver libro de clases | Tomar asistencia | Configurar calendario / cursos |
|---|---|---|---|
| admin_slep (TI) | Sí | No | Sí |
| UATP, Visualizador_SLEP | Sí | No | No |
| Colegio (Director/a) | Su colegio | Sí | Su colegio |
| Matriculador, Docente_Jefe | Sus cursos (o todo el colegio sin cursos) | Sí | No |
| Visualizador_Colegio | Su colegio | No | No |

## Suspensión de clases en trámite (oferta-suspensiones)
Estado: implementado en la rama `oferta-suspensiones`; migración NO aplicada. Permite registrar una suspensión por emergencia
con el oficio y completar la REX después. Tabla propia: `calendario_modificacion` exige REX NOT NULL y no se toca.

- **Tablas** (`apply_suspension_clases_migration.py`): `calendario_suspension` (colegio, año, fecha, alcance opcional tipo/grado/letra
  con todo NULL = todo el colegio, motivo, `oficio_numero`, `oficio_fecha`, `estado`, `rex_numero`, `rex_fecha`, `motivo_rechazo`,
  `resuelta_en`) y `calendario_suspension_recuperacion` (fecha, observación, `realizada`; única por suspensión y fecha). Ambas con RLS y
  trigger `fn_auditoria_registro`. CHECK: `autorizada` exige `rex_numero`. Índice único parcial: no hay dos suspensiones no rechazadas con
  el mismo alcance y fecha (409).
- **Estados**: `en_tramite` -> `autorizada` (con REX) o `rechazada` (con motivo). Cualquier otra transición responde 409. Solo se elimina
  una `en_tramite` sin recuperaciones (registro por error).
- **Efecto en el día**: `en_tramite` y `autorizada` hacen el día NO lectivo (motivos `suspension_en_tramite` y `suspension_autorizada`, con
  etiquetas en `ETIQUETAS_TIPO`; se ven también en las celdas NL de la grilla). `rechazada` no entra al contexto: el día vuelve a ser lectivo.
  Una modificación con REX con `trabajado=True` gana a una suspensión del mismo día. Asistencia diaria y envío SIGE usan el mismo contexto.
- **Recuperaciones**: registro solo informativo. No vuelven lectivo el día de recuperación; para eso se sigue usando una modificación con REX.
- **Plazos** (constantes en `calendario_escolar.py`): `PLAZO_SOLICITUD_DIAS_HABILES = 5` (marca informativa "fuera de plazo de solicitud",
  lunes a viernes sin feriados, no bloquea) y `PLAZO_REX_DIAS = 15` (una suspensión sin REX se considera atrasada a los 15 días corridos
  desde la fecha del oficio).
- **No se bloquea** registrar una suspensión si ya hay asistencia tomada ese día: la asistencia previa queda como está.
- **Permisos**: escriben Director/a (su colegio) y TI (cualquiera, con `establecimiento_id`), vía `roles.puede_configurar_calendario`.
  UATP, Planificacion_SLEP, Visualizador_SLEP, Visualizador_Colegio, Matriculador y Docente_Jefe reciben 403 al escribir. El seguimiento
  (pestaña `seguimiento`) lo leen y exportan TI, UATP, Visualizador_SLEP y Planificacion_SLEP; Colegio recibe 403.
- **API**: `GET/POST /suspensiones` (`establecimiento_id`, `anio`), `POST /suspensiones/{id}/rex`, `POST /suspensiones/{id}/rechazo`,
  `DELETE /suspensiones/{id}`, `POST /suspensiones/{id}/recuperaciones`, `PUT|DELETE /suspensiones/{id}/recuperaciones/{rid}`,
  `GET /suspensiones/seguimiento` y `GET /suspensiones/seguimiento/exportar` (Excel; auditado en `auditoria_exportacion`,
  tipo `seguimiento_suspensiones`). `id_usuario` siempre del JWT.
- **Frontend**: sección "Suspensión de clases en trámite" en Calendario y cursos (`SuspensionesClases.tsx`) y pantalla
  `/seguimiento-suspensiones` (`features/seguimiento`), con tres listas por colegio: sin REX (con días transcurridos y marca de atrasada),
  rechazadas y recuperaciones pendientes. El selector de colegio del seguimiento es un campo numérico de `id_establecimiento`.
- **Tolerancia**: escribir sin migración responde 503 nombrando `apply_suspension_clases_migration.py`; `leer_suspensiones` devuelve `[]`
  sin tabla, así que la asistencia diaria y el envío SIGE siguen funcionando antes de migrar.

## Firma docente de la asistencia (steering 24)
Tablas nuevas: `firma_docente_perfil`, `firma_asistencia` y `firma_verificacion_log` (migración `apply_firma_docente_migration.py`). Guardar la asistencia puede llevar un código OTP (Mineduc, o respaldo TOTP del RGM): se verifica antes de guardar y, si pasa, asistencia y firma se escriben en la misma transacción. Editar un día firmado exige firmar de nuevo. Sin migración o sin código y con `FIRMA_OBLIGATORIA=false` el guardado funciona como antes. Detalle, variables y despliegue en steering 24.

## Modificaciones y suspensiones: alcance por curso (fix-ux-oferta-pin)
- En Calendario y cursos, tanto «Modificaciones autorizadas por REX u oficio» como «Suspensión de clases en trámite» eligen el alcance con el selector
  **Todo el colegio / Un curso** (`SelectorAlcance.tsx`): «Un curso» lista los cursos reales del colegio y año (tabla `curso`) y envía tipo, grado y letra;
  ya no se escriben códigos. Todos los campos tienen etiqueta visible, el botón «Agregar» siempre está activo y los errores (cliente o servidor) se muestran
  bajo el formulario. Textos de ayuda: día NO trabajado / día trabajado con ejemplo; «qué hacer después» de una suspensión.
- Validación (espejo cliente `config/alcanceCalendario.ts` y servidor `reglas_alcance_calendario.py` + `services/alcance_calendario.py`, 422 en español):
  tipo y grado enteros positivos (sin negativos ni cero), el grado exige tipo y la letra exige ambos, letra de 1 a 3 letras, fecha dentro del año, el curso
  existe en `curso` para ese colegio y año (si la tabla existe) y fechas de REX u oficio entre 2000 y 2100.

## Tolerancia a migración no aplicada
`services/modulo_academico.exigir_tablas(cur, *tablas)` consulta `to_regclass` y cachea solo el resultado positivo.
Si falta una tabla responde 503 "Módulo académico no disponible: falta aplicar la migración X" nombrando el script.
Una tabla creada después se detecta sin reiniciar.

## ORDEN DE DESPLIEGUE (migraciones ANTES del restart)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/pip install -r requirements.txt            # agrega xlrd
# Cada migración: DRY-RUN primero, luego --apply. Orden:
./venv/bin/python apply_calendario_escolar_migration.py        # y con --apply
./venv/bin/python apply_estructura_academica_migration.py      # y con --apply
./venv/bin/python apply_asistencia_diaria_migration.py         # y con --apply
./venv/bin/python apply_calificaciones_migration.py            # y con --apply
./venv/bin/python apply_rol_planificacion_migration.py         # y con --apply (perfil Planificacion_SLEP)
./venv/bin/python apply_suspension_clases_migration.py         # y con --apply (suspensión en trámite)
./venv/bin/python apply_oferta_educativa_migration.py          # y con --apply (steering 23)
./venv/bin/python apply_firma_docente_migration.py            # y con --apply (firma docente, steering 24; requiere FIRMA_* en .env)
# Cargas: DRY-RUN primero, luego --apply. Orden:
./venv/bin/python produccion/11_cargar_calendario_2027.py
./venv/bin/python produccion/12_cargar_subsectores.py
./venv/bin/python produccion/13_poblar_cursos.py
./venv/bin/python produccion/14_cargar_notas_historicas.py --archivo <nomina.xls o carpeta>
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Requisito previo: `apply_auditoria_registro_migration.py` aplicada (las migraciones abortan si falta `fn_auditoria_registro`).
La carga 14 necesita las tablas `curso` y `asignatura` (migración de estructura) y `calificacion_final`.
El archivo de notas no se versiona (datos de menores): copiarlo al servidor solo para la carga.

## Siguientes pasos (fuera de alcance de esta versión)
- PWA para apoderados y docentes (ver asistencia, notas, pedir certificados) y comunicación profesor-apoderado.
- Certificados desde la ficha del alumno.
- Cliente del web service SIGE y envío de asistencia a fin de mes (depende del convenio de interoperabilidad, en trámite por SLEP/SECREDUC).
- Firma docente con TOTP: implementada, ver steering 24.
- Asistencia por bloque y perfil "Docente" de asignatura (el modelo ya tiene `id_bloque`).
- Notas parciales por período (`calificacion_parcial`).
- Parseo del acta PDF (situación final P/R/Y y profesores por asignatura).
- Planes de estudio con datos reales (hoy solo existen las tablas).

## Actas relacionadas (steering 25)
Las actas de consejo de profesores, reunión de apoderados, entrevista con apoderado, Consejo Escolar y compromiso se gestionan en el módulo Documentos (steering 25), no en el libro de clases. Comparten la firma OTP con la asistencia.

## Certificado de alumno regular (steering 25)
El hito `inicio_clases` del calendario del año (según el régimen del colegio) es la fecha desde la que se habilita el certificado de **alumno regular**; antes se emite un certificado de matrícula (o se bloquea, según el colegio). Configuración en Calendario y cursos > «Certificado de alumno regular» (`certificado_regular_config`, migración `apply_certificado_regular_migration.py`, NO aplicada).
