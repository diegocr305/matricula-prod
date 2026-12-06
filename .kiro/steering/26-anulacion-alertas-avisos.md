# Anulación de matrícula, avisos internos, alerta de otro colegio, correo automático y texto legal

Estado: IMPLEMENTADO en la rama `rgm-mejoras-uatp` (FEAT-001 a FEAT-005). Las 3 migraciones nuevas **NO están aplicadas** (solo se probaron con tests; el DRY-RUN contra la BD no pudo ejecutarse en el worktree por no tener `backend/.env`). Todo vive en el schema `matriculas`.

> **Revisión jurídica: APROBADA** (dic 2026). El texto legal del aviso inicial y de `/terminos`, la firma electrónica simple y la fecha de la Ley 21.719 fueron aprobados por el área jurídica del SLEP. No afirma certificaciones: dice que el sistema «se rige por» y «se ajusta a» las normas citadas.

## 1. Avisos internos (`aviso_usuario`)
Un solo mecanismo para avisar a funcionarios dentro del sistema. Campana en el Layout (`components/CampanaAvisos.tsx`, sondeo cada 60 s). No hay ruta `/avisos`; cada aviso enlaza a `/matriculas`.
- API `/avisos`: `GET ""`, `GET /conteo`, `POST /leidos`, `POST /{id}/leido`.
- `services/aviso_service.py`: `crear_aviso(cur, id_usuario, tipo, titulo, mensaje, id_matricula, enlace)` en la misma transacción del llamador, `destinatarios_colegio`, `listar_avisos`, `contar_no_leidos`, `marcar_leido`, `marcar_todos_leidos`. Sin la tabla, el llamador debe comprobar `existe_tabla(cur, 'aviso_usuario')`.

## 2. Anulación de matrícula por error de registro
- Reglas puras en `backend/reglas_anulacion.py`: solo se anulan matrículas `Activa`, `Pendiente Firma` o `Pendiente Retiro` (los demás estados son resultados históricos: 409); motivo de 10 a 500 caracteres.
- **Quién**: Director/a (`Colegio`) en su colegio y TI (`admin_slep`) anulan. `Matriculador` y `Docente_Jefe` (dentro de su alcance por curso) **solicitan**; el Director/a aprueba o rechaza. UATP y visualizadores no. Helpers `puede_anular_matricula` y `puede_solicitar_anulacion` (espejo en `config/roles.ts`). **Admisión SLEP (`Admision_SLEP`, steering 20) también anula y resuelve solicitudes, en cualquier colegio**, con las mismas reglas; marcar alertas como gestionadas sigue siendo del Director/a de origen y TI.
- **Tablas**: `matricula_anulacion_solicitud` y columnas `matricula.anulada_por`, `anulada_en`, `motivo_anulacion`, `estado_previo_anulacion`. La función `buscar_matricula_por_rut` se reemplaza para no devolver matrículas `Anulada` (así la firma en SIMPLE no las encuentra).
- **API `/anulaciones`**: `POST /matricula/{id}` (anular), `POST /matricula/{id}/solicitar`, `GET ""` (solicitudes; 503 sin migración, el frontend lo ignora), `POST /{id}/aprobar`, `POST /{id}/rechazar`. Errores de dato: 403, 404, 409, 422; nunca 401.
- **Efectos**: no se borra nada; el estado pasa a `Anulada` y se guarda el estado previo. Los certificados de esa matrícula en `documento_verificacion` pasan a `anulado` en la misma transacción (si la tabla existe). Una matrícula anulada **libera el cupo** (steering 23). Se envían correos (plantilla `construir_correo`, sin RUN) y avisos internos.
- **El correlativo EDE no se reutiliza**: `correlativo_contador` es monótono y `siguiente_correlativo_ede` no se toca.
- **Anular no revierte** los retiros ni las promociones que esa matrícula provocó en otras filas (por ejemplo el retiro por traslado en el colegio de origen). El aviso y el modal lo dicen.
- Frontend: botones y `ModalAnularMatricula.tsx` / `ModalSolicitudesAnulacion.tsx` en `Matriculas.tsx`; badge y motivo en la grilla (`f[32..34]`) y en el historial del alumno.

## 3. Alerta de matrícula en otro establecimiento (`alerta_matricula_otro_colegio`)
- Se detecta en `crear_nueva_matricula_db`, dentro de un SAVEPOINT y después del INSERT de la matrícula nueva (`services/alerta_otro_colegio_service.registrar_alertas`). **No cambia** el comportamiento existente de cerrar el origen como `Retirado` por traslado ni agrega anulaciones automáticas.
- La alerta nace `informativa` si el sistema ya cerró el origen por traslado (el flujo actual) y `abierta` si el origen sigue vigente. El colegio de origen recibe un aviso interno y un correo (nombre del alumno, colegios y curso, sin RUN) en segundo plano.
- **API `/alertas-matricula`**: `GET /otro-colegio` y `GET /duplicados-vigentes` (pestaña `seguimiento`: TI, UATP, Visualizador_SLEP, Planificacion_SLEP; los duplicados incluyen el RUN solo para el nivel central), `GET /mias` (colegio), `POST /{id}/resolver` (Director/a del colegio de origen o TI; nota de 5 a 500 caracteres).
- Frontend: `/seguimiento-matriculas` (`SeguimientoMatriculas.tsx`) y panel `AlertasOtroColegio.tsx` en Admisión Escolar.

## 4. Correo automático al quedar Firmada
Mecanismo, variables y razones en steering 05. Resumen: barrido periódico en `main.lifespan` (la Edge Function no se toca), reclamo atómico para un solo envío, PDF con código `RGM-` y QR, apagado por defecto. Limitación: una Firmada sin correo del titular no se notifica hasta que se cargue el correo. No se notifica a matrículas Anuladas, Retiradas o Trasladadas ni con `fecha_retiro`: el barrido las marca como no notificables (`correo_estado_intentos` al tope y motivo en `correo_estado_error`, sin tocar `correo_estado_enviado_en`) y no las reintenta. Un solo worker de uvicorn. `FRONTEND_URL` de producción debe ser el dominio real.

## 5. Términos de uso y política de privacidad
Ver steering 02. `AVISO_VERSION = "2026-12-v2"`; todos los usuarios aceptan de nuevo. Página pública `/terminos` y enlace en el footer.

### Citas verificadas (no inventar otras)
Fuentes: los 5 PDF de `csv pruebas/libro-digital/referencias/` (son imágenes escaneadas: se leyeron las primeras páginas y los textos OCR de `extraido/`) y bcn.cl (XML de LeyChile).
| Norma | Dato verificado | Fuente |
|---|---|---|
| Res. Ex. N° 0030, Superintendencia de Educación | 14-ene-2021; modificada por la Res. Ex. N° 0432 de 28-sep-2023 | PDF «Circular Registros Modificada 2023» (cabecera) |
| Ord. N° 1355, Superintendencia de Educación | 05-oct-2023; materia: contenido y especificaciones de registros formales en formato digital o electrónico | PDF (imagen de la primera página) |
| Res. Ex. N° 0700, Superintendencia de Educación | **12-nov-2025** (no 2005: la primera página lo muestra y cita decretos de 2025); registros de establecimientos de educación parvularia | PDF (imagen) |
| Res. Ex. N° 917, Subsecretaría de Educación | **29-ene-2021**; modifica la Res. Ex. N° 3.335 de 2020 (Estándar de Datos para la Educación) | PDF (imagen) |
| Ley N° 21.719 | promulgada 25-nov-2024, publicada 13-dic-2024 (D.O. 44023); **vigencia 15 de octubre de 2027** según el artículo primero transitorio en bcn.cl (versión del 05-feb-2026). El plan original decía 1-dic-2026: es incorrecto | bcn.cl idNorma 1209272 |
| Ley N° 19.628 | publicada 28-ago-1999, «sobre protección de la vida privada» (la 21.719 la modifica) | bcn.cl 141599 |
| Ley N° 21.180 | Transformación Digital del Estado, publicada 11-nov-2019 | bcn.cl 1138479 |
| Ley N° 19.799 | documentos electrónicos, firma electrónica y servicios de certificación; publicada 12-abr-2002 | bcn.cl 196640 |
| Ley N° 19.880 | bases de los procedimientos administrativos; publicada 29-may-2003 | bcn.cl 210676 |
| Decreto N° 10 de 2023, SEGPRES | norma técnica de documentos y expedientes electrónicos; publicado 17-ago-2023 | bcn.cl 1195123 |
| DFL N° 2 de 2009, Mineduc | texto refundido de la Ley N° 20.370 (citada como Ley General de Educación) | bcn.cl 1014974 y cabeceras de las resoluciones |
| Ley N° 21.040 y DS N° 315 de 2010 (Mineduc) | citados en los vistos de la Res. Ex. 0030 / 0700 (no se verificó el artículo 28 N°15 mencionado en steering 07; el texto del aviso no lo cita) | PDF |
No se citan números de artículo que no se hayan verificado. La Res. Ex. 3.335 se cita solo por año (2020).

## Variables nuevas (valores solo en `backend/.env`)
`CORREO_ESTADO_AUTOMATICO` (false), `CORREO_ESTADO_BARRIDO_SEGUNDOS` (300, mínimo 60), `CORREO_ESTADO_LOTE` (20), `CORREO_INVITACION_FIRMA` (false), `SIMPLE_URL_FIRMA` (trámite 59 por defecto). Ver `backend/.env.example`.

## ORDEN DE DESPLIEGUE (migraciones ANTES del restart; NO aplicadas)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
# Cada migración: DRY-RUN primero, luego --apply. Orden:
./venv/bin/python apply_anulacion_matricula_migration.py        # y con --apply
./venv/bin/python apply_alerta_otro_colegio_migration.py        # y con --apply (requiere aviso_usuario)
./venv/bin/python apply_correo_estado_migration.py              # y con --apply (marca las Firmadas existentes como ya notificadas)
# Recién después, si se desea: CORREO_ESTADO_AUTOMATICO=true y CORREO_INVITACION_FIRMA=true en backend/.env
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Requisito previo: `apply_auditoria_registro_migration.py`. Sin las migraciones el sistema sigue funcionando (503 claro o degradación segura en cada módulo).

## Pendientes
- Aplicar las 3 migraciones y probar los flujos contra una BD con ellas.
- Rehacer la redacción de la política de privacidad cuando entren en vigencia las modificaciones de la Ley N° 21.719 (15-oct-2027 según bcn.cl) y se defina el delegado de protección de datos del SLEP.

## Relación con la lista SAE (dic 2026, steering 27)
- **Avisos internos nuevos** (`aviso_usuario`, mismo mecanismo y campana): `sae_excepcion_solicitada` (al Director/a cuando un Matriculador o Docente_Jefe solicita una excepción) y `sae_excepcion_resuelta` (al solicitante cuando se aprueba o rechaza). Sin la tabla `aviso_usuario` el aviso se omite.
- **Anulación**: una matrícula creada con excepción SAE puede anularse como cualquier otra; la excepción queda `usada` y no se reutiliza. Anular libera el cupo y no restituye la excepción.
- **Alerta de otro colegio**: es independiente. El SAE decide si se puede matricular; la alerta informa que el alumno ya tenía matrícula del año en otro colegio.
- La migración SAE (`apply_sae_admision_migration.py`) no está aplicada y se suma a las migraciones pendientes de despliegue.

## Nuevos tipos de aviso y columna `resuelto_en` (dic 2026, rama `guia-proceso-anual`)
- Tipos nuevos en `aviso_usuario`: `proceso_anual_paso_<paso>` y `proceso_anual_alerta_critica` (Director/a, mientras el proceso anual está en configuración; steering 28), `solicitud_acceso_nueva` (a UATP y TI, enlace `/usuarios?pestana=solicitudes`) y `solicitud_acceso_resuelta` (al Director/a, enlace `/solicitar-acceso`; steering 20).
- Columna nueva `aviso_usuario.resuelto_en` y índice único parcial `uq_aviso_paso_abierto` (migración `apply_aviso_resuelto_migration.py`, NO aplicada). Un aviso resuelto sale en la sección «Resueltos» de la campana y no cuenta como no leído; los avisos de otros tipos no cambian. Sin la columna, `listar_avisos` y `contar_no_leidos` funcionan como antes.
- Las dos migraciones nuevas (`apply_aviso_resuelto_migration.py` y `apply_solicitud_acceso_migration.py`) se suman a las pendientes de despliegue.
