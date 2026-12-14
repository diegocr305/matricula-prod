# Reportes y vista ejecutiva del proceso de matrícula

Estado: IMPLEMENTADO en la rama `vista-ejecutiva` (FEAT-001 a FEAT-003). La migración `apply_foto_diaria_migration.py` **NO está aplicada** (solo DRY-RUN). Los informes por correo vienen **apagados**. Todo vive en el schema `matriculas`. Convive con `30-ficha-imprimible.md`.

## Origen del pedido (dueño, dic 2026)
El jefe de UATP pidió «un reporte de cómo va el registro». El dueño pidió una vista para el Director Ejecutivo con foto diaria, informes por correo al Director/a y a UATP, saber quiénes no han confirmado la estructura de sus cursos y que el Panel de Control abra por defecto en el año del proceso (2027) y no en el histórico.

## Vista ejecutiva (`/vista-ejecutiva`)
- Pantalla `features/ejecutiva/` (grupo «Análisis» del menú, `puedeVerVistaEjecutiva`). Solo nivel central: TI, UATP, Visualizador_SLEP, Planificacion_SLEP y Admision_SLEP (`roles.puede_ver_vista_ejecutiva`). Los perfiles de colegio reciben 403 (nunca 401).
- API (`routers/vista_ejecutiva.py`, guardia `requiere_pestana(TAB_OFERTA)`): `GET /vista-ejecutiva?anio=`, `GET /vista-ejecutiva/semaforo-avance`, `GET /vista-ejecutiva/exportar-pdf` (registra la exportación `vista_ejecutiva`). El Excel es el existente `/proceso-anual/monitoreo/exportar`.
- Indicadores: proyectados, matriculados, % de avance, firmadas (Clave Única y papel), nuevos SAE sin matricular, colegios activos de los que deben cumplir el proceso. Además: quiénes no han iniciado, están configurando, confirmaron la estructura pero no activaron, tienen cursos sin capacidad o están activos sin firmas; ranking de más avance y más atrasados; tabla por establecimiento con etiqueta (liceo técnico, humanista, etc.) y acción sugerida; curva diaria.
- **Regla única de cifras**: en toda superficie ejecutiva (vista, PDF, foto diaria, informes) `matriculados = fila['matriculados_proyeccion']` del monitoreo (la misma base del % de avance del cuadro «Proyección» del Panel). Las firmas son `firmadas_clave_unica` y `firmadas_papel`. No se mezcla con `fila['matriculados']`.
- «No requiere»: los colegios que no deben cumplir el proceso (adultos, especial, sin SAE aplicable) salen como «No requiere» y no cuentan en los totales ni en el ranking.
- **Semáforo de avance en el Panel de Control** (`SemaforoAvanceProceso.tsx`, rojo/amarillo/verde por colegio, reutiliza el semáforo de `reglas_panel_proceso`).
- **Año por defecto**: la vista y el Panel parten en el año del proceso (`config/anioAdmision.ts` → `GET /matriculas/anios-permitidos`; con el período siguiente abierto, el mayor año permitido, hoy 2027) y no en «Histórico». Sin `anio` el servidor usa `reglas_vista_ejecutiva.anio_admision_vigente`; el frontend pasa el año explícito.
- Sin datos personales: solo conteos y nombres de establecimientos (PDF, Excel y correos incluidos).

## Foto diaria (`proceso_foto_diaria`)
- Una fila por (fecha, año, establecimiento) con los conteos del monitoreo. `services/foto_diaria_service.py`; barrido horario `_bucle_foto_diaria` en `main.py` (`FOTO_DIARIA_BARRIDO_SEGUNDOS`, 3600, mínimo 600; espera inicial de 60 s). UPSERT idempotente.
- **Reconstrucción aproximada** del pasado: `produccion/36_foto_diaria.py --reconstruir` (DRY-RUN por defecto, `--apply`). Acumula por día y colegio las matrículas (`fecha_matricula`, no anuladas, fuera de «por renovar») y las firmas (`firma_matricula.fecha_firma` para Clave Única; `matricula.firma_manual_en` para papel). **No considera retiros, anulaciones ni cambios de estado posteriores**, así que puede diferir de lo que habría mostrado una foto real. Solo escribe matriculados y firmas, con `ON CONFLICT DO NOTHING`: nunca pisa una foto real.
- Sin la tabla, `curva_disponible=false` y la vista muestra el aviso en lugar de la curva; nada falla.

## Informes semanales por correo (FEAT-003)
- **Apagados por defecto.** `INFORME_UATP_ACTIVO` e `INFORME_DIRECTOR_ACTIVO` (false), `INFORME_DIA_SEMANA` (0 = lunes, 0 a 6) e `INFORME_HORA` (8, 0 a 23, hora America/Santiago). Requieren `apply_foto_diaria_migration.py` aplicada y SMTP configurado.
- Barrido `main._bucle_informes` (cada 3600 s, `asyncio.to_thread`, nunca termina por error, log `[INFORMES]`); la tarea solo se crea si alguna bandera está activa. `reglas_informe.toca_enviar` es verdadera el día configurado, desde la hora configurada y si la semana no se envió: un reinicio o un retraso el mismo día igual envía, una sola vez.
- **Anti-repetición**: tabla `informe_envio` con `UNIQUE (tipo, id_establecimiento, semana)` (semana ISO `YYYY-Www`; UATP usa `id_establecimiento = 0`). El claim es `INSERT ... ON CONFLICT DO NOTHING RETURNING id`: si no devuelve fila, ya se envió o se está enviando esa semana y se omite. Si el envío falla por completo, se borra el claim y se reintenta en la hora siguiente. Sin la tabla no se envía nada y se avisa una vez en el log.
- **UATP y TI**: un correo por destinatario (usuarios activos con rol UATP o admin_slep) con avance total, colegios en rojo, sin estructura confirmada, sin iniciar, y el Excel `Proceso_anual_<año>.xlsx` adjunto; botón a `/vista-ejecutiva`.
- **Director/a**: un correo por colegio que debe cumplir el proceso, a los accesos activos con rol `Colegio`: avance, pendientes de firma (y los de más de 2 días, `DIAS_PENDIENTE_FIRMA`), nuevos SAE sin matricular, cursos sin capacidad o con 5 vacantes o menos (`POCAS_VACANTES`), si falta confirmar la estructura o activar el proceso, y enlace a `/proceso-anual?paso=revision`. La única consulta nueva es un COUNT de `Pendiente Firma` antiguas (sin personas).
- Todo correo se arma con `email_html.construir_correo` y sale por `correo_limitador.enviar` (pausa de 3 a 8 s entre envíos, tope por hora y día). `construir_correo` acepta un tercer elemento opcional en cada adjunto (subtipo MIME) para el Excel. Prohibido incluir RUN o nombres de alumnos o apoderados; los constructores (`reglas_informe`) devuelven solo claves permitidas y hay tests que lo comprueban.
- **Botones de TI** en la vista ejecutiva (solo `roles.es_ti` / `esTi`; los demás reciben 403):
  - `POST /vista-ejecutiva/informe-uatp/enviar`: envía ahora aunque `INFORME_UATP_ACTIVO` sea false; no consume el claim semanal; auditado como `informe_uatp_manual`. Sin SMTP o sin destinatarios responde 503.
  - `GET /vista-ejecutiva/informe-director/vista-previa?establecimiento_id&anio`: devuelve `{asunto, html, texto, destinatarios_cantidad}` sin enviar nada; auditado como `informe_director_vista_previa`. La pantalla lo muestra en un `iframe` con `sandbox` y `srcDoc` (sin scripts).
  - `GET /vista-ejecutiva` agrega `informes` (estado de los envíos automáticos) solo para TI.

## Permisos resumidos
| Capacidad | TI | UATP | Visualizador_SLEP / Planificacion_SLEP / Admision_SLEP | Colegio y demás |
|---|---|---|---|---|
| Ver vista ejecutiva, PDF y Excel | Sí | Sí | Sí | 403 |
| Enviar informe UATP ahora, vista previa del correo al Director/a | Sí | No | No | 403 |
| Recibe el informe semanal UATP | Sí | Sí | No | No |
| Recibe el informe semanal del colegio | No | No | No | Director/a (`Colegio`) |

## ORDEN DE DESPLIEGUE (migración ANTES del restart; NO aplicada)
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
cd backend
./venv/bin/python apply_foto_diaria_migration.py             # DRY-RUN, revisar
./venv/bin/python apply_foto_diaria_migration.py --apply
./venv/bin/python produccion/36_foto_diaria.py --reconstruir           # DRY-RUN
./venv/bin/python produccion/36_foto_diaria.py --reconstruir --apply   # curva aproximada del pasado
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Después, y solo si se desea, en `backend/.env`: `INFORME_UATP_ACTIVO=true` y/o `INFORME_DIRECTOR_ACTIVO=true` (más `INFORME_DIA_SEMANA` e `INFORME_HORA`), y reiniciar el backend. Probar antes con la vista previa y «Enviar informe UATP ahora». Un solo worker de uvicorn. `FRONTEND_URL` debe ser el dominio de producción (los botones de los correos lo usan).

## Pendientes
- Aplicar la migración y revisar con datos reales la curva reconstruida.
- Confirmar con el Director Ejecutivo qué otros indicadores quiere (la vista solo muestra conteos).
- Selector de colegio por nombre en el resto de pantallas centrales (hoy ID numérico); en esta vista ya es por nombre.
- Manual UATP: PDF no regenerado (solo el generador); regenerar con `docs/manual_uatp/generar_manual_uatp.py` antes del build.

## Panel de Control: iconos «i» y regla de «por confirmar» (rama `panel-info-tooltips`)
- **Icono «i»** (`components/InfoTip.tsx`): cada número del Panel (7 datos y 2 porcentajes del cuadro Proyección, encabezados de la tabla por nivel, Matriculados, Pre-matrículas por confirmar, Retiros netos y las tarjetas de «Proceso de matrícula») lleva un botón «i» con la explicación de cómo se calcula. Abre con mouse, foco de teclado y toque; Escape cierra. Reemplaza el `title` que solo aparecía al pasar sobre el número. Los textos viven junto al componente que muestra el número y repiten las definiciones de `reglas_panel_proceso` y `reglas_proyeccion`.
- **Alcance visible**: el cuadro Proyección dice que NO incluye educación especial ni adultos (steering 28, decisión 5); las tarjetas de abajo dicen que incluyen todos los niveles. Por eso Matriculados difiere (2027, todos: 448 contra 484; la diferencia son 36 matrículas de educación especial). No se igualaron.
- **Regla de «por confirmar»** (una sola, `reglas_panel_proceso.SQL_POR_CONFIRMAR`, steering 23): vigente (sin `fecha_retiro`, estado Activa, Pendiente Retiro o Pendiente Firma, no Anulada, no «No renueva») con `estado_renovacion` «Por renovar». `Retirado`, `Anulada` y con `fecha_retiro` no cuentan; `Pendiente Retiro` sí, tanto en el cuadro como en la tarjeta. La definición ya era idéntica; lo distinto era la unidad: el cuadro contaba alumnos distintos por colegio y grado, la tarjeta alumnos distintos en total. Con año elegido, la tarjeta (`_conteos_proceso`) cuenta ahora alumnos distintos por **colegio** (`COUNT(DISTINCT (id_estudiante, id_establecimiento))`), igual que el cuadro, la vista ejecutiva y el monitoreo. Un alumno con pre-matrícula en dos colegios cuenta en cada uno.
- Verificado solo lectura (2027, todos los colegios): por confirmar 11.273 (tarjeta) contra 11.276 (cuadro) antes; 11.276 contra 11.276 después. Causa: 3 alumnos con pre-matrícula «Por renovar» en dos colegios a la vez (dato por revisar). Sin cambios de esquema.
## Totales en tres niveles (rama `vista-ejecutiva-totales`)
- **Causa de la diferencia vista ejecutiva vs Panel** (2027): la vista sumaba solo los colegios con `requiere_proceso=True` (grupo SAE); el Panel suma todos. Los que no requieren proceso (jardines VTF y escuela especial) aportaban 588 proyectados y 3 matriculados.
- **Regla** (`reglas_vista_ejecutiva.totales_por_grupo`, una sola): `sae` (requiere_proceso), `no_requiere` (el resto; el grupo sale del flag, no de una lista de RBD) y `total_slep` = suma de ambos = bloque Proyección del Panel (`proyeccion_service.cuadro_slep`). Matriculados = `matriculados_proyeccion`, por confirmar = `por_confirmar` del monitoreo (`SQL_POR_CONFIRMAR`). `indicadores()` sigue siendo solo del grupo SAE.
- **Superficies**: pantalla (`TotalesSlep.tsx`, tres bloques con icono «i»; las tarjetas de abajo dicen «colegios SAE»), PDF (sección «Totales del SLEP»), Excel del monitoreo (fila TOTAL = todos, más dos filas de grupo), informe semanal a UATP (tres líneas; el título del avance dice «colegios con proceso SAE») y `produccion/36_foto_diaria.py` (imprime los tres niveles).
- **Foto diaria**: la tabla ya guarda una fila por colegio (los 66), así que `serie()` y la curva son total SLEP; no hay campo nuevo ni migración. `fila_desde_monitoreo` agrega `requiere_proceso` solo en memoria (el UPSERT no lo usa) para `totales_fotos_por_grupo`. Limitación: las filas guardadas no recuerdan el flag; la curva no se separa por grupo.
- **Informe al Director/a**: es por colegio, no lleva totales; sin cambios. Los colegios sin proceso siguen sin recibirlo.
- Verificado solo lectura (2027): SAE 49 colegios 13.379 proyectados / 448 matriculados / 10.686 por confirmar; no requiere 17 colegios 588 / 3 / 585; total 13.967 / 451 / 11.271, idéntico a `cuadro_slep`.
- **Aterrizaje por rol** (rama `inicio-vista-ejecutiva`): `Visualizador_SLEP` (Director Ejecutivo y Jefe de Gabinete) entra directo a `/vista-ejecutiva` al abrir la raiz `/` (incluye el destino tras el login): `roles.ts` `entraAVistaEjecutiva` / `rutaInicioPorRol` y `InicioPorRol` en `App.tsx` (ruta index). `/inicio` (Panel de Control) no se redirige: el menu sigue llevando a el. Sin permiso sobre la vista se conserva el Home.

## Desglose del grupo sin proceso SAE (rama `vista-ejecutiva-desglose`)
- Pedido del Director Ejecutivo: la tarjeta «Jardines VTF y escuela especial» se desglosa en **Jardines VTF**, **Escuelas de educación especial**, **Educación de adultos** y **Otros sin proceso SAE** (solo se muestran los que tienen establecimientos). Cada uno trae establecimientos, proyectados, matriculados, por confirmar y avance. El semáforo de avance y el estado «No requiere» no cambian.
- **Clasificación por datos** (`reglas_vista_ejecutiva.clasificar_subgrupo`, sin lista de RBD): pesos = matrículas no anuladas por tipo de enseñanza del año y del anterior (`proyeccion_service._pesos_tipos`, solo para colegios con `requiere_proceso=False`; los tipos que solo están en la oferta del año pesan 0). Orden: sin tipos → otros; solo parvularia (10) → VTF; más de la mitad en 212 a 218 → especial; más de la mitad en adultos (165, 167, 363, 463, 563, 663) → adultos; el resto → otros.
- **Cifras de los subgrupos = todos los niveles** (`todos_los_niveles`): matriculados = `matriculados` del monitoreo (incluye especial y adultos); como la proyección solo cubre parvularia, básica y media, lo matriculado fuera de ella se suma también a proyectados (así una escuela especial muestra su matrícula real y el avance no pasa de 100 %). Por confirmar ya cuenta todos los niveles. El grupo SAE sigue con parvularia, básica y media (`matriculados_proyeccion`).
- **Total SLEP** = SAE + suma de subgrupos (`totales_por_grupo`: `sae`, `subgrupos`, `no_requiere` = suma de subgrupos, `total_slep`, `equivalente_panel`). Ya NO coincide con el cuadro Proyección del Panel (que no incluye especial ni adultos): el icono «i» del Total, el PDF y el informe UATP lo explican y muestran la cifra del Panel (`equivalente_panel`, `nota_panel`).
- Superficies: `TotalesSlep.tsx` (una tarjeta por subgrupo), PDF y informe semanal (`bloques_totales`), Excel del monitoreo (una fila por grupo con establecimientos) y `produccion/36_foto_diaria.py` (desglose en memoria). La tabla de la foto diaria no cambia: sigue guardando `matriculados_proyeccion`, así que la curva es base Panel.
- Verificado solo lectura (2027, datos en vivo): SAE 49 est. 13.374 proy. / 601 mat.; VTF 11 est. (33425, 33427, 33428, 33431, 33433 a 33437, 33441, 33442) 585 / 0 / 585 por confirmar; especial 4 est. (1508, 1509, 1510, 14300) 38 / 38 (1510 muestra 38); adultos 2 est. (1507, 12146) 0 / 0; total 66 est. 13.997 / 639; equivalente Panel 13.962 / 604. Sin migración.

## Panel: caja «Matrícula del establecimiento» para colegios sin SAE (rama `panel-colegios-sin-sae`, v1.2.0-beta.8)
- **Problema**: con un solo colegio que no participa del SAE (`requiere_proceso=False`: especiales, adultos, jardines VTF) la caja «Proyección» contaba solo parvularia, básica y media (RBD 1510: 4 de 61) y decía «Sin datos» aunque hubiera oferta de educación especial.
- **Regla**: `proyeccion_service.cuadro_colegio` usa `_no_requiere_proceso` (mismo `rpa.requiere_proceso` que el monitoreo y la Vista ejecutiva). Si no requiere proceso devuelve `modo: "establecimiento"` (`cuadro_establecimiento_cur`, `reglas_cuadro_proyeccion.armar_cuadro_establecimiento`): matriculados, por confirmar y pendientes de firma de TODOS los niveles (mismas definiciones y alumnos distintos que `_resumen_proceso_por_colegio`), capacidad y vacantes desde `oferta_educativa` de cualquier tipo, % ocupación y una fila por curso. Sin proyectados, avance ni nuevos SAE. Una matrícula cuyo curso no está en la oferta va en la fila «Sin curso en la estructura». El filtro de nivel no aplica a esta caja.
- «Sin datos: aún no registra la estructura» solo sale si el colegio no tiene filas de oferta del año (`sin_datos.estructura`). Colegios con SAE y la vista de todos los colegios no cambian. Front: `CuadroEstablecimiento.tsx` (con «i» en cada cifra).
- Verificado solo lectura (2027, RBD 1510): matriculados 61, por confirmar 0, pendientes 0, capacidad 120, vacantes 59, ocupación 50,8 %, 8 cursos; coincide con el monitoreo (61 / 0 / 0).
## Filtros Matriculados / Faltan por renovar / Pendientes de firma y Excel de pendientes (rama `filtros-matriculados`)
- **Problema**: las pre-matrículas también tienen estado «Activa», así que «Solo Activas» no distingue quién está matriculado. Los colegios necesitan la lista de pendientes con teléfono del apoderado para llamarlos.
- **Filtros nuevos** de estado en Admisión Escolar (`reglas_listado_matricula.py`, reutiliza `reglas_panel_proceso`): *Matriculados (firmados)* = `SQL_MATRICULADO` del Panel; *Faltan por renovar* = `SQL_POR_CONFIRMAR`; *Pendientes de firma* = `SQL_PENDIENTE`. Los tres exigen vigente (sin `fecha_retiro`, no Anulada/Retirado, no «No renueva» ni «Egresado»). Una firma recibida con estado «Pendiente Firma» cuenta como matriculada, igual que el Panel. Los filtros anteriores no cambian. `GET /matriculas/conteo-estados` muestra la cantidad junto a cada opción (respeta curso y alcance por curso).
- **Excel**: `GET /matriculas/pendientes-excel?anio=&establecimiento_id=&curso=` (hojas «Faltan por renovar», «Pendientes de firma», «Matriculados»; 12 columnas con teléfonos y correos; sin salud ni datos de retiro). Botón «Descargar pendientes (Excel)» en el menú Exportar. Permiso `roles.puede_descargar_pendientes` (Director/a, Matriculador, Profesor jefe, Visualizador_Colegio en su colegio; TI y Admisión SLEP con `establecimiento_id`); UATP, Visualizador_SLEP y Planificación_SLEP reciben 403. Perfiles acotados solo ven sus cursos. Cada descarga queda en `auditoria_exportacion` (tipo `pendientes_matricula`). Sin migraciones.
- Verificado solo lectura (RBD 1520, 2027): matriculados 289, pendientes de firma 26, faltan por renovar 213. Versión del frontend `1.2.0-beta.9`.
