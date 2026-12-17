# Activación del proceso anual de matrícula (pre-matrícula generalizada, proyección y alertas)

Estado: IMPLEMENTADO en la rama `proceso-anual-2027` (FEAT-001 a FEAT-003). La migración `apply_proceso_anual_migration.py` y los scripts de carga **NO están aplicados** (el worktree no tiene `backend/.env`; ningún DRY-RUN contra la BD se ejecutó). Todo vive en el schema `matriculas`. Con la bandera `PROCESO_ANUAL_EXIGE_ACTIVACION=false` (defecto) el comportamiento de matrícula no cambia.

## Origen del pedido
El dueño pidió ser más rígido: el sistema debe pedir al Director/a la confirmación de los cursos y cupos del año siguiente antes de matricular. La estructura es volátil (por ejemplo el RBD 1520 informó 7° A; 8° A y B; 1° y 2° medio A-E; 3° y 4° medio A-D). La estructura se precarga desde el año anterior, el Director/a confirma, agrega o quita, y el sistema alerta si agregó de más o de menos calculando continuidad + nuevos del SAE. Además: alertas si falta la lista SAE, y una proyección para el Director/a con vista SLEP para monitorear.

## Qué incluye
1. **Pre-matrícula generalizada** (`reglas_promocion.py`, `produccion/21_prematricula_anual.py`; `apply_prematricula_2027.py` queda como envoltorio con `--rbd 1520`).
2. **Activación por colegio** (`proceso_anual`, `proceso_anual_evento`; servicio `proceso_anual_service.py`; router `/proceso-anual`).
3. **Proyección demanda contra cupos y alertas** (`reglas_proyeccion.py`, `proyeccion_service.py`).
4. **Gate de matrícula** con bandera (409 que lista lo que falta).
5. **Avisos internos** (Director/a y UATP) y barrido manual `produccion/23_avisos_proceso_anual.py`.
6. **Siembra del borrador del 1520** `produccion/22_sembrar_estructura_1520.py`.
7. **Frontend** `features/proceso-anual/`: `ChecklistProceso` (banner al inicio de Admisión Escolar), `EstructuraAnual` (editor precargado con avisos en vivo y confirmación explícita), `ProyeccionDirector` (proyectado contra real por grado y curso, alertas críticas primero, reasignación masiva por letra), `MonitoreoProcesoAnual` (vista SLEP con Excel), `TarjetaProyeccion` (Inicio del Director/a y TI). Rutas `/proceso-anual` y `/proceso-anual/monitoreo`.

## Modelo de datos (migración `apply_proceso_anual_migration.py`, DRY-RUN por defecto, `--apply`; aborta sin `fn_auditoria_registro`)
- `proceso_anual (id_establecimiento, anio)` PK: `estado` (`no_iniciado|en_configuracion|activo|cerrado`), `estructura_confirmada_en/por`, `sae_estado` (`pendiente|cargada|no_aplica`), `sae_motivo_no_aplica`, `activado_en/por`, `cerrado_en/por`, `actualizado_en`. Sin fila = `no_iniciado`.
- `proceso_anual_evento`: bitácora append-only (tipo, usuario, detalle JSONB). Ambas con RLS y trigger `fn_auditoria_registro`.
- La estructura confirmada son las filas de `oferta_educativa` del año (steering 23) más las filas `curso` con `curso_textos` canónico. No hay ALTER de tablas existentes. El borrador también vive en `oferta_educativa`; «confirmado» = `estructura_confirmada_en` no nulo.
- Checklist calculado, no guardado: (i) estructura confirmada, (ii) SAE cargada o `no_aplica` con motivo, (iii) régimen del calendario registrado, (iv) reconocimiento oficial (opcional). Activar exige i a iii. Desde dic 2026 solo se pide la capacidad autorizada (los cupos se escriben iguales a la capacidad, steering 23), así que ya no existe «cupos sobre la capacidad».
- Transiciones: `no_iniciado` a `en_configuracion` (primer guardado o `POST /iniciar`), a `activo` (`POST /activar`, solo Director/a del colegio o TI; 409 con la lista de faltantes), a `cerrado` (solo TI). Un cerrado no se reabre desde la API.

## Decisiones (no re-decidir)
1. **Confirmación del Director/a: acto explícito auditado, sin OTP.** `firma_service.verificar_firma` exige RUN registrado y el Mineduc aún no confirma el valor de `OTPVERIFY` (steering 24); exigirlo bloquearía la marcha blanca. Se guarda quién y cuándo y cada evento queda en `proceso_anual_evento` y en la auditoría. Punto de extensión único: `proceso_anual_service._verificar_acto_confirmacion` (hoy no-op) para sumar OTP después. En pantalla, la confirmación pide marcar una declaración y confirmar en un modal.
2. **Cursos no confirmados: se ocultan en el selector y el servidor responde 409**, solo con la bandera activa y el proceso activo. Con la bandera apagada solo se advierte («curso no está en la estructura confirmada») y no se bloquea. Sin proceso activo el selector no filtra: el 409 del servidor se muestra tal cual.
3. **Cambio de estructura tras activar: no se re-confirma, queda registrado.** Agregar curso o subir cupos rige de inmediato con evento `estructura_modificada`, motivo obligatorio (10 a 500 caracteres) y aviso a UATP. Quitar un curso con matrículas o pre-matrículas vigentes, o bajar cupos bajo los matriculados, es 409 (primero reasignar).
4. **Holgura excesiva** (`reglas_proyeccion.py`): `HOLGURA_PCT=0.25` y `HOLGURA_MIN_CUPOS=10`; oferta menos demanda mayor o igual que el máximo entre 10 y el 25% de la oferta. «Curso de más»: quitar el curso con menos cupos del grado deja la oferta mayor o igual que la demanda. Déficit: demanda mayor que oferta. Un grado con demanda 0 y oferta mayor que 0 es `curso_sin_demanda`. Los avisos en vivo de `EstructuraAnual.tsx` repiten estas constantes solo para el aviso; el servidor es la autoridad.
5. **Colegios sin SAE** (VTF/parvularia, adultos, especial): el paso SAE admite `no_aplica` con motivo (10 caracteres o más). Si el colegio solo imparte tipos fuera de {110, 310, 410, 510, 610, 810} el paso se propone `no_aplica`, y el Director/a igual lo confirma. Adultos y especial se excluyen de la pre-matrícula y de la proyección y se informan.
6. **«Se va» (SAE) en la pre-matrícula generalizada: no se crea la fila** (se informa en el resumen). Sin lista SAE vigente se crea todo y el resumen avisa «sin lista SAE».
7. **Egreso**: 4° medio (310/410) pasa a `Egresado`. Si el colegio no imparte el tipo o grado siguiente (por ejemplo 8° básico sin media) queda `Egresado` con la observación `[Egresa del establecimiento]`. «Imparte» = el colegio tiene matrícula del tipo destino en el año origen o fila de `oferta_educativa` del año destino.
8. **Repitencia**: la pre-matrícula supone promoción. `POST /proceso-anual/matricula/{id}/repitente` (Director/a o TI) mueve la pre-matrícula `Por renovar` al mismo grado de origen; si el alumno estaba `Egresado` (4° medio) recrea la pre-matrícula. Solo estados no avanzados.
9. **Estados avanzados intocables**: nunca se crea ni modifica una fila con `estado_renovacion` en `Pendiente firma`, `Firmada` o `No renueva`, ni un estudiante con matrícula del año destino en el colegio (idempotente por estudiante). La reasignación masiva solo mueve `Por renovar`.
10. **Bandera** `PROCESO_ANUAL_EXIGE_ACTIVACION` (defecto `false`) y `PROCESO_ANUAL_ANIO_DESDE` (defecto 2027): el gate aplica solo a `anio_escolar` mayor o igual que ese año. TI exento. Adultos y especial exentos. Tabla ausente con bandera activa = permite y deja `logger.warning` (nunca bloquea por falta de migración).
11. **Códigos** (`catalogo_ensenanza.TIPOS_ENSENANZA`): parvularia 10, básica 110, media HC 310, TP 410/510/610/810, adultos 165/167/363/463/563/663, especial 212 a 218. Mapa por defecto de parvularia: (10,4) a (10,5) y (10,5) a (110,1); (10, 1..3) sin regla. **Los códigos reales de parvularia NO están confirmados:** el script imprime siempre un diagnóstico de pares (tipo, grado) del año origen y los pares sin regla; confirmarlos con el DRY-RUN antes de `--apply`. Un par sin regla no se crea y se informa.

## Alertas (código, nivel; sin RUN ni nombres)
`sin_lista_sae` (crítica con SAE aplicable), `estructura_no_confirmada`, `grado_con_demanda_sin_cursos` (crítica), `curso_sin_demanda`, `cupos_sobre_capacidad` (crítica), `deficit_cupos` (crítica), `holgura_excesiva`, `prematricula_fuera_de_lista_sae`, `continua_sin_prematricula`, `prematricula_en_curso_no_confirmado` (crítica), `paso_activacion_pendiente`, `estructura_modificada_despues_de_activar`. Proyección: `demanda = continuidad + nuevos SAE sin matrícula del año` (sin doble conteo); avance por grado = matriculados, pendientes de firma y firmados sobre lo proyectado.

## Permisos (helpers en `backend/roles.py` y espejo en `config/roles.ts`)
| Capacidad | Roles |
|---|---|
| Ver estado y checklist del colegio | Cualquier rol con la pestaña `matriculas` (incluye perfiles acotados por curso, solo el estado) |
| Ver proyección, alertas y propuesta | Los mismos, salvo perfiles acotados por curso (403) |
| Editar estructura, SAE no aplica, iniciar, activar, reasignar, repitente (`puede_confirmar_proceso_anual` / `puedeConfirmarProcesoAnual`) | Colegio (su colegio) y admin_slep |
| Cerrar el proceso | Solo admin_slep |
| Monitoreo y exportación (`puede_ver_oferta_global`) | UATP, Planificacion_SLEP, Visualizador_SLEP y admin_slep (pestaña `oferta`) |
Navegación: el campo `vistaProceso` de `config/navegacion.ts` muestra «Proceso de matrícula 2027» a Colegio, Visualizador_Colegio y TI, y «Monitoreo del proceso de matrícula» al nivel central. No hay pestaña nueva.

## API (`/proceso-anual`, `id_usuario` siempre del JWT, errores 403/404/409/422/503, nunca 401)
`GET /estado`, `GET /propuesta`, `PUT /estructura`, `POST /sae-no-aplica`, `POST /iniciar`, `POST /activar`, `POST /cerrar`, `GET /proyeccion`, `GET /alertas`, `POST /reasignar` (sin `confirmar` es vista previa), `POST /matricula/{id}/repitente`, `GET /monitoreo` y `GET /monitoreo/exportar` (Excel sin datos personales, auditado como `monitoreo_proceso_anual`). `GET /estado` incluye `exige_activacion`, `anio_desde` y `estructura_cursos` (tipo, grado, letra y etiqueta de los cursos de la estructura) para que el selector del wizard filtre sin pedir permisos de la propuesta.

## Orden de despliegue (migración ANTES del restart; NO aplicada)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/python apply_proceso_anual_migration.py                  # DRY-RUN, revisar
./venv/bin/python apply_proceso_anual_migration.py --apply
./venv/bin/python produccion/21_prematricula_anual.py --rbd 1520    # DRY-RUN: revisar el diagnostico de pares tipo/grado
./venv/bin/python produccion/21_prematricula_anual.py --rbd 1520 --apply
./venv/bin/python produccion/22_sembrar_estructura_1520.py          # DRY-RUN, luego --apply (borrador sin cupos)
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
# Solo despues de que el Director/a del 1520 complete cupos y active el proceso:
# PROCESO_ANUAL_EXIGE_ACTIVACION=true en backend/.env y reiniciar el backend
```
Requisitos previos: `apply_auditoria_registro_migration.py`, las migraciones de oferta educativa y estructura académica (steering 21 y 23) y, para los avisos, `aviso_usuario` (steering 26). Sin la migración, las lecturas responden `no_disponible=true` y las escrituras 503 nombrando el script.

## DRY-RUN pendientes del dueño (el worktree no tiene `backend/.env`)
1. `apply_proceso_anual_migration.py` (DRY-RUN y luego `--apply`).
2. `produccion/21_prematricula_anual.py --rbd 1520` y con otros dos colegios: revisar el diagnóstico de pares, sobre todo parvularia y pares sin regla.
3. `produccion/22_sembrar_estructura_1520.py` y `produccion/23_avisos_proceso_anual.py --anio 2027`.
4. Validar con la BD real las consultas SQL de `proyeccion_service` (continuidad, nuevos SAE, conteos por curso), por ejemplo `GET /proceso-anual/proyeccion?anio=2027&establecimiento_id=17`.
No encender `PROCESO_ANUAL_EXIGE_ACTIVACION` hasta tener estos pasos y la activación del 1520.

## Pendientes
- OTP en la confirmación (punto de extensión `_verificar_acto_confirmacion`), cuando el Mineduc confirme `OTPVERIFY`.
- Selector de colegio por nombre en el monitoreo (hoy ID numérico, como en Oferta educativa).
- Barrido periódico de avisos (hoy manual para no duplicar envíos).
- Los otros colegios: cargar su lista SAE y sembrar su estructura.

## Asistente guiado y avisos por paso (dic 2026, rama `guia-proceso-anual`)
Estado: IMPLEMENTADO en la rama `guia-proceso-anual`. Las migraciones `apply_aviso_resuelto_migration.py` y `apply_solicitud_acceso_migration.py` **NO están aplicadas** (el worktree no tiene `backend/.env`; sus DRY-RUN contra la BD quedan para el orquestador). Pedido del dueño: el Director/a no entendía qué confirmar ni dónde seguir; quiere pasos guiados de pantalla en pantalla, lo pendiente destacado, que cada pendiente lleve a la pantalla que lo completa y alertas en la campana.

### Asistente de 5 pasos (`/proceso-anual`)
`features/proceso-anual/AsistenteProceso.tsx` con el `Stepper` (props nuevas `onPasoClick`, `completados`, `pendientes`) y un componente por paso en `pasos/`:
| Paso | `?paso=` | Qué hace |
|---|---|---|
| 1 Cursos y cupos | `cursos` | Reutiliza `EstructuraAnual` (props `resaltar` y `alGuardar`). |
| 2 Lista SAE | `sae` | Reutiliza `ModalCargaSae` («Subir lista SAE»), declarar «no aplica» con motivo y enlace «Solicitar acceso del Encargado/a SAE» a `/solicitar-acceso?funcion=sae`. |
| 3 Régimen del calendario | `regimen` | Enlace a `/academico/calendario?volver=/proceso-anual?paso=regimen` (codificado); tras guardar muestra «Volver al asistente» y vuelve solo a los 1,2 s. `volver` solo acepta rutas que empiezan con `/proceso-anual`. |
| 4 Reconocimiento oficial | `reconocimiento` | Opcional; enlaza a `/oferta`. |
| 5 Revisión y activación | `revision` | Resumen, alertas críticas («Ir al paso») y «Activar proceso 2027» con motivo visible de por qué está deshabilitado. |
El orden es libre (clic en el Stepper, «Volver», «Guardar y continuar»). Solo el paso 5 se deshabilita mientras haya pendientes obligatorios. El paso actual se recuerda en `localStorage` (`rgm.proceso.paso.<id_establecimiento>.<anio>`); `?paso=` manda sobre lo recordado. Lo ven y operan Director/a (`Colegio`) y TI (`puedeConfirmarProcesoAnual`); Matriculador y Visualizador_Colegio ven el estado en solo lectura con «Pida a su Director/a ...». Con el proceso `activo` el asistente queda como vista previa.

### Checklist enriquecido y enlaces profundos
- `reglas_proceso_anual.calcular_checklist` agrega por ítem `paso` (`cursos|sae|regimen|reconocimiento`), `pendientes` (etiquetas de curso) y `cantidad` (pendientes, o 1 si falta y no se lista por curso, 0 si completo). Nuevas `paso_siguiente` y `motivos_no_activar`. `GET /proceso-anual/estado` devuelve además `motivos_no_activar` y `paso_siguiente` (`cursos|sae|regimen|reconocimiento|revision|null`).
- `ChecklistProceso.tsx` (banner de Admisión Escolar): cada ítem enlaza a `/proceso-anual?paso=<paso>`, muestra conteos y el pendiente en color, botón «Continuar configuración» (lleva a `paso_siguiente`) y el motivo visible de «Activar».
- Enlaces de avisos: `/proceso-anual?paso=<cursos|sae|regimen|revision>[&alerta=<codigo>]&anio=<a>&establecimiento_id=<id>`. Los avisos de evento (activado, déficit, estructura_modificada) enlazan a `paso=revision`.

### Avisos de campana por paso y por alerta crítica
`proceso_anual_service.sincronizar_avisos(cur, id_est, anio)`: solo con el proceso `en_configuracion`; tipos `proceso_anual_paso_<paso>` y `proceso_anual_alerta_critica` (un aviso por código de alerta; `sin_lista_sae` se excluye porque ya tiene su paso). Destinatario: Director/a del colegio.
Decisiones (no re-decidir):
1. **Por generación al consultar, no por barrido.** Se llama al final de `iniciar`, `guardar_estructura`, `declarar_sae_no_aplica` y `activar`, y en `GET /proceso-anual/estado` cuando el actor es Director/a o TI (cubre el régimen guardado en Calendario y la lista SAE cargada desde su pantalla). Va envuelta en `_sincronizar_seguro` (SAVEPOINT, nunca lanza) y con commit propio: leer el estado nunca falla por los avisos. Costo aceptado: ese GET calcula la proyección para Director/a y TI en configuración.
2. **No se duplican.** El índice único parcial `uq_aviso_paso_abierto (id_usuario, tipo, enlace) WHERE resuelto_en IS NULL AND tipo LIKE 'proceso_anual_paso%' OR 'proceso_anual_alerta%'` y `aviso_service.abrir_aviso_unico` lo impiden. El dedupe de 24 h se mantiene solo para los avisos de evento.
3. **Se resuelven solos.** Al completarse el paso `aviso_service.resolver_avisos` marca `resuelto_en = now()` (y `leido_en`); en la campana sale en la sección «Resueltos» y no cuenta como no leído (`listar_avisos` ordena los resueltos al final; `contar_no_leidos` los excluye). Marcarlo leído a mano no lo resuelve ni lo recrea. Un paso que se reabre genera un aviso nuevo. `resolver_avisos_colegio` corre al activar y al cerrar.
4. **Campana** (`CampanaAvisos.tsx`, `useAvisos.ts`): navega al enlace profundo de cada aviso, muestra los resueltos aparte y refresca al abrir y en `visibilitychange`.
5. **`produccion/23_avisos_proceso_anual.py`** pasa a ser un envoltorio de `proyeccion_service.barrer_avisos` (misma función; siembra inicial, DRY-RUN por defecto) e imprime un aviso si falta la migración.
6. **Sin la columna `resuelto_en`** (`aviso_service.tiene_columna_resuelto`): el estado se lee igual y no se crean avisos de paso ni de alerta.

### Migración `apply_aviso_resuelto_migration.py` (NO aplicada)
Aditiva e idempotente, DRY-RUN por defecto, `--apply`: `ALTER TABLE matriculas.aviso_usuario ADD COLUMN IF NOT EXISTS resuelto_en timestamptz` y el índice único parcial `uq_aviso_paso_abierto`. Requiere `aviso_usuario` (steering 26); si falta, no hace nada y lo informa.

### Solicitud de acceso desde el paso SAE
El paso 2 enlaza a la solicitud de acceso del equipo del Director/a (Encargado/a SAE). Detalle, mapeo función a perfil y bandeja en steering 20.

## ORDEN DE DESPLIEGUE adicional (migraciones ANTES del restart; NO aplicadas)
Se suma al orden de arriba, después de `apply_proceso_anual_migration.py`:
```
cd backend
./venv/bin/python apply_aviso_resuelto_migration.py                 # DRY-RUN, luego --apply
./venv/bin/python apply_solicitud_acceso_migration.py               # DRY-RUN, luego --apply (steering 20)
./venv/bin/python produccion/23_avisos_proceso_anual.py --anio 2027 # DRY-RUN: siembra inicial de avisos; luego --apply
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Sin `apply_aviso_resuelto_migration.py` el asistente funciona pero la campana no recibe avisos de pasos. Requisito previo: `apply_auditoria_registro_migration.py` y `aviso_usuario`.

## DRY-RUN pendientes del orquestador (guia-proceso-anual)
`apply_aviso_resuelto_migration.py` y `apply_solicitud_acceso_migration.py` (DRY-RUN y luego `--apply`) más `produccion/23_avisos_proceso_anual.py --anio 2027`: no se pudieron ejecutar porque el worktree no tiene `backend/.env`. Los tests usan cursores simulados.

## Manuales
Manual de directores secciones 17 («Asistente del proceso de matrícula 2027») y 18 («Solicitar acceso para mi equipo»), guía de marcha blanca (secciones 11 y 12), manual UATP (sección 3, bandeja de solicitudes) y `docs/MARCHA_BLANCA_1520.md`. Los PDF se regeneran con los `generar_*.py` de `docs/` (el `prebuild` los copia a `public/manuales`, que no se versiona).

## SAE «no aplica» automático para colegios sin lista (dic 2026, rama `sae-todos`)
Estado: IMPLEMENTADO; el script **NO está ejecutado** contra la BD (DRY-RUN pendiente de un paso posterior).
Pedido del dueño: los colegios que no participan del SAE no deben tener el requisito de la lista, ni como pendiente ni como bloqueo.
- **Script** `backend/produccion/26_sae_no_aplica.py --anio 2027 [--apply]` (DRY-RUN por defecto, idempotente). Orden: migraciones de proceso anual y SAE, luego `19_cargar_lista_sae.py --carpeta ... --anio 2027 --apply`, luego este script.
- **Quiénes**: colegios con matrículas en el año anterior o en el año (y `activo` si la columna existe) sin lista SAE vigente del año. Se omiten los que tienen lista, el RBD 1520 y los procesos `cerrado`. Una fila con `sae_estado` `no_aplica` o `cargada` no se toca.
- **Qué escribe**: `sae_estado = 'no_aplica'` y motivo «El establecimiento no participa del Sistema de Admisión Escolar 2027 (sin lista de resultados).», más un evento `sae_no_aplica_automatico` (sin usuario) en `proceso_anual_evento`. **Nunca cambia `estado`.**
- **Decisión de la fila inicial**: si el colegio no tiene fila, se crea con `estado = 'no_iniciado'` (el defecto de la tabla, equivalente a «sin fila»), así el estado visible no cambia, el Director/a inicia el proceso cuando quiera y `iniciar` no pisa `sae_estado`. Es la única forma de guardar el paso sin iniciar el proceso por el Director/a. El checklist ya trata `no_aplica` con motivo como cumplido y la alerta `sin_lista_sae` no se emite.
- **Reversa**: si se carga una lista a un colegio marcado, `sae_service.escribir_carga` pasa el paso a `cargada` (steering 27).
- Tests: `backend/tests/test_sae_csv_y_no_aplica.py`.

## Parvularia en la estructura del proceso anual y causa del RBD 1518 (dic 2026, rama `parv-prekinder`, integrada en `parv-restric-adultos`)
Estado: IMPLEMENTADO (commit `b2c8a1b`). Sin migraciones ni escrituras en BD. Pedido: «agregar prekínder»; el RBD 1534 (Uruguay) y la Directora del RBD 1518 (Marjorie Silva) no podían agregar Pre-kínder.
- **Causa 1 (RBD 1534 y 1518)**: el selector de tipo de enseñanza de `EstructuraAnual.tsx` ofrecía solo 110, 310 y los tipos >= 310 ya presentes en filas, sin parvularia (10). Ahora ofrece 10, 110, 310 y los tipos que el colegio imparte (filas y cursos del año anterior, incluidos TP 410/510/610/810 con etiqueta). Adultos y especial siguen fuera.
- **Parvularia**: selector de grado «Pre-kínder (NT1)» = 4 y «Kínder (NT2)» = 5; etiqueta canónica «1er nivel de Transición (Pre-kinder) A» y «2° nivel de Transición (Kinder) A» (la de `matricula.curso` y `curso_textos` del 1534). El mapa de promoción usaba «Kínder A», que no calzaba: `reglas_promocion.py` usa ahora la canónica. Los códigos reales de parvularia (10, grados 4 y 5) quedan confirmados con los datos del 1534 y 1518.
- **Propuesta**: Pre-kínder (10,4) no tiene curso de origen que lo alimente y se omitía; ahora se repite desde el año anterior. **Proyección**: etiquetas «Pre-kínder (NT1)» y «Kínder (NT2)»; el mapa (10,4) a (10,5) a (110,1) ya funcionaba y queda probado (`tests/test_parvularia_proceso_anual.py`).
- **Causa 2 (RBD 1518, Marjorie Silva, id 15, un solo acceso Colegio activo)**: el 1518 imparte parvularia (10, grados 4 y 5), básica y TP 610, así que no podía agregar Pre-kínder por el mismo selector (causa 1). Además, al **solicitar acceso**: la API no exigía cursos a perfiles que no los piden (sus solicitudes 2 a 5 del 9-dic ya existen en BD), pero los cursos del formulario salían solo de matrículas del año (el 1518 tiene 1 matrícula 2027), así que un Profesor jefe no podía elegir cursos (422 «curso no existe»). Ahora `admin_usuarios_service.listar_cursos` y `_cursos_existentes` suman los cursos de la oferta educativa del año, y el formulario (`SolicitarAccesoEquipo.tsx`) explica en español qué falta. **Solicitar acceso no es bloqueante**: los demás perfiles se pueden pedir igual (steering 20).
- Despliegue: solo backend (restart) y frontend (build).

## Gate por colegio en marcha blanca (dic 2026)
- `PROCESO_ANUAL_BLOQUEA_NO_ACTIVOS` (defecto `false`): con `PROCESO_ANUAL_EXIGE_ACTIVACION=true`, solo los colegios con proceso **activo** quedan validados contra su estructura confirmada (cursos no confirmados ocultos y 409). Un colegio sin proceso activo matricula como siempre. Con `true` se vuelve al comportamiento original (un colegio no activo recibe 409 con lo que falta). Motivo: encender la bandera por el 1520 bloqueaba a los demás colegios.
- Colegios fuera del SAE (Centro de Capacitación Laboral 14300, especial 212 a 218, adultos, VTF cuando se incorporen): el gate no aplica a especial ni adultos; sin lista SAE las reglas defensivas no bloquean y el paso SAE queda `no_aplica` (script 26).

## Parvularia completa y educación especial en la estructura (dic 2026, rama `parv-especial-grados`)
Estado: IMPLEMENTADO. Sin migraciones. Pedido: el RBD 1510 (Escuela Especial de Lenguaje, solo tipo 214) cargó Pre-kínder/Kínder como tipo 10 porque el selector no ofrecía sus cursos reales, y pidió «medio mayor».
- **Parvularia (10)**: el selector ofrece siempre Nivel Medio Mayor (3), Pre-kínder (4) y Kínder (5), más los grados de tipo 10 que el colegio haya impartido (6 «Sala Cuna Menor», 7 «Sala Cuna Heterogéneo», 8 «Nivel Medio Heterogéneo», 10 «Heterogéneo»; los grados 1 y 2 tienen textos incoherentes y no se ofrecen). `reglas_promocion.ETIQUETA_PARVULARIA` es la fuente de las etiquetas. Mapa de promoción: se agrega (10,3) a (10,4); (10,3) es grado de ingreso (se repite del año anterior). Validación: tipo 10 acepta grados 1 a 10.
- **Educación especial (212 a 218)**: la estructura ya la acepta (`reglas_proceso_anual.tipo_admite_estructura`), con sus grados reales: 22 «Nivel Medio Menor», 23 «Nivel Medio Mayor», 24 «Nivel de Transición 1», 25 «Nivel de Transición 2», 1 a 8 «N° Básico», 31 y 32 «Laboral 1/2» (`ETIQUETA_ESPECIAL`). Adultos siguen rechazados. Siguen **fuera de la proyección SAE, de la pre-matrícula y del gate** (decisión 5): solo alimentan `oferta_educativa` y `curso` (cupos). La propuesta repite los cursos del año anterior de estos tipos (no quedan en «no continúan»).
- **API**: `GET /proceso-anual/propuesta` devuelve además `grados_disponibles` (tipo, grado, etiqueta) y `solo_especial`. Con `solo_especial` la pantalla muestra al inicio «Su establecimiento es de educación especial: el proceso anual es opcional; puede registrar sus cursos y cupos aquí o matricular directamente desde Admisión Escolar».
- **Wizard**: `seleccionarCurso` ya no toma el primer número del texto del curso (daba grado 1 a «Nivel de Transición 1 A» y a «1er nivel de Transición (Pre-kinder) A»). `utils/gradoCurso.ts` (`resolverGradoLetra`) resuelve grado y letra por tipo y etiqueta real. Verificación: `node --experimental-strip-types frontend-matriculas/scripts/verificar-grado-curso.mjs`.
- **Corrección de datos**: `produccion/29_corregir_grado_especial.py` (DRY-RUN por defecto, `--apply`, respaldo JSON; NO aplicado) corrige matrículas 2027 de tipos 212 a 218 con grado que no calza con su curso (las 4 del 1510: 103119 y 105016 anuladas, 103122 y 107538 Pendiente Firma; grado 1 a 24 y texto canónico).
- **Pendiente del dueño**: el 1510 guardó Pre-kínder A/B/C y Kínder A/B como tipo 10 en `oferta_educativa` y `curso` 2027 (sin matrículas tipo 10); no se tocaron. Deben reemplazarse por los cursos tipo 214 (Medio Mayor, NT1, NT2) desde la pantalla.

## Reasignar alumnos al quitar un curso de la estructura (rama `ficha-imprimible`)
Caso real (Escuela Alemania, RBD 1533): la directora quitó 6°B, 7°B y 8°B y quedaron 29 pre-matrículas «Por renovar» en cursos que ya no existían (la pre-matrícula automática promueve con la misma letra).
- **Pantalla** (`EstructuraAnual.tsx`): al quitar un curso con matrículas o pre-matrículas vigentes del año (la propuesta trae `vigentes` y `confirmadas` por curso) se abre un modal con la cantidad y el selector del curso destino del mismo tipo y grado que queda en la lista. Si no queda otro curso del grado, se ofrece dejarlas «sin curso asignado». Si hay firmadas o confirmadas, el modal exige marcar que se mueven también. Lo decidido viaja como `reasignaciones` junto con la estructura (`PUT /proceso-anual/estructura`).
- **Servidor** (`proceso_anual_service._reasignar_al_quitar`, misma transacción que guardar la estructura, con o sin proceso activo): quitar un curso con alumnos sin reasignación indicada responde 409 con la cantidad («tiene N alumnos»). Se mueven siempre `Por renovar` y `Pendiente firma`; las Firmadas o Activas confirmadas solo con `mover_confirmadas` (409 con la cantidad si falta). El destino debe ser otro curso del mismo grado y tipo que queda (422 si no); `sin_curso` solo si no queda otro del grado (deja `letra_curso` NULL y el texto sin letra).
- **Cupos**: si el destino tiene capacidad registrada y quedaría sobre ella (matriculados + en proceso + los movidos) responde 409 con el mensaje de sobrecupo; hay que subir la capacidad o elegir otro curso. Se mantiene la regla de cupos sobre capacidad al confirmar.
- **Evento**: `reasignacion_al_quitar_curso` en `proceso_anual_evento` por curso (tipo, grado, letras, `movidas`, `confirmadas_movidas`), y el evento de estructura incluye `reasignaciones`. `POST /proceso-anual/reasignar` (letra a letra) sigue igual.
- Tests: `backend/tests/test_proceso_anual_quitar_curso.py`.

## Repitente desde ?Confirmar renovaci?n? (rama `repitente-renovacion`)
Caso real: alumna de 4? b?sico A 2026 (RBD 1517) que repite; la pre-matr?cula autom?tica la hab?a promovido a 5? y se corrigi? a mano en la BD. Se suma la casilla **?Alumno/a repitente?** junto al curso en `ConfirmarRenovacion.tsx`.
- **Selector**: al marcarla, el curso 2027 pasa a ser un selector con todas las letras del MISMO tipo de ense?anza y grado que el alumno curs? en el a?o anterior (`GET /matriculas/{id}/opciones-repitente`; estructura del colegio en `oferta_educativa`, y la tabla `curso` del a?o si no hay ninguna de ese grado). Por defecto, la letra de origen. Sin cursos de ese grado: mensaje claro y no se puede confirmar como repitente. Al desmarcar, vuelve al curso propuesto (promoci?n).
- **Servidor** (`PUT /matriculas/{id}/confirmar-renovacion`, cuerpo opcional `{repitente, letra}`): en la misma transacci?n de `confirmar_renovacion_db` mueve la pre-matr?cula (tipo, grado, letra y texto can?nico) y agrega `[Repitente] Repite <curso>` a `observaciones`. L?gica compartida con el endpoint de Director/a en `proceso_anual_service` (`resolver_destino_repitente`, `aplicar_destino_repitente`, `cursos_mismo_grado`). Destino de otro grado/tipo o curso inexistente: **422**. Se aplican el alcance por curso (el destino tambi?n debe estar en el alcance), el gate del proceso anual con el curso destino, el SAE y el sobrecupo: Matriculador y Docente_Jefe reciben 409 si el destino no tiene vacantes; Director/a y TI pueden (decisi?n 1 de steering 23). Un alumno ya contado en ese curso no suma.
- **Decisi?n (qui?n)**: desde la confirmaci?n pueden marcar repitente los mismos perfiles que confirman renovaciones (Colegio, Matriculador, Docente_Jefe dentro de su alcance, TI y Admisi?n SLEP), porque quien matricula est? con el apoderado presente y el cambio queda acotado a un curso del mismo grado, con todas las reglas anteriores. **`POST /proceso-anual/matricula/{id}/repitente` se mantiene solo para Director/a y TI** (decisi?n 8): es la correcci?n posterior y masiva de pre-matr?culas y la ?nica que recrea la de un `Egresado`; no se abre.
- **Grilla**: Admisi?n Escolar muestra la insignia ?Repitente? en las matr?culas con `[Repitente]` en observaciones (`esRepitenteRenovacion`); el estado sigue siendo Activa/Pendiente Firma (el badge de estado ?Repitente? existente es otro caso). Sin migraci?n.

## Cambiar curso desde «Confirmar renovación» (rama `cambiar-letra-renovacion`)
Caso real (RBD 1521): alumno con pre-matrícula 2027 en «4° Medio P» (tipo 610, Técnico-Profesional) que pasa a «4° Medio A» (tipo 310, Humanista-Científico). Junto al curso, además de «Alumno/a repitente», hay una casilla **«Cambiar curso (otra letra del mismo nivel)»**.
- **Selector**: `GET /matriculas/{id}/opciones-cambio-letra` lista los OTROS cursos del MISMO grado de la estructura del año (`oferta_educativa`; la tabla `curso` si no hay). En media (tipos 310, 410, 510, 610, 710, 810) incluye todos los tipos; en básica y parvularia, solo el mismo tipo (`proceso_anual_service.TIPOS_MEDIA_CAMBIO`). Cada opción trae `cod_tipo_ensenanza`, `tipo_nombre` y `cambia_tipo`. Sin otros cursos: «No hay otros cursos de este nivel en la estructura; el Director/a puede agregarlo en Proceso de matrícula > Cursos y cupos» con enlace a `/proceso-anual?paso=cursos`.
- **Modal**: al elegir un curso distinto del asignado, «El estudiante quedará en <nuevo> y no en <asignado>. ¿Confirma el cambio?» con «Sí, cambiar» y «Cancelar» (cancelar vuelve al curso por defecto). Si cambia el tipo de enseñanza lo dice: «El estudiante quedará en 4° Medio A (Humanista-Científico) y no en 4° Medio P (Técnico-Profesional): cambia de plan de estudio. ¿Confirma?». Con repitente se aplica el mismo modal si la letra elegida difiere de la que cursó el año anterior.
- **Exclusión**: repitente y cambio de curso son excluyentes en la UI (cada casilla deshabilita la otra) y el servidor responde 422 si llegan juntos.
- **Servidor** (`PUT /matriculas/{id}/confirmar-renovacion`, cuerpo opcional `{cambio_letra, letra_nueva, cod_tipo_ensenanza (del curso destino), cod_grado?}`): `confirmar_renovacion_db(..., cambio_letra=)` mueve la pre-matrícula en la misma transacción (tipo, letra y texto canónico; `nivel_ensenanza` se conserva porque dentro de media no cambia) con `aplicar_destino_repitente` y agrega `[Cambio de curso] 4° Medio P (610) -> 4° Medio A (310)` a `observaciones`. 422 si el grado difiere, el tipo no es del mismo grupo (por ejemplo básica a media) o el curso no existe; 403 si el destino está fuera del alcance por curso; 409 por sobrecupo a Matriculador y Docente_Jefe (Director/a y TI pueden); gate del proceso anual y SAE con el curso destino. Elegir el mismo curso no cambia nada. Mismos perfiles que confirman renovaciones; sin migración.
- Tests: `backend/tests/test_cambio_letra_renovacion.py`.

## «No renueva» general y cupos (rama `ocupacion-curso`)
El Director/a puede marcar «No renueva» cualquier pre-matrícula por renovar o pendiente de firma (con motivo) para liberar el cupo; el cupo cuenta solo matriculados reales para bloquear a Matriculador y Docente_Jefe. Detalle en steering 23 y 27. La proyección y los conteos de matriculados del proceso anual dejan de contar a quien está en «No renueva» (`SQL_ES_MATRICULADO`). No hay plazo automático de expiración de pre-matrículas.

## Solo capacidad autorizada en «Cursos y cupos» (dic 2026, rama `solo-capacidad`)
Los directores restaban a mano (cupos = capacidad - continuidad - nuevos) y anotaban vacantes en vez del total (un 7° básico con 24 alumnos quedó con 9 cupos). Decisión del dueño: el Director/a ingresa **solo la capacidad autorizada** de cada sala (máximo de estudiantes; es el límite de bloqueo del sobrecupo) y el sistema calcula las vacantes.
- Paso 1 del asistente (`EstructuraAnual.tsx`) y Oferta educativa: se quitó el campo «Cupos que ofrece»; el texto sobre la tabla indica que no se reste a los alumnos. Columnas de solo lectura: «Continúan (por confirmar)», «Nuevos SAE», «Matriculados», «Vacantes» y «Vacantes hoy» (definiciones y regla del grado en steering 23).
- `PUT /proceso-anual/estructura` y `PUT /oferta`: `cupos_ofrecidos` se acepta pero se ignora; se guarda igual a la capacidad. Confirmar solo exige capacidad (`reglas_proceso_anual.validar_estructura`). La proyección y las alertas (déficit, holgura, `cupos_sobre_capacidad`) usan `limite_cupos`; con cupos = capacidad la alerta `cupos_sobre_capacidad` ya no puede dispararse. Tras activar, la capacidad no puede quedar bajo los matriculados (409).
- `GET /proceso-anual/propuesta` agrega por fila `matriculados`, `en_proceso`, `por_confirmar`, `nuevos_sae_grado`, `cursos_en_grado`, `vacantes_hoy` y `vacantes_proyectadas`.
- Datos ya guardados: `produccion/34_capacidad_como_total.py` (DRY-RUN; NO aplicado). En el DRY-RUN de dic 2026: 377 filas 2027 en 24 colegios, 62 cambian (cupos distinto de la capacidad; 0 con capacidad NULL) y 2 cursos del RBD 1520 tienen capacidad menor que matriculados + por confirmar (2° Medio B y 3° Medio C).

## Monitoreo por establecimiento: columnas, acción sugerida y semáforo (rama `reportes-proceso`)
Estado: IMPLEMENTADO; sin migración. `GET /proceso-anual/monitoreo` y su Excel devuelven **una fila por establecimiento (los 66)**, tengan o no fila en `proceso_anual` (sin fila = «No iniciado»). Nivel central: TI, UATP, Admision_SLEP, Visualizador_SLEP y Planificacion_SLEP (pestaña `oferta`). Solo conteos, sin datos personales; el Excel queda en `auditoria_exportacion` (`monitoreo_proceso_anual`).
- **Columnas** (tabla y Excel, mismo orden): Semáforo, Colegio, Proceso, Estructura confirmada, Fecha de activación, Lista SAE (cargada / no aplica / pendiente), Cursos en estructura, Cursos sin capacidad, Matriculados, Por confirmar, Pendientes de firma, Firmadas Clave Única, Firmadas papel, Matrículas nuevas (sin matrícula del año anterior en el colegio), No renueva, Egresados del año anterior (solo Excel/`egresados`), % avance de firmas, Último movimiento, Acción sugerida. Mismas definiciones que el Panel de Control (steering 20); los conteos por colegio cuentan alumnos distintos.
- **Último movimiento**: máxima fecha entre la matrícula del año (sin pre-matrículas «Por renovar» ni fechas futuras), `firma_manual_en` y `firma_matricula.fecha_firma`.
- **Acción sugerida** (`reglas_panel_proceso.accion_sugerida`): cerrado «Proceso cerrado»; no iniciado con alumnos y que imparte tipos del proceso «Configurar cursos y capacidad», si no «No requiere» (jardines VTF, especial y adultos sin proceso); en configuración con estructura confirmada «Activar proceso {año}», si no «N curso(s) sin capacidad» o «Confirmar cursos y capacidad»; activo «N curso(s) sin capacidad», «Activo sin firmas» (0 firmadas), «Seguir firmas pendientes» o «Sin pendientes».
- **Semáforo** (`reglas_panel_proceso.semaforo`): rojo = no iniciado con alumnos, o activo sin movimiento en más de 3 días (o sin movimiento alguno); amarillo = avance de firmas menor a 30%; verde = el resto, incluidos los que no requieren el proceso y los cerrados. Constantes `UMBRAL_AVANCE_PCT` y `DIAS_SIN_MOVIMIENTO`.
- **Rendimiento**: cada colegio exige varias consultas (estado, proyección, SAE). `proyeccion_service.monitoreo_slep` las reparte en 6 hilos con conexión propia (unos 25 s los 66, antes más de 90 s en serie) y guarda el resultado 90 s por año y colegio, así exportar justo después de ver la tabla no recalcula.
- **Frontend**: `MonitoreoProcesoAnual.tsx` con totales sobre la lista filtrada, búsqueda por nombre o RBD, filtros de proceso y semáforo, orden por cualquier columna y «Exportar Excel». El nombre del colegio (si el proceso no está «No iniciado») selecciona ese colegio en el Layout y abre `/proceso-anual`, el detalle existente.

## Equivalencia de media y pre-matr?cula en liceos t?cnico-profesionales; monitoreo de colegios sin proceso (dic 2026, rama `sae-tp-y-monitoreo`)
Estado: IMPLEMENTADO; sin migraci?n. Detalle de la regla de demanda en steering 27.
- **Proyecci?n y alertas**: la demanda se agrupa por (tipo, grado) despu?s de aplicar la equivalencia de media. El caso real del 1504 (?1? medio: 263 proyectados y ning?n curso? y ?1? medio t?cnico-profesional: sobran 300 cupos, demanda 0?) pasa a ?1? medio t?cnico-profesional: demanda 263? contra los cupos de sus cursos TP, y desaparece la alerta `grado_con_demanda_sin_cursos`. Varios tipos TP de un grado salen como una sola fila. Un grado con 310 y TP conserva sus dos filas.
- **Pre-matr?cula** (`reglas_promocion.destino_promocion(tipo, grado, tipos_impartidos, media_por_grado)` y `produccion/21_prematricula_anual.py`): el destino de (110, 8) es (310, 1) si el colegio tiene 310 en 1? medio. Si no lo tiene pero s? un tipo TP en 1? medio, el destino es ese TP; con varios, **el de m?s matr?cula** (matr?cula Activa del a?o de origen en ese tipo y grado) y, en empate, **el primero de la estructura** (orden de tipo, grado y letra). Misma letra si existe en ese TP; si no, la primera letra de su estructura (`letra_destino`). Lo mismo para cualquier promoci?n 310 -> 310 hacia un grado donde no hay 310 pero s? TP. TP -> TP no cambia. ?Egresa del establecimiento? solo si no imparte ning?n tipo de media; si el grado destino no tiene TP pero el colegio imparte TP en otro grado, se usa el menor de sus tipos TP. La propuesta de estructura (`propuesta_estructura`) usa la misma regla. El script imprime cu?ntos alumnos se promovieron a TP por esta v?a. Caso de prueba: RBD 1516 (37 alumnos que se hab?an corregido a mano).
- **Monitoreo SLEP**: `reglas_proceso_anual.requiere_proceso(tipos)` = el colegio imparte alg?n tipo con SAE (b?sica o media). Los jardines VTF (parvularia sin b?sica ni media), los colegios solo de educaci?n especial y los solo de adultos quedan ?No requiere? y en verde aunque tengan pre-matr?culas, porque el proceso anual es opcional para ellos (antes los jardines con tipo 10 sal?an ?Configurar cursos y capacidad? en rojo). Un colegio con b?sica o media sigue como antes.
- Pruebas: `backend/tests/test_equivalencia_media.py`.

## Cuadro «Proyección {año}» del Panel de Control (rama `proyeccion-2027`)
Estado: IMPLEMENTADO. Sin migración. Problema: los alumnos nuevos que asignó el SAE y aún no se matriculan no tienen matrícula, así que no entraban en ningún KPI del Panel. Caso verificado RBD 1520 (lectura de la BD): capacidad 633, nuevos SAE sin matricular 81, matriculados 203, por confirmar 298.
- **Qué muestra** (`GET /dashboard/proyeccion?anio=&establecimiento_id=&nivel=`, guardia `requiere_pestana(TAB_PANEL)`, así que los perfiles acotados por curso y el Panel reducido reciben 403 y no ven el cuadro): proyectados, matriculados, por confirmar, nuevos SAE sin matricular, pendientes de firma, capacidad total, vacantes y dos porcentajes lado a lado, con desglose por nivel (parvularia, básica, media). Vista colegio (su colegio, o el elegido por TI/nivel central) y vista SLEP agregada (sin colegio; mismos hilos y caché de 90 s del monitoreo). Respeta el filtro de nivel del Panel. Solo para años desde `ANIO_PROCESO`.
- **Proyectados** = la demanda de `proyeccion_service.proyeccion_cur` (continuidad + nuevos SAE sin matrícula del año, sin «se va», sin doble conteo, con la equivalencia 310/TP). Adultos y especial quedan fuera. Matriculados, por confirmar y pendientes usan las definiciones del Panel (`reglas_panel_proceso`), por (tipo, grado) y agrupadas con la misma equivalencia; un alumno con dos matrículas del año en cursos distintos cuenta en cada curso, y los adultos o especial no entran (por eso puede diferir en 1 o 2 de las tarjetas del Panel).
- **% avance sobre proyectados** = matriculados / proyectados («avance del proceso»). **% ocupación sobre capacidad** = matriculados / suma de `capacidad_autorizada` de la estructura del año («ocupación de las salas»). Vacantes = capacidad − matriculados. Reglas puras en `reglas_cuadro_proyeccion.py`.
- **Sin datos, no 0**: colegio sin estructura o sin capacidad → ocupación y vacantes `null` («Sin datos» con la explicación); sin lista SAE (SAE aplicable y paso pendiente) → nuevos SAE `null` y aviso; sin proyectados → avance `null`. Si el SAE «no aplica», los nuevos son 0. En la vista SLEP la ocupación y las vacantes cuentan solo los colegios con capacidad, y la cabecera informa cuántos no tienen lista SAE ni capacidad.
- **Botón «Ver nuevos SAE pendientes»** (`puedeVerNuevosSaePendientes` / `roles.puede_ver_nuevos_sae_pendientes`: Director/a, Matriculador, TI y Admisión SLEP; solo con un colegio y lista cargada) abre `/sae?anio=&colegio=&lista=nuevos_pendientes`, que ya filtra la lista «Alumnos nuevos pendientes de matricular» de `GET /sae/resumen`. El Matriculador no tiene el Panel completo: llega por el menú «Lista SAE».
- **Permisos de la lista, hallazgo**: `puede_ver_resumen_sae` es más amplio que lo pedido (además de Director/a, Matriculador, TI y Admisión SLEP incluye Visualizador_Colegio, UATP, Planificacion_SLEP y Visualizador_SLEP). El resumen nominal lleva RUN y nombre, pero **nunca contactos** (celular y correo salen solo por `GET /sae/precarga`, solo con escritura en el colegio), así que no se cambió el endpoint (mismo punto abierto del steering 27 sobre listas nominales de menores). El Matriculador con alcance por curso y el Profesor jefe reciben 403, como antes. El botón es un subconjunto: no se le ofrece al nivel central de solo lectura.
- **Monitoreo SLEP**: columnas `Proyectados`, `Nuevos SAE sin matricular`, `% avance` y `% ocupación` (más `capacidad_total` en el JSON), también en el Excel y en los totales; los datos que no se pueden calcular salen «Sin datos».
- Pruebas: `backend/tests/test_cuadro_proyeccion.py`.

## Fila fantasma: curso propuesto que no se podia quitar (fix-fila-fantasma, frontend 1.2.0-beta.16)
- Causa: propuesta_estructura volvia a mezclar los cursos del año anterior (en especial los de educación especial, que se repiten siempre) con lo guardado en oferta_educativa, aunque el Director/a ya los hubiera quitado. Quitar una fila propuesta (sin fila en oferta ni matrículas) solo la sacaba del estado local: al guardar no había nada que borrar y la propuesta la devolvía al recargar (caso RBD 1509, 7° Básico B 2027).
- Regla nueva (eglas_proceso_anual.estructura_es_autoritativa, sin migración): si la estructura está confirmada, el proceso está activo/cerrado o ya hay un evento estructura_guardada/estructura_confirmada/estructura_modificada, la propuesta devuelve SOLO lo guardado en oferta_educativa (solo_guardada=true). Antes de la primera acción del Director/a sigue proponiendo desde el año anterior y cada fila se puede quitar. Quitar un curso con matrículas o pre-matrículas vigentes sigue siendo 409 (decisión 3), con mensaje que pide reasignar primero; el modal de la UI nombra la cantidad.
- Monitoreo, vista ejecutiva, avisos y checklist ya contaban «cursos sin capacidad» solo sobre oferta_educativa (calcular_estado -> _estructura); queda cubierto por tests.


## Hotfix retroceso (dic 2026, rama `hotfix-retroceso`, v1.2.0-beta.22)
Una pre-matricula con `estado_renovacion='Por renovar'` es una propuesta del sistema (supone promocion), no un curso ya cursado. `matricula_service.historial_academico` la excluye de la regla de retroceso (400) y de `_evaluar_reingreso`; el espejo `esPropuestaPrematricula` (`utils/reingreso.ts`) la excluye del curso previo del wizard. Un alumno repitente cuya pre-matricula 8° quedo en otro colegio ya no se bloquea al matricularse en 7° (muestra Repitencia). `Pendiente firma`, `Firmada` y el historial real siguen contando. El retiro por traslado del mismo año ya cierra como Retirado la pre-matricula Activa del colegio de origen (incluida 'Por renovar'); no se agrego logica nueva. Tests: `backend/tests/test_retroceso_prematricula.py`.
