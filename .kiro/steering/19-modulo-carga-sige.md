---
inclusion: manual
---
# Módulo de carga SIGE (solo TI) — decisiones y diseño (nov 2026)

Estado: EN CONSTRUCCIÓN. Paso 1 = carga en Python por línea de comandos (`python -m etl.cargar`).
Paso 2 = endpoints; paso 3 = pantalla. Hasta la interoperabilidad con SIGE, los archivos se suben a mano.

## Decisiones del dueño
1. **SIGE es la única fuente oficial de la matrícula**: alumno, curso, retiro, tipo de enseñanza.
2. **La planilla del colegio solo completa la ficha**: domicilio, correo, apoderados titular/suplente, ficha de salud.
   Solo llena campos VACÍOS; nunca pisa un dato existente.
3. **Lista aparte para revisar**: alumnos solo en la planilla (no se crean) y alumnos solo en el RGM (no se retiran
   por ausencia). Ambas salen en `lista_revisar.csv` de cada colegio.
4. **Identidad** (nombres, fecha de nacimiento, sexo): SIGE completa lo que falta, no pisa; las diferencias van a la lista.
5. **RBD 1520 protegido** (`etl.plan_carga.PROTEGIDOS`): solo se agrega lo que falta (alumnos/matrículas nuevas y campos
   vacíos). Retiros y cambios de curso de SIGE sobre alumnos existentes NO se aplican: van a la lista.
6. **Permiso**: solo `diego.cabrera@slepvalparaiso.cl` (permiso propio dentro de `admin_slep`).
7. **Aplicar por colegio**, con opción de aplicar todos (cada colegio en su propia transacción).
8. **Auditoría**: cada carga queda en `sige_carga`; cada cambio en `sige_carga_cambio` (antes/después, solo-inserción,
   un trigger impide modificar o borrar). Además `auditoria_matricula` por cada matrícula tocada. Se puede REVERTIR
   una carga completa (restaura valores solo si nadie los cambió después). Dato crudo en `sige_importacion` +
   `sige_matricula_staging` hasta el 31-12 del año siguiente (`etl/purgar_crudo.py` borra lo vencido).
9. **Retiros**: se registran como `Retirada` con fecha de SIGE y motivo:
   - `Traslado a otro establecimiento` si el alumno está vigente en OTRO colegio del SLEP (cambio de establecimiento);
   - `Desvinculado del SLEP` si no (se fue fuera del sistema).
   El front ya muestra "Trasladado" cuando el motivo contiene "traslado". Si el otro colegio se carga después,
   `reclasificar_traslados` corrige el motivo (queda en el registro de cambios).
10. **Fecha de nacimiento sin dato**: `1900-01-01` provisoria (`reglas_estudiante.FECHA_NACIMIENTO_PENDIENTE`).

## Reglas de carga por alumno (fuente SIGE)
- No está en el RGM del colegio/año: se crea la matrícula (y el alumno si no existe en el RGM).
- Está y SIGE lo retiró: se retira (o se completa motivo/fecha si ya estaba retirado sin motivo).
- Está retirado en el RGM y vigente en SIGE: NO se reactiva, va a la lista.
- Curso o tipo de enseñanza distinto: se actualiza al de SIGE.
- Correlativo: entero único por (colegio, año, nivel EDE); el alumno nuevo recibe el siguiente. La reasignación
  global del histórico se hace después de la carga de los 66 colegios.
- `fecha_matricula` de matrículas nuevas: la de la planilla si viene, si no la de SIGE (ingreso al curso).
  En matrículas existentes NO se cambia. `fecha_ingreso_curso` = SIGE.

## Pendiente / siguiente
- Endpoints (`/carga-sige/*`) y pantalla; permiso por correo.
- Fecha de nacimiento pendiente en la app: mostrar "Pendiente", bloquear certificados y permitir editarla.
- Nacionalidad de la planilla (gentilicio) -> `pais_origen`: requiere mapa gentilicio -> país.
- Reclasificar motivo de los 1.525 retiros 2026 históricos que quedaron `Inactiva` sin motivo.

## Decisiones etapa UI (nov 2026)
- Domicilio de planilla tal cual; estructurados solo si vacios.
- Apoderado sin RUT: rut_pasaporte = PEND-<RUT alumno>-T|S; numero no-RUN se guarda como provisorio; RUT real posterior = APODERADO_COMPLETAR.
- Pantalla /carga-sige: solo CARGA_SIGE_USUARIOS con rol SLEP; un trabajo a la vez; 15 MB/archivo; trabajos se borran a las 48 h.
- Aplicar varios colegios solo tras 3 aplicados. RBD 1520 protegido.
- Despliegue: DESPLIEGUE_CARGA_SIGE.md.
