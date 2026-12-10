# Ficha imprimible del estudiante y ficha en blanco

Estado: IMPLEMENTADO en la rama `ficha-imprimible`. Sin migración (usa `auditoria_exportacion`, steering 18).

## Qué incluye
- **«Imprimir ficha»** (ficha del estudiante, `features/estudiantes/components/BotonImprimirFicha.tsx`): `GET /estudiante/{rut}/ficha-pdf?anio=`.
  PDF institucional (`services/pdf_ficha_estudiante.py`, estilo `pdf_institucional`: logos Mineduc y E02, RBD) con datos personales (RUN/IPE, nombres,
  fecha de nacimiento, sexo, nacionalidad, domicilio estructurado, correos), apoderado titular y suplente, padre y madre si existen en la ficha EDE,
  matrícula del año del colegio del usuario (colegio y RBD, curso, estado, fecha, correlativo, estado y método de firma) y las 4 autorizaciones marcadas.
  Pie con fecha, hora y usuario.
- **«Ficha en blanco»** (Admisión Escolar, `BotonFichaEnBlanco.tsx`): `GET /matriculas/ficha-en-blanco?anio=&establecimiento_id=`. Mismo formulario con líneas
  para completar a mano y el colegio y año del usuario (TI y Admisión SLEP indican el colegio). Para usar sin internet.
- Ambos con `Cache-Control: no-store`. Servicio: `services/ficha_imprimible_service.py`.

## Decisiones (no re-decidir)
1. **Sin datos de salud** (decisión del dueño), sin restricciones de personas (steering 29) y sin encuestas de retiro: esas tablas ni se consultan y el generador
   solo dibuja las claves documentadas (test: una clave `salud` en el diccionario no se dibuja).
2. **Quién** (`roles.puede_imprimir_ficha`, espejo `puedeImprimirFicha`): Colegio, Matriculador, Docente_Jefe, Visualizador_Colegio, admin_slep y Admision_SLEP.
   UATP, Visualizador_SLEP y Planificacion_SLEP: 403.
3. **Alcance**: un perfil de colegio solo imprime alumnos con matrícula (no anulada) en su colegio; fuera del colegio o del alcance por curso responde 404 uniforme
   «Estudiante no encontrado.» (se evalúa con `estudiante_en_alcance`; además se llama a `verificar_acceso_estudiante_db`). TI y Admisión SLEP imprimen cualquier alumno.
   Un alumno sin matrícula del año se imprime igual con la sección de matrícula vacía.
4. **Auditoría**: cada impresión inserta una fila en `auditoria_exportacion` con tipo `ficha_estudiante` o `ficha_en_blanco`, formato `pdf`, usuario (JWT) y fecha;
   `filtros` guarda solo `id_estudiante`, `id_matricula` y `anio` (nunca el contenido ni el RUN). Si la tabla no existe la impresión no se bloquea (queda error en `journalctl`).
5. Sin migración nueva ni cambios de roles.

## Despliegue
`git pull`, restart del backend y `npm ci && npm run build`. No hay migraciones.
