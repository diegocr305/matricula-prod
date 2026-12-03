# Guía de pruebas: usuarios, perfiles y alcance por curso

Para validar en un ambiente local o de pruebas, nunca con datos reales de producción.
Diseño en `.kiro/steering/20-usuarios-y-alcance.md`.

## 1. Preparación

1. Backend y frontend locales (`uvicorn main:app --reload --port 8000`, `npm run dev`).
2. Una base de pruebas (no la de producción) con la migración aplicada.
3. Un colegio de prueba con matrículas del año en al menos 3 cursos (ej. `1° Medio A`, `1° Medio B`, `2° Medio A`).
4. Cuentas `@slepvalparaiso.cl` de prueba, una por perfil. Los accesos de colegio se crean desde **Usuarios y perfiles**, no por SQL.

### Orden de despliegue (la migración va ANTES del reinicio)

```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/python apply_acceso_curso_migration.py            # DRY-RUN: revisar el CHECK de rol informado
./venv/bin/python apply_acceso_curso_migration.py --apply
./venv/bin/python produccion/cambiar_usuarios_uatp.py        # DRY-RUN
./venv/bin/python produccion/cambiar_usuarios_uatp.py --apply
./venv/bin/python apply_rol_planificacion_migration.py       # DRY-RUN, luego --apply (perfil Planificacion_SLEP)
./venv/bin/python apply_suspension_clases_migration.py       # DRY-RUN, luego --apply (suspension en tramite)
./venv/bin/python apply_oferta_educativa_migration.py        # DRY-RUN, luego --apply (oferta educativa)
# definir FRONTEND_URL=https://matricula.slepvalparaiso.gob.cl en backend/.env
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30          # sin advertencias [CORREO] de FRONTEND_URL
cd ../frontend-matriculas && npm ci && npm run build
```

### SQL equivalente del cambio a UATP

El script `produccion/cambiar_usuarios_uatp.py` hace esto (solo a quien hoy es `Visualizador_SLEP`):

```sql
UPDATE matriculas.usuario
   SET rol = 'UATP'
 WHERE lower(email_institucional) IN (
   'ignacio.melo@slepvalparaiso.cl', 'anibal.galdames@slepvalparaiso.cl',
   'karina.ponce.ramirez@slepvalparaiso.cl', 'marinella.bonazzi@slepvalparaiso.cl',
   'carlos.torres@slepvalparaiso.cl', 'daphne.cabezas@slepvalparaiso.cl',
   'maria.ibacetaq@slepvalparaiso.cl')
   AND rol ILIKE 'visualizador_slep';
```

Debe ejecutarse después de la migración (el CHECK de `rol` tiene que admitir `UATP`).

## 2. Pruebas por perfil

### A. TI (`admin_slep`)
1. Entrar con Google. Ver todas las pestañas, incluida **Usuarios y perfiles**.
2. En **Usuarios y perfiles** ver las pestañas Accesos de colegio, Usuarios SLEP, Perfiles y Estado del correo.
   Esperado: las cuatro visibles.
3. Crear un acceso (`Nuevo acceso`) rol Matriculador en el colegio de prueba. Esperado: aparece en la lista y en **Historial**.
4. En **Usuarios SLEP** crear un usuario `UATP` y desactivarlo. Esperado: se guarda; no se deja desactivar a sí mismo ni al último `admin_slep` (409).
5. **Estado del correo**: revisar `FRONTEND_URL` (sin advertencia de localhost) y enviar correo de prueba a su propio correo. Esperado: llega.
6. Matricular un alumno. Esperado: permitido.

### B. UATP
1. Entrar con un correo UATP. Esperado: ve Inicio, Admisión Escolar, Estudiantes, Panel, Asistencia, Auditoría y Usuarios y perfiles.
2. Abrir un alumno y una matrícula. Esperado: **sin botón** de matricular ni de editar; no se puede crear ni editar (POST/PUT devuelven 403).
3. En **Usuarios y perfiles**: pestañas Accesos de colegio y Perfiles. Esperado: **no** aparece Usuarios SLEP ni Estado del correo; por URL directa `/admin/usuarios-slep` responde 403.
4. Crear un acceso de colegio con rol Docente_Jefe y cursos. Esperado: permitido.
5. Intentar asignar `admin_slep` o `UATP` como rol. Esperado: no está en la lista; por API 403.
6. Probar un correo fuera de `@slepvalparaiso.cl`. Esperado: 422.

### C. Director (`Colegio`)
1. Entrar con un correo de acceso `Colegio`. Esperado: ve Inicio, Admisión Escolar, Estudiantes, Panel y Asistencia de su colegio; no ve otros colegios ni Usuarios y perfiles.
2. Matricular y editar una ficha. Esperado: permitido.
3. Abrir una ficha o matrícula de otro colegio por URL directa. Esperado: 403.
4. Exportar Libro de Matrícula. Esperado: permitido.

### D. Matriculador
1. Acceso sin cursos: ve todo el colegio en Admisión Escolar y Estudiantes; no ve Panel ni Asistencia (por URL directa, redirige o 403).
2. Acceso con cursos (`1° Medio A`): ve solo ese curso. Esperado: libro, Excel y carga masiva responden 403.
3. En el wizard de nueva matrícula, el selector de curso muestra solo los cursos permitidos.

### E. Profesor jefe con 1 curso
1. UATP o TI crea un acceso `Docente_Jefe` con `1° Medio A` del año en curso. Sin cursos, la creación falla (422).
2. Entrar con esa cuenta. Esperado: en Admisión Escolar y Estudiantes solo alumnos de `1° Medio A`; no ve Panel ni Asistencia.
3. Abrir por URL directa una matrícula o ficha de `1° Medio B`. Esperado: **403**.
4. Matricular un alumno en `1° Medio B`. Esperado: 403. En `1° Medio A`: permitido.
5. Cambiar de curso a un alumno hacia `1° Medio B`. Esperado: 403 (también el destino cuenta).

### F. Profesor jefe con 2 cursos
1. Conceder `1° Medio A` y `1° Medio B`. Esperado: ve ambos cursos y ninguno más.
2. Quitar `1° Medio B` desde la edición del acceso. Esperado: en la siguiente petición (máx. 30 s de caché) ya no lo ve.
3. Quitar ambos cursos. Esperado: el acceso queda sin cursos vigentes y **no ve nada** (nunca "todo"); la UI avisa "Sin cursos vigentes".
4. Año siguiente: concederle `1° Medio A` de 2027 solo cuando existan esos cursos (`/admin/cursos?anio=2027`). Un curso 2027 sin concesión no es visible aunque tenga el 2026.

### G. Visualizador (`Visualizador_Colegio` y `Visualizador_SLEP`)
1. `Visualizador_Colegio`: ve Inicio, Admisión Escolar, Estudiantes, Panel y Asistencia de su colegio, sin botones de escritura; POST/PUT dan 403. Asignarle cursos da 422.
2. `Visualizador_SLEP`: ve todo el SLEP en solo lectura; no ve Usuarios y perfiles (por URL directa, redirige) y `/admin/accesos` da 403.

### H. Planificación SLEP (`Planificacion_SLEP`)
1. TI crea un usuario en **Usuarios SLEP** con perfil Planificación SLEP. Esperado: aparece en la lista con su etiqueta. UATP no tiene esa opción en la lista (por API da 403).
2. Intentar crear un acceso de colegio (Nuevo acceso o carga masiva) con perfil Planificacion_SLEP. Esperado: no aparece en el selector; por API o planilla se rechaza (422).
3. Entrar con esa cuenta. Esperado: ve Inicio, Admisión Escolar, Estudiantes, Panel, Asistencia, Auditoría, **Monitoreo de oferta educativa** y **Seguimiento de suspensiones**, todo en solo lectura. No ve **Usuarios y perfiles** (por URL directa redirige; `/admin/accesos` da 403).
4. En Monitoreo de oferta: filtrar por colegio y semáforo y presionar Exportar Excel. Esperado: descarga sin datos personales.
5. Intentar guardar oferta (`PUT /oferta`), registrar o rechazar una suspensión (`POST /suspensiones`) o matricular. Esperado: 403 en todos.
6. Desactivar el último acceso de colegio de otra persona. Esperado: el usuario Planificacion_SLEP sigue activo.

### I. Director/a: oferta educativa y suspensión en trámite
Con un colegio de prueba y las tres migraciones nuevas aplicadas en la base de pruebas.
1. **Oferta**: entrar a **Oferta educativa**, marcar reconocimiento oficial "Sí" sin número de resolución. Esperado: no deja guardar. Con número, capacidad y cupos: guarda y muestra matriculados, en proceso y vacantes.
2. Registrar capacidad menor a los matriculados del curso. Esperado: semáforo rojo "sobre capacidad". Capacidad igual: amarillo. Reconocimiento "No": rojo.
3. **Copiar del año anterior**: solo agrega filas que faltan y no pisa las existentes.
4. **Aviso en el wizard**: en Nueva matrícula, elegir un curso en capacidad o sin reconocimiento. Esperado: aviso amarillo o rojo y el botón sigue habilitado.
5. Intentar guardar la oferta de otro colegio. Esperado: 403.
6. **Suspensión**: en Calendario y cursos, sección Suspensión de clases en trámite, registrar fecha, motivo, N° y fecha de oficio. Esperado: queda "En trámite" y ese día pasa a no lectivo (la asistencia del día lo bloquea y la grilla lo muestra NL con la etiqueta de la suspensión).
7. Registrar otra suspensión en la misma fecha y alcance. Esperado: 409.
8. **Completar con REX**: ingresar N° y fecha de REX. Esperado: estado "Autorizada", el día sigue no lectivo. Intentar completarla de nuevo: 409.
9. **Rechazo**: en otra suspensión en trámite, registrar rechazo con motivo. Esperado: "Rechazada" y el día vuelve a ser lectivo. Sin motivo: 422.
10. Agregar un día de recuperación y marcarlo realizado. Esperado: solo informativo; el día de recuperación no cambia a lectivo.
11. Registrar una suspensión en un día que ya tiene asistencia guardada. Esperado: se permite y la asistencia previa queda como estaba.
12. Una suspensión en trámite con más de 15 días desde el oficio muestra aviso de atrasada.

### J. UATP: lectura de oferta y seguimiento
1. Entrar con UATP. Esperado: ve **Monitoreo de oferta educativa** y **Seguimiento de suspensiones**.
2. En Seguimiento, revisar las listas Sin REX (con días transcurridos), Rechazadas y Recuperaciones pendientes, y exportar a Excel.
3. Intentar escribir oferta o suspensiones. Esperado: 403. Un Director/a (rol Colegio) que abre el monitoreo o el seguimiento por URL: 403.
4. Matriculador y Profesor jefe no ven Oferta educativa ni Seguimiento en el menú.

## 3. Casos negativos transversales

| Caso | Pasos | Esperado |
|---|---|---|
| Acceso desactivado | Desactivar un acceso y volver a entrar con ese correo | 403 "Tu acceso fue desactivado"; si ya tenía sesión, el siguiente request da 403 |
| Autodesactivación | Un gestor intenta desactivarse | 409 |
| Último admin | TI intenta desactivar o degradar al último `admin_slep` | 409 |
| Correo SLEP como acceso de colegio | Crear acceso de colegio con un correo con perfil SLEP | 409 |
| Curso inexistente | Conceder un curso que no existe en ese colegio/año | 422 |
| Migración sin aplicar | Asignar cursos sin la tabla `acceso_curso` | 503 con mensaje claro; el resto del sistema sigue funcionando |
| Suspensión u oferta sin migración | Escribir suspensión u oferta sin aplicar su migración | 503 que nombra el script `apply_*_migration.py`; la asistencia diaria y el wizard de matrícula siguen funcionando (el aviso de oferta no aparece) |
| Correo | Matricular con apoderado titular con correo | Llega confirmación (sin RUN ni datos de salud); un fallo SMTP no impide matricular |
