# Usuarios y perfiles (UATP) + alcance por curso

Estado: IMPLEMENTADO en la rama `uatp-usuarios`. La migración NO está aplicada y el cambio de
los 7 usuarios UATP NO está ejecutado (pendiente del dueño). Guía de pruebas:
`docs/GUIA_PRUEBAS_USUARIOS_PERFILES.md`.

## Qué resuelve
- UATP (rol nuevo `UATP`) ve todo el SLEP en solo lectura y administra los accesos de colegio
  (alta, rol, cursos, activar/desactivar). No matricula y no gestiona usuarios SLEP.
- TI (`admin_slep`) hace todo, incluido gestionar usuarios SLEP, estado del correo y correo de prueba.
- Un acceso de colegio puede acotarse a uno o varios cursos (profesor jefe o encargado de matrícula).

## Pantalla y API
- Frontend: `/usuarios` ("Usuarios y perfiles", pestaña `usuarios`) y `/presentacion`.
- API `/admin/*` (guards `requiere_gestion_accesos` = TI+UATP, `requiere_ti` = solo TI):
  `catalogo`, `accesos` (GET/POST/PUT, `/{id}/estado`), `cursos`, `historial`,
  `usuarios-slep` (solo TI), `estado-correo` y `correo-prueba` (solo TI). `GET /auth/alcance` para el wizard.

## Almacenamiento del alcance: tabla `matriculas.acceso_curso`
```
acceso_curso(id_acceso_curso PK, id_acceso FK acceso_establecimiento(id) ON DELETE CASCADE,
             anio_escolar, curso_clave, curso_etiqueta, cod_tipo_ensenanza, creado_en,
             UNIQUE(id_acceso, anio_escolar, curso_clave))
```
- Se cuelga de `acceso_establecimiento.id` (la unicidad es `(correo, id_establecimiento)`).
- **`curso_clave`**: `alcance_cursos.clave_curso` = normalizar texto, quitar tildes, minúsculas,
  quitar `°`/`º`, colapsar espacios ("8° Básico A" → `8 basico a`). Es lo que se compara. No se usa
  `cod_grado` porque el catálogo es incoherente (steering 11).
- **Año**: la concesión es por `anio_escolar`; vence sola al cambiar de año. No hay copia
  automática (8°→1° medio no es 1:1). UATP concede el curso 2027 mirando `GET /admin/cursos?anio=2027`.
- Auditoría: triggers `fn_auditoria_registro` en `acceso_curso`, `acceso_establecimiento` y `usuario`
  (esta última con 'ocultar' por `password_hash`). Migración: `backend/apply_acceso_curso_migration.py`.

## Semántica (fail-closed)
- Sin filas de curso y rol Matriculador/Colegio/Visualizador_Colegio → todo el colegio (alcance `None`).
- `Docente_Jefe` exige ≥1 curso al crear; si luego no le quedan vigentes, el alcance es vacío y no ve nada.
- Cursos solo para `Matriculador` y `Docente_Jefe`; `Colegio` y `Visualizador_Colegio` con cursos → 422.
- El alcance se lee de la BD en cada request (caché 30 s, invalidada en cada cambio de admin); nunca del cliente ni solo del JWT.
- Con alcance: 403 en libro, Excel y carga masiva; 403 en matrícula/ficha fuera de curso (también por URL directa).
- Tabla `acceso_curso` ausente (sin migración): alcance `None` y la API responde 503 al asignar cursos.

## Matriz resumida
| Capacidad | TI | UATP | Visualizador_SLEP | Colegio | Matriculador | Docente_Jefe | Visualizador_Colegio |
|---|---|---|---|---|---|---|---|
| Escribe | Sí | No | No | Sí | Sí | Sí (sus cursos) | No |
| Accesos de colegio | Sí | Sí | No | No | No | No | No |
| Usuarios SLEP | Sí | No | No | No | No | No | No |
| Estado/prueba de correo | Sí | No | No | No | No | No | No |
| Oferta educativa (monitoreo) | Sí | Sí (lee) | Sí (lee) | No | No | No | No |
| Seguimiento de suspensiones | Sí | Sí (lee) | Sí (lee) | No | No | No | No |

`Planificacion_SLEP` (etiqueta "Planificación SLEP") es un perfil interno del nivel central, solo lectura, con las mismas pestañas del Visualizador_SLEP (todas menos `usuarios`) y por tanto `oferta` y `seguimiento`. No escribe, no gestiona accesos ni usuarios SLEP y no ve Usuarios y perfiles. Quien tiene Oferta educativa: Colegio (su colegio, escribe) y Visualizador_Colegio (su colegio, lee) ven la oferta de su colegio; Matriculador y Docente_Jefe no la ven. Detalle en steering 21 (suspensiones) y 23 (oferta).

## Perfil `Admision_SLEP` («Admisión SLEP», dic 2026)
Encargada del Sistema de Admisión Escolar del SLEP. Nivel central que ve todo (mismas pestañas que Visualizador_SLEP, sin `usuarios`) y **opera en cualquier colegio**. Migración del CHECK de `rol`: `apply_rol_admision_migration.py` (DRY-RUN, luego `--apply`; NO aplicada). Helper central `roles.opera_en_cualquier_colegio` (espejo `operaEnCualquierColegio`) = TI y Admision_SLEP; `roles.es_ti` = solo TI.
| Capacidad | Admision_SLEP |
|---|---|
| Crear matrícula, confirmar renovación, retiro, traslado, cambio de curso en cualquier colegio | Sí (el colegio sale del formulario; sin gate del proceso anual) |
| Matricular sobre capacidad (sobrecupo) | Sí (como Director/a y TI) |
| Cargar lista SAE, ver resumen y exportar | Sí (con `establecimiento_id`) |
| Autorizar excepción SAE, aprobar/rechazar solicitudes, «No renueva (SAE)» | Sí, de cualquier colegio |
| Anular matrícula (mismas reglas de `reglas_anulacion.py`) y aprobar/rechazar solicitudes de anulación | Sí, de cualquier colegio |
| Ver oferta, proceso anual, seguimiento, panel, asistencia, auditoría | Sí, solo lectura |
| `/admin/*` (usuarios SLEP, accesos de colegio, estado y prueba de correo) | No (403) |
| Integración SIGE (`/sige/*`), carga masiva SIGE, cargar capacidades, reiniciar PIN | No (solo TI) |
| Confirmar/activar/cerrar proceso anual, editar oferta educativa, calendario | No |
| Tomar asistencia, firmar, crear documentos; ver documentos no compartidos | No |
Lo asigna solo TI (`ROLES_SLEP_ASIGNABLES`; UATP recibe 403), no es válido como acceso de colegio (422 a TI, 403 a UATP; la carga masiva de accesos lo rechaza) y desactivar accesos de colegio no apaga al usuario. Toda acción queda con el `id_usuario` del JWT. Tests: `backend/tests/test_roles_admision.py`.

## Reglas de la API
Correo `@slepvalparaiso.cl`; UATP solo asigna roles de colegio; nadie se desactiva ni cambia su
propio rol; no se puede dejar el sistema sin `admin_slep` activo; un correo con perfil SLEP no
puede ser acceso de colegio (409); los cursos deben existir en `matricula` de ese colegio/año.
`Planificacion_SLEP` solo lo asigna TI (está en `ROLES_SLEP_ASIGNABLES`, no en `ROLES_COLEGIO_ASIGNABLES`): UATP recibe 403 al intentarlo, no es válido como acceso de colegio (422 para TI) y la carga masiva de accesos lo rechaza. Desactivar el último acceso de colegio de alguien no apaga a un usuario `Planificacion_SLEP` (está en la lista de roles centrales).

## Correo
`FRONTEND_URL` debe ser el dominio de producción (los enlaces de retiro y cambio de curso lo usan);
el arranque loguea advertencias `[CORREO]`. Confirmación de matrícula al apoderado titular en segundo
plano, apagable con `CORREO_CONFIRMACION_MATRICULA=false`.

## Orden de despliegue
`git pull` → `apply_acceso_curso_migration.py` (DRY-RUN, revisar el CHECK de `rol`, luego `--apply`)
→ `apply_rol_planificacion_migration.py` (DRY-RUN, luego `--apply`; solo ajusta el CHECK de `rol` de `usuario` y `acceso_establecimiento` si existe y no admite `planificacion_slep`; si no hay CHECK no hace nada)
→ `produccion/cambiar_usuarios_uatp.py` (DRY-RUN, luego `--apply`) → definir `FRONTEND_URL` en
`backend/.env` → `sudo systemctl restart matriculas-backend` → `npm ci && npm run build`.

## Puntos abiertos (valor por defecto implementado)
1. Alcance en `Matriculador` y `Docente_Jefe` (ambos).
2. Alumno sin matrícula del año: solo buscable por RUN para matricularlo en un curso permitido.
3. UATP ve Auditoría (solo lectura); se apaga con `UATP_VE_AUDITORIA=False` en `roles.py` y `roles.ts`.
4. Alcance por año, sin copia automática.
5. Libro/Excel/carga masiva: 403 con alcance por curso.
6. `Visualizador_Colegio` con cursos: no permitido.
7. Desactivar acceso: la fila `usuario` queda inactiva solo si no quedan otros accesos activos.
8. Un correo con varios colegios: el login toma `es_principal DESC, id`; sin selector de colegio.
9. Correo de confirmación activo por defecto si hay correo del titular y SMTP.
10. Se desconoce si existe un CHECK sobre `rol`: revisar la salida del DRY-RUN de la migración.
- Cupos/vacantes y activar el correo obligatorio de 3° medio siguen pendientes (steering 18).

## Decisiones del review (CHANGES_REQUESTED)
- El rol y el alcance se releen de la BD en cada request (cache 30 s); bajar de rol o desactivar rige de inmediato.
- Perfiles con alcance por curso reciben 403 en Panel, Asistencia, Auditoria, Carga SIGE, /admin y exportaciones globales.
- CORREO_CONFIRMACION_MATRICULA viene en false; activar solo en el .env de produccion.
- Quitar todos los cursos a un acceso acotado se rechaza (422).
- Decision del dueno pendiente: fichas de estudiantes sin matricula en el colegio siguen visibles para perfiles acotados (comportamiento previo, necesario para traslados).
- /matriculas/procedencia/{rut} solo devuelve colegio, estado, anio y curso previos (necesario para el wizard de traslado); no se acota por curso.

## Carga masiva de accesos (dic 2026)
- `GET /admin/accesos/plantilla` (Excel con hojas Accesos e Instrucciones) y `POST /admin/accesos/carga-masiva?aplicar=false|true`
  (TI+UATP). `services/carga_accesos_service.py`: valida sin escribir (vista previa) y al aplicar usa por fila
  `crear_acceso` / `actualizar_acceso` / `cambiar_estado_acceso` (mismas reglas). Filas con error no se aplican. Max 500 filas.
- Frontend: boton "Carga masiva" en Accesos de colegio (`components/ModalCargaMasiva.tsx`).
- Manual UATP en PDF: `docs/manual_uatp/generar_manual_uatp.py` -> `Manual_UATP_Accesos_RGM.pdf`.

## Identidad de apoderados (caso "Diego Amones")
- `services/identidad_persona.py`: el nombre de una persona existente no se sobrescribe desde otro estudiante (solo
  se completa si era relleno); 409 si el nombre tipeado no calza con el RUN registrado. Cambiar el RUN de una persona
  compartida con otro estudiante crea una persona nueva en vez de renombrar la fila. Aplica a titular, suplente,
  padre y madre (ficha EDE).
- RUN del estudiante se guarda normalizado al crear (antes quedaba sin guion).

## Panel de Control reducido (Matriculador y Profesor jefe)
- Pestaña nueva `panel_reducido` (`roles.TAB_PANEL_REDUCIDO` / `'panel_reducido'` en roles.ts) para Matriculador y Docente_Jefe; `/inicio` muestra solo "Proceso de Renovación de Matrícula" y "Semáforo de Calidad del Dato" **por curso**. No ven estructura académica, comparativa anual, mapa, KPIs generales ni Asistencia. Visualizador_Colegio, Colegio (Director/a), UATP, TI y Visualizador_SLEP siguen con el Panel completo.
- Servidor: `GET /dashboard/panel-reducido` (guard `security.requiere_panel_reducido`, que NO rechaza a los acotados por curso). El colegio sale del usuario y los cursos de `alcance_cursos` (releído de la BD) vía `condicion_alcance_matriculas`; alcance vacío (Profesor jefe sin cursos vigentes) = nada; Matriculador sin cursos = todo su colegio. Año por defecto: el más reciente con proceso de renovación. El semáforo cuenta matrículas Activa y Pendiente Firma.
- Los demás endpoints (`/dashboard/estadisticas`, `calidad-dato`, `puntos-geo`, `muestra-geo`) siguen con `requiere_pestana(TAB_PANEL)`: 403 para estos perfiles aunque llamen por URL directa. Tests: `backend/tests/test_panel_reducido.py`.

## Pestaña `documentos` (steering 25)
Los 8 roles tienen la pestaña. Crean y firman Colegio, Matriculador y Docente_Jefe; anula solo Colegio (Director/a); Visualizador_Colegio lee. UATP, Planificacion_SLEP, Visualizador_SLEP y admin_slep NO ven documentos por defecto: solo los compartidos por el Director/a o un destinatario interno (`documento_acceso`).
## Anulación de matrícula y avisos (dic 2026, steering 26)
| Capacidad | TI | UATP | Visualizadores | Colegio (Director/a) | Matriculador | Docente_Jefe |
|---|---|---|---|---|---|---|
| Anular matrícula | Sí | No | No | Sí (su colegio) | No (solicita) | No (solicita, solo su alcance por curso) |
| Aprobar o rechazar solicitud | Sí | No | No | Sí | No | No |
| Ver alertas de otro colegio (seguimiento) | Sí | Sí (lee) | Sí (lee) | Las de su colegio (`/mias`) | No | No |
| Marcar alerta como gestionada | Sí | No | No | Sí (colegio de origen) | No | No |
- Helpers en `backend/roles.py` y espejo en `config/roles.ts` (no listas sueltas). Los avisos internos (campana del Layout) llegan al Director/a y a quien corresponda; no hay ruta `/avisos`.
- Un acceso acotado por curso solo solicita anular matrículas de su alcance (403 fuera de él).

## Lista SAE y excepciones (dic 2026, steering 27)
| Capacidad | TI | UATP | Visualizadores / Planificacion_SLEP | Colegio (Director/a) | Matriculador | Docente_Jefe |
|---|---|---|---|---|---|---|
| Cargar lista SAE | Sí (con colegio) | Sí (con colegio) | No | Sí (su colegio) | No | No |
| Ver resumen SAE y exportar | Sí | Sí | Sí | Sí (Visualizador_Colegio también) | Sí, solo sin alcance por curso | No (403) |
| Autorizar excepción SAE y aprobar o rechazar solicitudes | Sí | No | No | Sí (su colegio) | No | No |
| Solicitar excepción SAE | No aplica | No | No | No aplica | Sí | Sí (solo alumnos de sus cursos) |
| Marcar «No renueva (SAE)» | Sí | No | No | Sí | No | No |
Helpers: `puede_cargar_lista_sae`, `puede_ver_resumen_sae`, `puede_autorizar_excepcion_sae`, `puede_solicitar_excepcion_sae` (`roles.py` y `roles.ts`). El resumen no usa pestaña nueva: cuelga de `matriculas`.

## Solicitudes de acceso del Director/a a UATP (dic 2026, rama `guia-proceso-anual`)
Estado: IMPLEMENTADO en la rama `guia-proceso-anual`. La migración `apply_solicitud_acceso_migration.py` **NO está aplicada** (DRY-RUN real pendiente del orquestador: el worktree no tiene `backend/.env`). Hasta aplicarla, escribir responde 503 nombrando el script y leer degrada a lista vacía.
Pedido del dueño: el Director/a pide a UATP, con un formulario y datos precapturados, a quién quiere agregar a su equipo (primero, el/la Encargado/a SAE). Antes era solo por correo.

### Tabla `matriculas.acceso_solicitud`
`id`, `id_establecimiento` (FK), `id_solicitante` (FK `usuario`; del JWT), `nombre`, `correo`, `funcion` (CHECK: `encargado_sae|encargado_matricula|profesor_jefe|inspectoria|solo_consulta|otra`), `rol_solicitado` (CHECK: `Matriculador|Docente_Jefe|Visualizador_Colegio`), `cursos` JSONB (`[{anio,curso}]`), `observacion` (500), `estado` (`pendiente|aprobada|rechazada|cancelada`), `rol_aprobado`, `motivo_resolucion` (500), `id_resuelto_por`, `resuelto_en`, `id_acceso`, `creado_en`. Índice único parcial `uq_acceso_solicitud_pendiente (lower(correo), id_establecimiento) WHERE estado = 'pendiente'` (no hay dos pendientes iguales). RLS y trigger `fn_auditoria_registro`. La función y la observación viven solo aquí: `acceso_establecimiento` no se altera.

### Mapeo función a perfil (`reglas_solicitud_acceso.py` y espejo `config/solicitudAcceso.ts`; sin roles nuevos)
| Función | Perfil por defecto | Cursos |
|---|---|---|
| Encargado/a SAE del establecimiento | `Matriculador` sin cursos | no |
| Encargado/a de matrícula | `Matriculador` | opcional (acota) |
| Profesor/a jefe | `Docente_Jefe` | obligatorio, mínimo 1 del año |
| Inspectoría | `Visualizador_Colegio` | no |
| Solo consulta | `Visualizador_Colegio` | no |
| Otra función | `Visualizador_Colegio` | no |
El Director/a puede cambiar el perfil entre los tres permitidos y UATP o TI pueden corregirlo al aprobar (`validar_rol_aprobacion`). Razón del Encargado/a SAE: necesita crear y confirmar pre-matrículas y ver el resumen (`roles.puede_ver_resumen_sae` incluye Matriculador sin alcance por curso); **cargar** la lista SAE sigue siendo del Director/a (`puede_cargar_lista_sae`). Menor privilegio: Inspectoría y consulta son de solo lectura (si debe tomar asistencia se pide como Matriculador y se anota en la observación). Un Director/a nuevo (`Colegio`) no se solicita por este formulario (422).

### Flujo y reglas
1. **Solicita solo `Colegio`** (`roles.puede_solicitar_acceso_equipo`, espejo `puedeSolicitarAccesoEquipo`); colegio e `id_solicitante` salen siempre del JWT. Otros roles: 403. Una fila por persona, hasta 20 por envío (`MAX_PERSONAS`) en una sola transacción.
2. **Resuelven UATP y TI** (`requiere_gestion_accesos`, `roles.puede_gestionar_accesos_colegio`). Aprobar llama a `admin_usuarios_service.crear_acceso` con sus validaciones (dominio `@slepvalparaiso.cl`, correo de perfil SLEP 409, ya tiene acceso 409, cursos que existan 422) y recién después marca la solicitud `aprobada` con `id_acceso`; si `crear_acceso` falla, la solicitud sigue `pendiente` y el error se muestra a UATP, que puede corregir el perfil o rechazarla. Rechazar exige motivo de 10 a 500 caracteres.
3. **Avisos**: al llegar, aviso interno `solicitud_acceso_nueva` a UATP y TI con enlace `/usuarios?pestana=solicitudes` (sin correo). Al resolver, aviso interno `solicitud_acceso_resuelta` y correo al Director/a (`email_service.enviar_aviso_resultado_solicitud_acceso`, en segundo plano, por `correo_limitador`, plantilla `email_html`). Sin RUN en avisos ni correos.
4. El Director/a puede cancelar una solicitud propia pendiente. Errores de dato 403, 404, 409, 422; nunca 401.

### API `/solicitudes-acceso` (`routers/solicitudes_acceso.py`, `services/solicitud_acceso_service.py`)
Director/a: `POST ""` (`{personas:[{nombre,correo,funcion,rol?,cursos:[{anio,curso}],observacion?}]}`), `GET /mias`, `GET /cursos?anio=`, `POST /{id}/cancelar`. UATP y TI: `GET ""` (`estado`, `establecimiento_id`, `page`), `POST /{id}/aprobar` (`{rol?}`), `POST /{id}/rechazar` (`{motivo}`).

### Frontend
Pantalla `/solicitar-acceso` («Solicitar acceso para mi equipo», `features/solicitudes-acceso/SolicitarAccesoEquipo.tsx`; acepta `?funcion=sae`, que deja una fila Encargado/a SAE preseleccionada) con la lista «Mis solicitudes». Enlaces: tarjeta «Mi equipo» en Mi cuenta, ítem solo Director/a en el grupo «Mi cuenta» del menú (`navegacion.ts`) y el paso SAE del asistente (steering 28). Bandeja `features/usuarios/SolicitudesAcceso.tsx` en la pestaña interna `solicitudes` de «Usuarios y perfiles» (`useUsuarios.ts` lee `?pestana=`), con filtros de estado y establecimiento y los botones Aprobar y Rechazar.

### Matriz de permisos (se suma a la de arriba)
| Capacidad | TI | UATP | Visualizadores / Planificacion_SLEP | Colegio (Director/a) | Matriculador | Docente_Jefe | Visualizador_Colegio |
|---|---|---|---|---|---|---|---|
| Solicitar acceso del equipo | No | No | No | Sí (su colegio) | No | No | No |
| Resolver solicitudes (aprobar o rechazar) | Sí | Sí | No | No | No | No | No |

### Orden de despliegue (se suma al de arriba; migración ANTES del restart; NO aplicada)
```
cd backend
./venv/bin/python apply_solicitud_acceso_migration.py     # DRY-RUN, revisar, luego --apply
./venv/bin/python apply_aviso_resuelto_migration.py       # DRY-RUN, luego --apply (avisos por paso, steering 28)
sudo systemctl restart matriculas-backend
```
Requisitos previos: `apply_auditoria_registro_migration.py` y `aviso_usuario` (steering 26) para los avisos; sin ellos la solicitud se guarda y el aviso se omite.

### Manual UATP
`docs/manual_uatp/generar_manual_uatp.py` describe la bandeja de solicitudes de acceso en su sección 3 (aprobar o rechazar).

## Restricciones de personas sobre el estudiante (orden judicial, medida de protección; rama `parv-restric-adultos`)
Estado: IMPLEMENTADO; la migración `apply_restriccion_persona_migration.py` **NO está aplicada** (DRY-RUN contra la BD correcto). Sin ella: escribir responde 503 nombrando el script y leer devuelve lista vacía.
- **Tablas** (`matriculas`): `restriccion_persona` (tipo `no_retirar|no_informar|prohibicion_acercamiento|otra`, descripción 10 a 500, `documento_ruta` opcional vía `storage_service`, vigencia desde/hasta con NULL = indefinida, estado `vigente|revocada`, revocación con motivo; RLS y `fn_auditoria_registro(..., 'ocultar')`; índice único parcial por alumno, persona y tipo vigente) y `restriccion_persona_acceso` (registro append-only de cada consulta del detalle y del documento).
- **Registro de accesos**: tabla propia y no `auditoria_exportacion`, porque esta no guarda el alumno consultado. La marca de las grillas (`POST /restricciones/marcas`) solo indica existencia y no se registra.
- **Permisos** (`roles.puede_ver_restricciones` / `puede_gestionar_restricciones`, espejo en `roles.ts`): gestionan Director/a (colegio con matrícula vigente del alumno), TI y Admision_SLEP; ven además Matriculador, Docente_Jefe (dentro de su alcance) y Visualizador_Colegio. UATP, Visualizador_SLEP y Planificacion_SLEP: 403. Alumno fuera del colegio o curso: 404 uniforme.
- **UI**: banner rojo en la ficha con gestión, ícono en las grillas, avisos no bloqueantes en retiro (`no_retirar` exige confirmación), emisión de documentos, confirmar renovación y wizard (destaca coincidencia de RUN con titular o suplente).
- **Despliegue**: `apply_restriccion_persona_migration.py` (DRY-RUN, luego `--apply`) antes del restart; requiere `apply_auditoria_registro_migration.py`.

### Matriz de permisos de restricciones de personas (detalle en steering 29)
| Capacidad | TI | Admision_SLEP | UATP / Visualizador_SLEP / Planificacion_SLEP | Colegio (Director/a) | Matriculador | Docente_Jefe | Visualizador_Colegio |
|---|---|---|---|---|---|---|---|
| Ver alerta y detalle (`puede_ver_restricciones`) | Sí | Sí | No (403) | Sí | Sí | Sí, solo alumnos de sus cursos | Sí |
| Registrar, editar vigencia, adjuntar y revocar (`puede_gestionar_restricciones`) | Sí | Sí | No | Sí (colegio con matrícula vigente del alumno) | No | No | No |
Alumno fuera del colegio o del curso: 404 uniforme. Cada consulta del detalle y del documento queda en `restriccion_persona_acceso`.

## Educación de adultos sin apoderado (RBD 12146 y 1507)
El apoderado es opcional y el propio alumno firma. Lista parametrizable, decisiones y despliegue en steering 29. No cambia roles ni permisos.


## Panel de Control: matriculados, proceso de matrícula y egresos (rama `reportes-proceso`)
Estado: IMPLEMENTADO; sin migración. Definiciones únicas en `backend/reglas_panel_proceso.py` (reglas puras y fragmentos SQL, con espejo en Python para pruebas), usadas por `dashboard_service` (Panel completo y Panel reducido) y por el monitoreo (steering 28).
- **«Matriculados {año}»** (antes «Total activos»): matrícula vigente según steering 23. Cuenta Activa y Pendiente Retiro sin marca de pre-matrícula (incluye firmadas y matrículas nuevas ya confirmadas) y la firmada que espera pasar a Activa. **No cuenta** pre-matrículas «Por renovar», «Pendiente firma», «No renueva» ni anuladas. En años históricos (sin proceso) conserva Promovido y Repitente, así que 2022-2026 no cambian. Las tarjetas por nivel y curso y el gráfico anual usan la misma definición; el aporte de 2027 al gráfico excluye las pre-matrículas.
- **«Pre-matrículas por confirmar»**: tarjeta aparte (solo cuando hay proceso en el año): pre-matrículas «Por renovar» que el apoderado aún no confirma; pueden no concretarse.
- **Bloque «Proceso de matrícula»** (renovaciones Y matrículas nuevas): Por confirmar; Pendiente firma (renovación «Pendiente firma» + matrículas nuevas `estado='Pendiente Firma'`, desglosadas en la ayuda); Firmada separada en Clave Única y papel (`metodo_firma='manual_papel'`); Egresa / No renueva. **Avance = firmadas / (por confirmar + pendientes + firmadas)**. Antes solo contaba filas con `estado_renovacion` no nulo, así que las matrículas nuevas pendientes (p. ej. RBD 1510) no aparecían y el avance salía 100%.
- **Egresa / No renueva del año X**: marcas «No renueva» de la matrícula del año X más marcas «Egresado» o «No renueva» de la matrícula del año X-1 en el mismo colegio, mientras el alumno no tenga matrícula vigente del año X en ese colegio. Alumnos distintos. Sin año seleccionado se cuentan todas las marcas.
- Filtros: colegio, nivel y (Panel reducido) alcance por curso, releído de la BD. Para las marcas del año anterior el alcance se evalúa con el año X-1: un Profesor jefe, cuyos cursos se conceden por año, ve 0 egresos del año anterior (fail-closed); un Matriculador sin cursos ve los de todo su colegio.
- Un alumno matriculado en dos colegios cuenta una vez en el Panel global y una vez por colegio en el monitoreo (diferencia de 2 a 4 alumnos en 2027).

## Alias de parvularia en la clave de curso (rama `cursos-alcance-parvularia`)
- `alcance_cursos.clave_curso` unifica los nombres de parvularia: «Kínder»/«Kinder»/«2° nivel de transición (Kinder)»/«NT2» dan `nt2` y «Pre-kínder»/«1er nivel de transición»/«NT1» dan `nt1`, con su letra (`kinder a` == `2 nivel de transicion (kinder) a` == `nt2 a`). Básica y media no cambian. Lista única `ALIAS_PARVULARIA`; `filtros_curso.sql_clave` la traduce a SQL. `clave_texto_curso` es la clave sin alias (la usa solo `alineacion_curso_service`, que compara el nombre exacto).
- Las filas `acceso_curso` antiguas (`kinder a`) se canonizan al leerlas (`alcance_efectivo`): sin migración de datos.
- `GET /solicitudes-acceso/cursos` y `GET /admin/cursos` (`listar_cursos`) usan la misma fuente que valida `crear_acceso` (`_cursos_existentes`: matrícula real primero, luego oferta), sin duplicados por clave: un curso ofrecido siempre se puede aprobar.
