# Autenticación — Sistema de Matrículas SLEP Valparaíso

## Modelo de autenticación
El sistema tiene DOS vías de login, ambas emiten un **JWT propio** del backend
(NO usa Supabase Auth):

1. **Login tradicional** (`POST /login`): email + password contra `matriculas.usuario`
   (password_hash bcrypt). Definido en `services/auth_service.py`.
2. **Login con Google** (`POST /login/google`): el frontend usa `@react-oauth/google`
   (Google Identity Services), obtiene un **ID token** y lo manda al backend. El backend
   lo valida con `id_token.verify_oauth2_token` usando `GOOGLE_CLIENT_ID`.

> Importante: este flujo es de verificación propia del ID token. NO usa el flujo OAuth
> server-side de Supabase (no aplica el Client Secret ni el callback `/auth/v1/callback`).

## Flujo de login Google (backend `login_google_service`)
1. Valida el ID token con Google.
2. Valida el dominio: el correo debe terminar en `@GOOGLE_HOSTED_DOMAIN` (`slepvalparaiso.cl`).
3. Busca el correo primero en `matriculas.usuario` (roles SLEP / admin / visualizadores).
   Si la fila es de rol de colegio, la **fuente de verdad** es `acceso_establecimiento`
   (`auth_service.resolver_origen_acceso`): rol, colegio y vigencia se resuelven desde ahí
   (orden `es_principal DESC, id`); si hay accesos y ninguno activo → 403 "Tu acceso fue
   desactivado"; si no hay ninguna fila de acceso se mantiene el comportamiento legado.
4. Si no está, busca en `matriculas.acceso_establecimiento` (directores/funcionarios de colegio).
   Al entrar por esta vía, hace UPSERT en `usuario` para tener `id_usuario` real
   (necesario por la FK `matricula.id_usuario_ejecutor`).
   En cada request, `security.obtener_usuario_actual` vuelve a leer la vigencia y el alcance
   por curso desde la BD (caché de 30 s), así que desactivar un acceso surte efecto sin esperar
   a que expire el JWT. Ver steering 20.
5. Emite JWT con: `sub` (email), `id_usuario`, `rol`, `id_establecimiento`.

## PIN de segundo factor: cambio y recuperación
Tras el login (Google o contraseña) el token trae `mfa=False` y la pantalla `/seguridad` pide aceptar el aviso de privacidad y crear o
ingresar el **PIN de 6 dígitos** (`services/seguridad_service.py`, bcrypt, 5 fallos = bloqueo de 15 min). Solo el token con `mfa=True`
sirve para el resto de la API. Hay tres vías para cambiarlo o recuperarlo:
- **Cambiar (lo recuerda)**: pantalla **Mi cuenta / Seguridad** (`/mi-cuenta`, grupo «Mi cuenta» del menú, visible para todos los perfiles).
  `POST /seguridad/pin/cambiar` (token completo) exige el PIN actual con el mismo conteo de intentos y bloqueo del ingreso (`_comprobar_pin`),
  el nuevo debe cumplir el formato, no ser trivial ni igual al actual. La misma pantalla enlaza a **Mi firma** (`/academico/mi-firma`) para quienes
  firman asistencia (`puedeTomarAsistencia`); «Mi firma» también está en el grupo «Libro de clases» solo para esos perfiles.
- **Recuperar (lo olvidó)**: en la pantalla del PIN, «¿Olvidó su PIN?». `POST /seguridad/pin/recuperar/solicitar` (token pre-PIN) envía un código
  al correo de la sesión; `POST /seguridad/pin/recuperar/confirmar` valida el código, fija el PIN nuevo, levanta el bloqueo y devuelve el token
  completo. Lógica y límites en `services/pin_recuperacion.py`; tabla `matriculas.usuario_pin_recuperacion`
  (`apply_pin_recuperacion_migration.py`, DRY-RUN por defecto, `--apply`; sin la tabla responde 503 nombrando el script).
- **Reinicio por TI**: `POST /seguridad/pin/reiniciar/{correo}` (solo admin_slep), sigue vigente como último recurso.

### Decisiones de la recuperación (no re-decidir)
1. **Código numérico de 6 dígitos, no enlace.** El usuario ya inició sesión y está en la pantalla del PIN; un enlace abriría otra pestaña sin esa sesión
   y es más fácil de reenviar o reutilizar. El código se escribe en la misma pantalla.
2. **Vigencia 10 minutos**, **un solo uso**, **5 intentos por código** (el quinto fallo lo invalida), **3 envíos por hora** y **60 s entre envíos**
   (constantes en `pin_recuperacion.py`). Pedir un código nuevo invalida los anteriores.
3. **Nunca se guarda el código**: solo `HMAC-SHA256(clave del servidor, correo + código)`; la fila y su trigger de auditoría ocultan valores
   (`fn_auditoria_registro(..., 'ocultar')`). Cada emisión, intento, uso e invalidación queda en la tabla y en la auditoría; el cambio de `pin_hash` queda
   auditado por el trigger de `usuario_seguridad`.
4. **Sin revelar si un correo existe**: el endpoint no recibe un correo, usa siempre el de la sesión autenticada (JWT), y el mensaje de respuesta es el mismo.
5. Si el envío falla (SMTP sin configurar) el código queda invalidado y se responde 503 sin revelar el código; el usuario pide a TI el reinicio.
6. Requiere `EMAIL_REMITENTE`, `PASSWORD_APP` y `SMTP_*` del `.env`. Orden de despliegue: `apply_pin_recuperacion_migration.py` (DRY-RUN, luego `--apply`) antes del restart.

## Roles

### Catálogo central (FUENTE ÚNICA DE VERDAD)
La definición de roles vive centralizada en **`backend/roles.py`** y su espejo
**`frontend-matriculas/src/config/roles.ts`**. Toda comparación de rol se hace
NORMALIZADA (minúsculas) para tolerar la mezcla histórica de capitalización en la
BD (`Colegio` / `COLEGIO` / `Director`). NO volver a hardcodear listas de roles
sueltas en routers/hooks; usar los helpers (`es_slep`, `puede_escribir`,
`puede_ver_pestana` / `esSlep`, `puedeEscribir`, `puedeVerPestana`).

| Rol | Alcance | Escribe | Pestañas que ve |
|---|---|---|---|
| `admin_slep` (Super Admin) | SLEP (todos) | Sí | Todas (incl. Auditoría, carga SIGE) |
| `UATP` | SLEP (todos) | No | Inicio, Admisión Escolar, Estudiantes, Panel, Asistencia, Auditoría (`UATP_VE_AUDITORIA`) y **Usuarios y perfiles** (solo accesos de colegio; no usuarios SLEP) |
| `Visualizador_SLEP` | SLEP (todos) | No | Todas, solo lectura |
| `Admision_SLEP` («Admisión SLEP») | SLEP (todos) | Sí (matricula, SAE y anula en cualquier colegio) | Las mismas que Visualizador_SLEP (sin Usuarios y perfiles). Solo lo asigna TI; no es acceso de colegio. Detalle en steering 20 |
| `Colegio` (Director/directivo) | Su establecimiento | Sí | Inicio, Matrículas, Estudiantes, Panel, Asistencia |
| `Matriculador` | Su establecimiento | Sí | Inicio, Matrículas, Estudiantes (NO Panel ni Asistencia) |
| `Visualizador_Colegio` | Su establecimiento | No | Inicio, Matrículas, Estudiantes, Panel, Asistencia (lectura) |
| `Docente_Jefe` | Solo sus cursos (obligatorio ≥1, por año) | Sí | Inicio, Matrículas, Estudiantes — alcance en tabla `acceso_curso` (steering 20) |

- Alias legacy reconocidos: `SLEP`/`admin` → admin_slep; `Director`/`establecimiento` → Colegio.
- `admin_slep` sin `id_establecimiento` (NULL) = ve todo el SLEP.
- Guard de pestaña por endpoint: `Depends(requiere_pestana(roles.TAB_*))` en `security.py`
  (aplicado hoy a dashboard y asistencia). En el frontend, `RutaPorRol` en `App.tsx`
  bloquea acceso por URL directa a pestañas no habilitadas.

## Dar acceso a nuevos usuarios
- **Director / funcionario / matriculador de un colegio**: insertar en
  `matriculas.acceso_establecimiento` (correo `@slepvalparaiso.cl`, `id_establecimiento`,
  `rol` = 'Colegio' | 'Matriculador' | 'Visualizador_Colegio'). La constraint única es
  compuesta **(correo, id_establecimiento)** (no solo correo), ojo con el ON CONFLICT.
  Los 65 directores ya se poblaron desde `slep_establecimientos.correo_director`.
- **Administrador SLEP** (ve todo): insertar en `matriculas.usuario` con `rol='admin_slep'`
  e `id_establecimiento=NULL`.
- **Script de alta en lote** (producción, idempotente): `crear_admins/crear_usuarios_lote.py`
  lee `backend/.env` (DATABASE_URL) y fija search_path a `matriculas`. OJO: los otros
  scripts de `crear_admins/` apuntan a una BD local de desarrollo, NO a producción.

## Accesos otorgados (oct 2026, correo del jefe)
Los 11 correos son del **RBD 1520** (id_establecimiento=17), en `acceso_establecimiento`.
**NADIE quedó como `admin_slep`**: el rol `Colegio` corresponde a la dirección /
directivos del establecimiento (NO se llama "Administrador"; ese término queda solo para
`admin_slep`, el nivel central SLEP).
- **Colegio** (director/a o directivo del establecimiento, ve todo lo del 1520): tamar.rubina,
  analia.torres, yasna.diaz, carolina.conchap (esta última es la Directora).
- **Matriculador** (solo Admisión Escolar + Estudiantes del 1520): araceli.contreras,
  daniela.aguilera, marta.villegas, angelica.zamora, mauricio.montero, maria.guerra,
  daniel.gajardo.
- Historial: en el primer alta se interpretaron invertidos y como SLEP; se corrigió a
  este reparto final (todos 1520, cero admin_slep) por aclaración del dueño.

## Configuración Google Cloud (GCP)
- OAuth Client ID dedicado del sistema de matrículas: "SLEP Matrículas Web Client".
  Client ID: `498300607567-edt5c28askolgncq8t2pg6o39lhnlb0f.apps.googleusercontent.com`.
  (Existe otro client aparte, "SLEP Reservas Web Client", que usa el sistema de reservas — no confundir.)
- El Client Secret NO se usa en este flujo (solo haría falta para OAuth server-side / Supabase Auth).
- **Orígenes autorizados de JavaScript** que deben estar registrados en ese OAuth client:
  - `http://localhost:5173`, `http://127.0.0.1:5173` (desarrollo)
  - `https://matricula.slepvalparaiso.gob.cl`, `https://rgm.slepvalparaiso.gob.cl` (producción)
  - Agregar `http://<IP-LAN>:5173` si se prueba auth desde la red local.
- URIs de redirección: NO se necesitan para este flujo (dejar vacías).
- Pantalla de consentimiento: recomendado tipo **Interno** (solo cuentas del Workspace `slepvalparaiso.cl`).

## Variables de entorno de auth
- Backend (`backend/.env`): `GOOGLE_CLIENT_ID`, `GOOGLE_HOSTED_DOMAIN=slepvalparaiso.cl`,
  `JWT_SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`.
- Frontend: `VITE_GOOGLE_CLIENT_ID`. En dev vive en `.env.local`; en producción en
  `.env.production` (el servidor NO tiene `.env.local`). Vite prioriza `.env.local` sobre
  `.env.production`, así que en local ese archivo gana.
- El Client ID debe ser IDÉNTICO en backend y frontend:
  `498300607567-edt5c28askolgncq8t2pg6o39lhnlb0f.apps.googleusercontent.com`.

### Client ID en el frontend (NO hardcodear placeholder)
- `src/app/main.tsx` lee el Client ID de `import.meta.env.VITE_GOOGLE_CLIENT_ID`, con
  fallback al Client ID real. Vite lo hornea en el bundle EN EL BUILD (no en runtime):
  tras cambiar el `.env` hay que re-`npm run build`.
- Antecedente: `main.tsx` tenía hardcodeado `"AQUI_IRA_TU_CLIENT_ID_DE_GOOGLE..."`, lo que
  ignoraba la variable y producía **Error 401 invalid_client** en el login de Google.
  NO reintroducir un placeholder; mantener la lectura desde `VITE_GOOGLE_CLIENT_ID`.

## Accesos otorgados (registro)
- `mauricio.casanova@slepvalparaiso.cl` → `acceso_establecimiento` id_establecimiento=17
  (Liceo Bicentenario Marítimo de Valparaíso, RBD 1520), rol `Colegio` (escritura).

## Seguridad pendiente (higiene)
- El Client Secret de GCP y la `service_role` key de Supabase se expusieron durante la
  configuración → conviene rotarlos.
- En producción definir un `JWT_SECRET_KEY` aleatorio (no el valor por defecto).

## PIN opcional en el ingreso y limitador de correos (dic 2026)
- PIN_INGRESO_OBLIGATORIO=false en backend/.env: el ingreso exige solo el aviso de proteccion de datos y entrega el token completo (POST /seguridad/continuar o la respuesta de /seguridad/aviso/aceptar). El PIN guardado se conserva; volver a true lo exige de nuevo. Decision del duenio: la identidad la acredita Google y la firma usa la OTP del Mineduc.
- Todos los correos pasan por services/correo_limitador.py: pausa aleatoria entre envios (CORREO_PAUSA_MIN_S/MAX_S, 3-8 s), tope por hora y dia (200/1500), sin reenvio del mismo asunto al mismo destinatario en 10 min. Codigo de PIN y correo de prueba son urgentes (1 s, sin dedupe).

## Gestión documental y verificador público (steering 25)
- `GET /publico/verificar` y la página `/verificar` son PÚBLICOS (sin sesión ni JWT; nunca responden 401). Limitador por IP y datos mínimos.
- Pestaña nueva `documentos` (`roles.TAB_DOCUMENTOS`): la tienen los 8 roles; el nivel central (UATP, Planificacion_SLEP, Visualizador_SLEP, admin_slep) solo ve lo que el colegio le comparte. Un código OTP incorrecto al firmar un documento responde 422.
## Aviso inicial: términos de uso y política de privacidad (dic 2026, steering 26)
- `config/avisoPrivacidad.ts` pasó de párrafos a secciones plegables (`AVISO_SECCIONES`): 1 Responsabilidad y condiciones de uso, 2 Política de privacidad, 3 Marco normativo, 4 Firma electrónica y documentos, 5 Compromisos. Se muestra con `features/legal/SeccionesAviso.tsx` (`<details>`, primera sección abierta) en la pantalla `/seguridad` y en la página pública **`/terminos`** (`TerminosPrivacidad.tsx`, sin sesión y fuera del Layout, como `/verificar`; botones «Expandir todo» y «Contraer todo»). El footer (Login y Layout) tiene un enlace permanente «Términos y privacidad».
- **`AVISO_VERSION = "2026-12-v2"`** en `backend/services/seguridad_service.py` y en el `.ts` (los iguala `backend/tests/test_aviso_version.py`). Al cambiar la versión todos los usuarios deben aceptar de nuevo en su próximo ingreso; el registro `aviso_aceptacion` se usa sin cambios. Si se vuelve a cambiar el texto, subir la versión en ambos archivos.
- Citas verificadas (ver steering 26): Ley 19.628; Ley 21.719 (publicada 13-dic-2024, D.O. 44023; BCN indica en su artículo primero transitorio vigencia el **15 de octubre de 2027**, por eso el texto dice «en los plazos que ella misma establece» y no fija fecha); Ley 21.180; Ley 19.799; Ley 19.880; Decreto 10/2023 SEGPRES; Ley 21.040; Ley 20.370 (DFL 2 de 2009); DS 315/2010; Res. Ex. 0030/2021 (modificada por la 0432 de 28-sep-2023); Ord. 1355 de 05-oct-2023; Res. Ex. 0700 de 12-nov-2025; Res. Ex. 3.335/2020 modificada por la 917 de 29-ene-2021.
- Revisión jurídica: el texto legal (aviso, términos y política de privacidad), la validez de la firma electrónica simple y la fecha de vigencia de la Ley 21.719 fueron APROBADOS por el área jurídica del SLEP (dic 2026).
