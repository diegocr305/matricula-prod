# Caso borde: apoderado SIN Clave Única (firma manual / papel)

Estado: **IMPLEMENTADO** en la rama `firma-manual-anio` (Opción A + C liviano; ver «Implementación» al final). La migración
`apply_firma_manual_migration.py` **NO está aplicada**. El análisis original queda abajo como contexto.

## El problema
El flujo de renovación 2027 (piloto) asume que el apoderado firma en **SIMPLE con Clave
Única**. Pero no todos la tienen: adultos mayores, apoderados extranjeros recién llegados,
personas sin acceso digital o sin celular. Sin una alternativa, esos alumnos **no podrían
completar su renovación** y quedarían atascados en `estado_renovacion = 'Por renovar'`.

La necesidad concreta (según el dueño): las escuelas tendrán **fichas impresas** para
autorizar los documentos (religión, acta de compromiso, autorización de entrevistas, uso de
imágenes). El apoderado firma en papel, y el funcionario debe **adjuntar el documento
escaneado manualmente** al sistema para dejar la matrícula como válida/firmada.

## Lo que YA existe y se puede reutilizar
- Columna `matricula.metodo_firma` (VARCHAR 30): hoy se usa `'clave_unica_simple'` para la
  firma digital. Se puede agregar un valor `'manual_papel'` para este caso.
- Columna `matricula.estado_renovacion`: `Por renovar` | `Pendiente firma` | `Firmada` |
  `No renueva` | `Egresado` (CHECK en `apply_renovacion_migration.py`).
- Patrón de **subida de archivos** ya probado en el sistema:
  - `POST /matriculas/{id}/documento-resolucion` (sobrecupo) y
    `POST /estudiante/{rut}/documento-tutor`, ambos usan `services/storage_service.py`
    (guardado local o S3 según `STORAGE_PROVIDER`) con `validar_tamano_archivo` (máx 5 MB).
  - Columnas `matricula.ruta_documento_resolucion` y `apoderado.ruta_documento_tutor` son el
    precedente de "ruta a un archivo adjunto".
- La pantalla `ConfirmarRenovacion.tsx` ya recolecta las respuestas del apoderado (religión,
  acta, entrevista, imágenes) y actualiza datos de estudiante/apoderado.

## Alternativas propuestas (de menor a mayor esfuerzo)

### Opción A — Adjuntar ficha firmada en papel (RECOMENDADA)
Reutiliza el patrón de documento adjunto ya existente.
1. En la pantalla de confirmación, ofrecer al funcionario dos caminos:
   **"Firma digital (Clave Única)"** → flujo actual con QR/SIMPLE.
   **"Firma manual (papel)"** → para quien no tiene Clave Única.
2. En el camino manual: el funcionario descarga/imprime la ficha de autorización (se puede
   reutilizar el PDF que ya genera `pdf_service`), el apoderado la firma físicamente, y el
   funcionario **sube el escaneo** (PDF/JPG).
3. Backend: nueva columna `matricula.ruta_documento_firma_manual` (VARCHAR 500) + endpoint
   `POST /matriculas/{id}/documento-firma-manual` (idéntico patrón a documento-resolucion,
   usando storage_service). Al subir con éxito:
   - `estado_renovacion = 'Firmada'`, `metodo_firma = 'manual_papel'`.
   - Guardar las respuestas (religión/acta/entrevista/imágenes) que el funcionario capturó
     del papel en las columnas ya existentes.
4. Migración idempotente `apply_*.py` para la columna nueva (patrón del proyecto).
- **Ventaja:** mínimo desarrollo, reutiliza storage + estados existentes, queda respaldo
  legal escaneado. **Costo:** el funcionario tipea las opciones del papel a mano.

### Opción B — Registrar firma manual SIN adjunto (solo declaración del funcionario)
El funcionario declara "firmado en papel, documento archivado en el establecimiento" y marca
la matrícula como `Firmada` con `metodo_firma='manual_papel'`, sin subir archivo.
- **Ventaja:** más rápido para el funcionario. **Riesgo:** no queda respaldo digital; el
  papel vive solo en el colegio (auditoría más débil). Aceptable si legal lo permite.

### Opción C — Nuevo estado intermedio "Firma manual pendiente de carga"
Agregar a `estado_renovacion` un valor extra (ej. `'Firma manual'`) para distinguir en el
panel las que se firmaron en papel de las digitales. Combina con A o B.
- **Ventaja:** trazabilidad clara (cuántas digitales vs papel). **Costo:** ampliar el CHECK
  y los badges del frontend.

## Decisiones abiertas (para el dueño)
1. ¿Se exige adjuntar el escaneo (Opción A) o basta la declaración del funcionario (B)?
2. ¿La ficha en papel la genera el sistema (reusar PDF de `pdf_service`) o el colegio usa su
   propio formato impreso?
3. ¿Se necesita distinguir en reportes "firma digital" vs "firma manual"? (define si se hace
   la Opción C).
4. Validez legal: confirmar con el área jurídica del SLEP si una firma en papel escaneada
   tiene la misma validez que la Clave Única para estos documentos. Esto **manda** sobre la
   decisión técnica.
5. ¿Quién puede usar el camino manual? (sugerido: solo rol Colegio con el apoderado presente,
   nunca a distancia, para evitar abuso).

## Recomendación resumida
Ir por **Opción A + un valor de estado propio (C liviano)**: subir el escaneo de la ficha
firmada, marcar `metodo_firma='manual_papel'` y `estado_renovacion='Firmada'`, con badge
diferenciado en la grilla. Reutiliza todo lo existente y deja respaldo auditable. Confirmar
antes el punto 4 (validez legal), que es el que realmente habilita esta vía.

## Implementación (dic 2026, rama `firma-manual-anio`)
Pedido del dueño: cuando la Clave Única se bloquea, SIMPLE cae o el apoderado no tiene Clave Única, el funcionario registra la firma en papel. Decisión: Opción A (escaneo obligatorio) + C liviano (badge «Firmada (papel)»).
- **Botón «Firma manual (papel)»**: menú de acciones de la fila en Admisión Escolar (`Matriculas.tsx`) y en `ModalExito` tras registrar una matrícula Digital. Visible si la matrícula espera firma: `estado` «Pendiente Firma», o `estado_renovacion` «Por renovar» / «Pendiente firma», y no está Firmada, Anulada ni cerrada (`reglas_firma_manual.validar_firmable`, espejo `firmaManualDisponible` en `utils/firmaManual.ts`).
- **Modal de dos pasos** (`ModalFirmaManual.tsx`): (1) «Descargar ficha para firmar» (`GET /matriculas/{id}/ficha-firma-manual`, PDF de `services/pdf_ficha_firma_manual.py` con encabezado institucional, RBD, datos del alumno y apoderado titular, 4 autorizaciones con casillas, líneas de firma, RUN y fecha); (2) «Registrar firma manual» (`POST /matriculas/{id}/firma-manual`, multipart): las 4 respuestas (religión: católica/evangélica/otra/no opta; Reglamento Interno y acta de compromiso; entrevistas; uso de imagen), la declaración del funcionario («el apoderado estuvo presente y firmó en mi presencia») y el escaneo obligatorio (PDF/JPG/PNG, máximo `MAX_FILE_SIZE_BYTES`, `storage_service`, clave `firmas_manuales/firma_mat_<id>_<hash>.<ext>`).
- **Efecto** (`services/firma_manual_service.registrar`, una transacción con `FOR UPDATE`): `metodo_firma='manual_papel'`, `estado_firma='Firmada'`, `estado_renovacion='Firmada'`, `opcion_religion`, `acepta_compromiso`, `autoriza_entrevista`, `autoriza_imagen`, `ruta_documento_firma_manual`, `firma_manual_por`, `firma_manual_en`, `id_usuario_ejecutor`. Si el `estado` era «Pendiente Firma» pasa a «Activa». También inserta una fila en `firma_matricula` (`simple_tramite_id` NULL, `metodo='manual_papel'`, `respuestas`) dentro de un SAVEPOINT: si falla, la firma igual queda en `matricula`.
- **Qué hace hoy la firma digital** (revisado en `supabase/functions/sync-matricula/index.ts`): solo escribe `estado_firma='Firmada'`, `estado_renovacion='Firmada'`, `metodo_firma`, las 4 respuestas y la fila de `firma_matricula`; **no cambia `estado`**. La firma manual replica eso y además pasa «Pendiente Firma» a «Activa» (decisión del brief: igual que una matrícula en papel creada directo como «Activa»). `estado_renovacion` se marca «Firmada» siempre, como la digital, porque el correo automático y los KPI dependen de ese valor.
- **Quién** (`roles.puede_registrar_firma_manual`, espejo `puedeRegistrarFirmaManual`): Director/a (Colegio), Matriculador, Docente_Jefe (solo cursos de su alcance), TI y Admision_SLEP (cualquier colegio). UATP y visualizadores: 403. Acceso con `verificar_acceso_matricula_db` y alcance por curso.
- **Errores**: 403 permisos/colegio ajeno/curso fuera de alcance; 404; 409 matrícula Firmada, Anulada, cerrada o que no espera firma; 413 archivo grande; 422 respuesta faltante o inválida, sin declaración, sin archivo o extensión no permitida; 503 sin migración nombrando `apply_firma_manual_migration.py`. Nunca 401. Si falla la BD tras guardar el escaneo, el archivo se borra.
- **Grilla**: badge «Firmada (papel)» (`metodo_firma='manual_papel'`) y «Ver escaneo de firma manual» (`GET /matriculas/{id}/firma-manual/escaneo`, autenticado, se transmite desde el servidor; no hay enlace público). «Emitir documento» queda habilitado igual que con la firma digital (Activa y sin renovación pendiente). El correo automático al quedar Firmada (steering 26) aplica también a la firma manual.
- **Si después llega una firma digital desde SIMPLE** para la misma matrícula: la Edge Function no se toca. Sobrescribe `metodo_firma` a `clave_unica_simple`, las 4 respuestas y el estado de firma, y agrega su propia fila a `firma_matricula`; la ruta del escaneo y `firma_manual_por/en` se conservan y la fila manual queda como respaldo. El badge pasa a «Firmada». No se rompe nada, pero la última firma gana en las 4 respuestas.
- **Migración** `apply_firma_manual_migration.py` (DRY-RUN por defecto, `--apply`; **NO aplicada**): `ALTER TABLE matricula ADD COLUMN IF NOT EXISTS ruta_documento_firma_manual varchar(500), firma_manual_por integer REFERENCES usuario, firma_manual_en timestamptz`. Orden: migración antes del restart del backend; luego `npm ci && npm run build`. Sin ella la grilla funciona (el flag del escaneo sale falso) y el POST responde 503.
- **Pendiente**: la ficha usa texto genérico de las 4 autorizaciones; si el colegio usa su propio formato impreso, el funcionario puede subir ese escaneo igual, pero las casillas deben coincidir con las 4 respuestas transcritas. Validez jurídica de la firma en papel escaneada: confirmar con el área jurídica del SLEP (decisión abierta 4 de arriba).

## Respaldos vs firma manual: reutilizar un respaldo ya adjunto (rama `firma-manual-respaldo`)
Problema real (RBD 1520, matrÃ­cula 102664): la directora subiÃ³ la ficha firmada en papel desde Â«Respaldos de la matrÃ­culaÂ» (tipo Â«Otro respaldoÂ»). Ese modal solo guarda un archivo (`documento_matricula`); no registra la firma, asÃ­ que la matrÃ­cula seguÃ­a Â«Pendiente firmaÂ» y no se podÃ­a emitir el comprobante.
- **Modal Respaldos** (`ModalRespaldos.tsx`): si la matrÃ­cula espera firma y el usuario puede registrarla (misma condiciÃ³n que el botÃ³n Â«Firma manual (papel)Â»: `puedeFirmaManual && firmaManualDisponible(mat)`), muestra arriba el aviso Â«Â¿Es la ficha de autorizaciones firmada en papel por el apoderado? RegÃ­strela como firma manual para que la matrÃ­cula quede FirmadaÂ» con el botÃ³n Â«Registrar firma manualÂ», que abre el mismo `ModalFirmaManual` (sin duplicar lÃ³gica) directo en el paso 2. El selector de tipo suma Â«Ficha de firma manual (papel)Â» (solo en ese caso): al elegirla no se sube nada y se ofrece ir al flujo de firma manual.
- **`POST /matriculas/{id}/firma-manual`**: ademÃ¡s de `archivo`, acepta `id_documento` (Form) de un `documento_matricula` de ESA matrÃ­cula y no anulado. Se referencia su `ruta` en `ruta_documento_firma_manual` (no se copia; el archivo no se borra si la firma falla). Exactamente una fuente: archivo y `id_documento` juntos, ninguno, o `id_documento` <= 0 son 422; documento de otra matrÃ­cula, inexistente o anulado es 422 (`firma_manual_service._ruta_respaldo`, `reglas_firma_manual.validar_fuente_escaneo`). Mismos permisos, validaciones, 409 y efectos de estado de siempre; las 4 respuestas y la declaraciÃ³n siguen obligatorias.
- **`ModalFirmaManual`**: en Â«Registrar firma manualÂ» lista los respaldos vigentes (`GET /respaldos/matriculas/{id}/documentos`) en Â«Usar un documento ya adjuntoÂ»; al elegir uno se oculta la subida de archivo. Prop nueva `pasoInicial`.
- **Por quÃ© podÃ­a no verse el botÃ³n**: la condiciÃ³n ya cubre `estado='Activa'` + `estado_renovacion='Pendiente firma'` + `estado_firma='Pendiente'` (probado en `test_firmable`). La causa mÃ¡s probable es que el servidor aÃºn no tenÃ­a desplegada la rama de la firma manual (commit add8fd6) o faltaba la migraciÃ³n. Se endureciÃ³ la comparaciÃ³n en ambos lados (espacios repetidos y mayÃºsculas: `_bajo` en `reglas_firma_manual.py` y `norm` en `utils/firmaManual.ts`). Una matrÃ­cula como la 102664, ya con el respaldo subido, se arregla abriendo Respaldos > Â«Registrar firma manualÂ» > Â«Usar un documento ya adjuntoÂ».

## Wizard «Manual (Papel)»: matrícula Activa sin ficha firmada (rama `firma-manual-wizard`, marcha blanca RBD 1520)
Caso real (matrícula 103098): el wizard con método «Manual (Papel)» guarda `estado='Activa'`, `metodo_firma='Manual'`, `estado_firma='Pendiente'`, `estado_renovacion` NULL y sin escaneo. Antes no cumplía «espera firma», así que la grilla no mostraba «Firma manual (papel)» y la ficha nunca se registraba.
- **Estado de guardado sin cambios** (sigue 'Activa'; no se toca `reglas_oferta`: cuenta como matriculada igual que antes).
- **Regla**: `reglas_firma_manual.esta_pendiente_de_firma/validar_firmable` aceptan un 4.º parámetro `metodo_firma`; si empieza con «manual» (Manual, manual (papel), etc.) y no está Firmada, es firmable. Firmada, Anulada y estados cerrados siguen 409. Espejo en `firmaManualDisponible` (`utils/firmaManual.ts`).
- **Grilla**: badge «Falta ficha firmada (papel)» (`faltaFichaFirmadaPapel`) y botón «Firma manual (papel)».
- **Wizard**: `ModalExito` con método Manual muestra el aviso, «Descargar ficha para firmar» y «Registrar firma manual» (abre `ModalFirmaManual`), además del set de documentos.
- **Script** `backend/produccion/28_firmas_manuales_sin_ficha.py [--anio 2027]`: solo lectura (READ ONLY), cuenta por RBD e id_matricula las que siguen sin ficha. NO ejecutado contra la BD.
