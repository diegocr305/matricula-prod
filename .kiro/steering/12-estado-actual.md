# Estado actual del proyecto — "dónde quedamos"

Fecha: octubre 2026. Documento de PUNTO DE CONTROL para retomar sin perder el hilo.
Resume los dos frentes activos: (1) el PILOTO del RBD 1520, que es el foco
operativo real, y (2) la ANALÍTICA DE ASISTENCIA, mejora a futuro para el director.

Contexto: la reunión con Dirección Ejecutiva ya ocurrió y fue un éxito. El sistema
RGM está en producción (`matricula.slepvalparaiso.gob.cl`).

---

## FRENTE 1 — Piloto RBD 1520 (Liceo Bicentenario Marítimo) · FOCO ACTUAL

Estado: herramientas y pasos LISTOS; ejecución pendiente del "ya" del dueño y de
conseguir las fechas de nacimiento de los 861 alumnos nuevos.

### Hecho
- Plan de puesta en producción documentado: `backend/produccion/PLAN_PRODUCCION.md`.
- Herramientas (todas DRY-RUN por defecto, en `backend/produccion/`):
  - `01_respaldo.py` (pg_dump; fallback CSV) — PROBADO.
  - `02_diagnostico.py` (solo lectura; genera listas) — PROBADO.
  - `03_reconciliar_2026.py` (UPSERT 2026 desde el Excel del formulario) — PROBADO DRY-RUN.
  - `04_limpiar_2027.py` (borra pruebas 2027 en orden FK) — PROBADO DRY-RUN.
  - `05_piloto_bicentenario.md` (paso a paso de re-ejecución del piloto).
- `apply_prematricula_2027.py` idempotente para pre-crear la renovación 2027 del colegio 17.
- `ESCUELAS_A_CONTACTAR.md` (NO versionado por privacidad): 861 alumnos nuevos en
  52 escuelas, para pedirles fecha de nacimiento + verificar SIGE.

### Pendiente (para arrancar producción del piloto)
1. Conseguir **fecha de nacimiento** de los 861 nuevos (bloquea su creación; el Excel
   no la trae). Vía `ESCUELAS_A_CONTACTAR.md`.
2. Revisar listas de `02_diagnostico.py`: `matriculas_2026_no_en_excel.csv` (2.239)
   y los 596 "solo-2026" sin Excel.
3. Cuando el dueño dé el "ya": respaldo → reconciliar 2026 → limpiar 2027 →
   re-ejecutar piloto (`apply_prematricula_2027.py --apply`) → verificar.
4. Decidir limpieza de usuarios de prueba (ids 1–6 en `usuario`).
5. Confirmar ventana de mantención y dónde se guarda el pg_dump.

### Datos clave de la base (medidos oct 2026)
estudiante 34.163 · matricula 92.192 (2022=20.693, 2023=19.454, 2024=18.359,
2025=18.397, 2026=14.836, 2027=453) · apoderado 13.557. Histórico 2022–2025 (SIGE)
se CONSERVA. 2027 es prueba del piloto (1 establecimiento, RBD 1520).

---

## FRENTE 2 — Analítica de Asistencia · MEJORA A FUTURO (ya entregada en base)

Estado: pestaña FUNCIONAL en producción con datos reales 2026. Es una base para
seguir construyendo cuando el director lo pida. Detalle técnico en steering 10.

### Hecho (desplegado)
- Tabla `matriculas.asistencia_mensual` creada + 88.787 filas 2026 cargadas
  (escolar 80.115 / 14.109 alumnos; vtf y adultos aparte).
- Backend: `routers/asistencia.py` + `services/asistencia_service.py`
  (`/asistencia/resumen`, `/asistencia/anios`). Solo agregados, sin datos personales.
- Frontend: pestaña **Asistencia** (`features/asistencia/PanelAsistencia.tsx`):
  KPIs con flecha de tendencia (último mes vs anterior), semáforo de riesgo por reglas,
  evolución mensual, y ranking de establecimientos MEJORES y PEORES con flecha de
  tendencia por colegio.
- Valores reales 2026: asistencia prom ~82%; semáforo rojo ~2.616 / amarillo ~3.848 /
  verde ~7.625.

### Pendiente (siguiente nivel, cuando se pida)
- **Drill-down macro → micro**: click en colegio → cursos → (con control de acceso)
  lista nominal de alumnos en riesgo. REQUIERE definir antes la política de privacidad
  de menores (quién ve la lista nominal) y validación legal. Marcado *Extremo* en EVALTIC.
- **Asistencia histórica (2022–2025)**: para comparar año contra año (hoy solo 2026).
- **Modelo predictivo de deserción**: cuando haya historia multi-año etiquetada.
- Incorporar **jardines VTF** a la BD y mostrarlos como vista separada.
- Flecha de tendencia por colegio ya está; evaluar comparación año/año cuando haya datos.

### Cómo cargar más asistencia (recurrente)
`backend/cargar_asistencia.py --apply` (idempotente, reemplaza por año; conexión
dedicada + lotes). Re-ejecutar tras cargar los 861 para subir cobertura a ~100%.

---

## FRENTE 3 — Visibilidad por rol / permisos granulares · VISIÓN A FUTURO

Estado: NO implementado. Documentado como dirección a seguir (decisión del dueño y
del director). Conecta con steering 02 (roles/auth) y steering 08 (rol Docente_Jefe).

Idea central: cada **pestaña/panel** del sistema (Matrículas, Estudiantes, Panel de
Control, **Asistencia**, Trazabilidad) será **habilitable por rol**, y cada director
de establecimiento define qué ve su gente y SIEMPRE acotado a los datos de SU
establecimiento. Hoy la visibilidad es gruesa (SLEP ve todo; Colegio ve lo suyo);
la meta es un control más fino, pestaña por pestaña.

### Casos definidos
- **Director de establecimiento**: puede ver todo lo de su colegio, o configurarse
  para ver solo ciertos paneles/dashboards. El director decide. Sus datos = su RBD.
- **Profesor jefe** (rol nuevo `Docente_Jefe`, ver steering 08): el director le da la
  **responsabilidad de pre-matricular a su curso**. Ese profesor SOLO verá:
  - La pestaña **Estudiantes** acotada a su curso.
  - La pestaña **Matrículas** acotada a su curso (para pre-matricular/renovar).
  - NO ve Panel de Control, Asistencia global, ni otros cursos.
- La **habilitación es por solicitud a cada director** (no automática): el director
  pide/activa los accesos de sus profesores jefes.

### Implicancias técnicas (cuando se implemente)
- Requiere `id_curso` en `acceso_establecimiento` (hoy solo `id_establecimiento`),
  tal como anota steering 08.
- Requiere un mapa de "qué rol ve qué pestaña" tanto en el frontend (menú del Layout
  y tarjetas del Home) como en el backend (guards por endpoint).
- La pestaña **Asistencia** entra en este esquema: el director decide si la ve; el
  profesor jefe NO la ve (o solo su curso, a definir).

### Nota de UI (hecho)
La pestaña **Asistencia** está disponible desde DOS lugares: el menú superior del
Layout y una **tarjeta "Panel de Asistencia" en el Home** (`features/home/NuevoInicio.tsx`,
agregada; grid ajustado a 5 columnas para admin / 4 para colegio). Hoy la ven todos
los perfiles; cuando se implemente el control de visibilidad por rol, se condicionará
igual que la tarjeta de Auditoría (patrón `puedeVerAuditoria`).

---

## Mapa de documentos (para orientarse)
- `.kiro/steering/01`–`09`: arquitectura, auth, operación, servidor, firma, caso borde,
  visión/roadmap, post-reunión DEE, versionado/UI.
- `.kiro/steering/10-analitica-asistencia.md`: dominio asistencia (fuente, reglas, tabla, panel).
- `.kiro/steering/11-plan-produccion.md`: plan de limpieza/reconciliación.
- `.kiro/steering/12-estado-actual.md`: ESTE documento (punto de control).
- `.kiro/steering/21-nucleo-academico.md`: libro de clases (calendario, cursos, asistencia diaria, calificaciones) y orden de despliegue.
- `.kiro/steering/22-integracion-sige-ws.md`: cliente del web service SIGE (semilla, validación de alumnos, tipos, cursos, asistencia), bitácora, checklist de aprobación técnica y despliegue.
- `.kiro/steering/23-oferta-educativa.md`: oferta educativa por curso (reconocimiento oficial, capacidad, cupos, vacantes), monitoreo SLEP, perfil Planificacion_SLEP y despliegue de la rama oferta-suspensiones (incluye suspensión de clases en trámite, steering 21).
- `.kiro/steering/26-anulacion-alertas-avisos.md`: anulación de matrícula, avisos internos, alerta de matrícula en otro colegio, correo automático al quedar Firmada, términos y privacidad. Migraciones NO aplicadas.
- `.kiro/steering/27-admision-sae.md`: lista de resultados del SAE (RBD 1520), reglas defensivas de matrícula, excepción del Director/a, «No renueva (SAE)», resumen y carga. Migración NO aplicada.
- `backend/produccion/`: herramientas + PLAN_PRODUCCION.md + pasos piloto.
- `csv pruebas/asistencia/`: análisis exploratorio y cruce (scripts; datos NO versionados).

## Repos / deploy (recordatorio)
- Publicar: `git push prod main`. Servidor: `git pull origin main`.
- Deploy backend: `sudo systemctl restart matriculas-backend`.
- Deploy frontend: `cd frontend-matriculas && npm run build`.
- Ctrl+F5 por caché de Cloudflare. Detalle en steering 03/04.

---

## Último estado en prod/main (asistencia)
Último commit relevante: tarjeta de Asistencia en el Home + flechas de tendencia por
colegio + indicador de variación en KPIs. Todo en `prod/main`. Para que el SERVIDOR lo
refleje, falta que el dueño corra `git pull origin main` + restart backend
(si cambió backend) + `npm run build` del frontend + Ctrl+F5 (ver steering 03/04).


## Proceso anual 2027 (dic 2026)
- `.kiro/steering/28-activacion-proceso-anual.md`: pre-matrícula generalizada, activación del proceso por colegio con confirmación del Director/a, proyección demanda contra cupos, alertas, gate con bandera y monitoreo SLEP. Rama `proceso-anual-2027`; migración y DRY-RUN contra la BD NO aplicados.
- `.kiro/steering/30-reportes-y-vista-ejecutiva.md`: vista ejecutiva del proceso de matrícula (Director Ejecutivo, UATP), foto diaria, semáforo de avance en el Panel e informes semanales por correo. Rama `vista-ejecutiva`; migración NO aplicada.
