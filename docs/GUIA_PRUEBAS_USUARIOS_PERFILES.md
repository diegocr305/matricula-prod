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

## 3. Casos negativos transversales

| Caso | Pasos | Esperado |
|---|---|---|
| Acceso desactivado | Desactivar un acceso y volver a entrar con ese correo | 403 "Tu acceso fue desactivado"; si ya tenía sesión, el siguiente request da 403 |
| Autodesactivación | Un gestor intenta desactivarse | 409 |
| Último admin | TI intenta desactivar o degradar al último `admin_slep` | 409 |
| Correo SLEP como acceso de colegio | Crear acceso de colegio con un correo con perfil SLEP | 409 |
| Curso inexistente | Conceder un curso que no existe en ese colegio/año | 422 |
| Migración sin aplicar | Asignar cursos sin la tabla `acceso_curso` | 503 con mensaje claro; el resto del sistema sigue funcionando |
| Correo | Matricular con apoderado titular con correo | Llega confirmación (sin RUN ni datos de salud); un fallo SMTP no impide matricular |
