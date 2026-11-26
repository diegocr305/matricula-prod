# ETL de consolidación SIGE + planilla + RGM

Paquete reutilizable para cruzar, por cuerpo de RUT, la **exportación SIGE**, la **planilla de matrícula
que llenan los colegios** y el **RGM**, medir la calidad del dato y proponer acciones.
**Versión actual: solo lectura.** No escribe en la base de datos.

## Uso (desde `backend/`)
```
python -m etl.run --rbd 1520                     # un colegio
python -m etl.run --todos                        # todas las carpetas de csv pruebas/matricula_2026/
python -m etl.run --rbd 1520 --anio 2026 --sin-bd   # sin leer la BD: solo SIGE vs planilla
```
Entrada: `csv pruebas/matricula_<anio>/<rbd>/` con la nómina SIGE (`.xls`, que es HTML) y la planilla (`.xlsx`).
Si hay varios archivos de un tipo se usa el más reciente (y se avisa). Si falta uno, el pipeline sigue con el otro.
Salida: `etl/salida/<anio>/<rbd>/` (ignorada por git: contiene RUT y nombres reales)
- `informe.md` (semáforo, calidad de archivos, cruce, calidad de datos, acciones)
- `resumen.json`, `calidad_campos.csv`, `plan_acciones.csv`, `categorias/*.csv`
- con `--todos`: `etl/salida/<anio>/resumen_global.csv`

## Etapas (un módulo cada una)
| Etapa | Módulo | Qué hace |
|---|---|---|
| Extraer + transformar | `extraer_planilla.py`, `extraer_sige.py`, `extraer_rgm.py` | Leen cada fuente y la dejan en un formato canónico |
| Analizar | `consolidar.py` (`clasificar`, `medir_calidad`) | Cruza y clasifica diferencias; mide completitud hoy vs consolidada |
| Plan | `consolidar.py` (`construir_plan`) | Propone acciones con fuente y confianza (no aplica nada) |
| Informe | `informe.py` | Escribe resultados |
| Cargar | *(pendiente)* | Aplicará un plan aprobado en una transacción, con respaldo y auditoría |

Utilidades: `rut.py` (RUN/IPE, DV), `textos.py` (fechas, cursos, relleno), `columnas.py` (resolución por
encabezado), `config.py` (alias de columnas y reglas).

## Tolerancia a planillas modificadas
La planilla se lee **sin asumir hoja, fila de encabezado ni posición de columnas**: busca la hoja y la fila
por contenido, resuelve cada campo por alias de encabezado, y si falta el encabezado del RUT lo busca por el
contenido de las columnas. Ignora columnas extra/vacías/repetidas, filas vacías o de totales y celdas
corruptas. El DV no se necesita (se valida si viene). Nunca lanza excepción por el contenido: el informe dice
qué se reconoció, cómo y qué faltó. Una planilla es utilizable si tiene RUT y (nombres o curso).
Los cursos se comparan de forma equivalente (`7° básico A` = `SEPTIMO` = `7º Básico a`); la letra solo se
compara si ambas fuentes la traen.
**Un colegio renombró una columna y no se reconoce:** agregar el alias en `config.py` (`CAMPOS_PLANILLA`).

## Reglas de consolidación (acordadas con el dueño)
- Identidad (nombres, apellidos, sexo, fecha de nacimiento): SIGE > planilla > RGM.
- Domicilio, contacto, apoderados, fecha de matrícula: planilla > RGM > SIGE.
- Curso: SIGE; si la planilla difiere, revisión humana (nunca se aplica solo).
- Retiro: se aplica solo si SIGE y planilla coinciden; con una sola fuente queda pendiente.
- Un dato vacío o de relleno (`2000-01-01`, `Sin registro`, `No Informado`) nunca reemplaza uno existente.
- Alumnos que faltan en una fuente: se crean solo con fecha de nacimiento. Nada se borra; nadie se retira por
  no aparecer en una nómina. IPE en una fuente y RUN en otra (mismo nombre y fecha de nac.): se unifica, no se duplica.
- "Nº Matrícula" de la planilla es un contador de filas de la plantilla: no es el correlativo. "Sede" no es confiable.

## Pruebas
`python -m pytest tests/test_etl_*.py` (datos ficticios, sin BD). Incluyen planillas con columnas borradas,
reordenadas, renombradas, sin fila de bandas, con otra hoja, con filas de totales y archivos dañados.

## Reglas de datos acordadas (nov 2026)
- **Retiro en SIGE:** Fecha Retiro = 1900-01-01 significa NO retirado; cualquier fecha real (2026) = retirado. Se verificó contra la pantalla de SIGE del 1520 (605 vigentes / 77 retirados, igual por tipo de enseñanza).
- **Fecha de nacimiento provisoria:** un alumno nuevo sin fecha en ninguna fuente se crea con `1900-01-01` (acción `CREAR_ALUMNO_FECHA_PENDIENTE`). La constante vive en `backend/reglas_estudiante.py` (`FECHA_NACIMIENTO_PENDIENTE`) y cuenta como dato faltante: si una fuente la trae después, el plan propone `COMPLETAR`.
- **Varios archivos SIGE por colegio:** se combinan; de un archivo viejo solo se toman los tipos de enseñanza que ninguno más nuevo cubre.


## Carga a la base (módulo TI) — `python -m etl.cargar`
Diseño y decisiones: `.kiro/steering/19-modulo-carga-sige.md`. SIGE manda (alumno, curso, retiro); la planilla solo llena
campos vacíos de la ficha (domicilio, correo, apoderados, salud). El 1520 está protegido (`plan_carga.PROTEGIDOS`).
```
python -m etl.cargar --rbd 14678            # SIMULACIÓN: ejecuta todo en una transacción y la deshace
python -m etl.cargar --rbd 14678 --apply    # aplica
python -m etl.cargar --todos --apply        # cada colegio en su propia transacción
python -m etl.cargar --revertir 12 --apply  # deshace la carga 12
python -m etl.purgar_crudo --apply          # borra el dato crudo vencido (año + 1)
```
Auditoría: `sige_carga` (una fila por carga) y `sige_carga_cambio` (antes/después de cada cambio; un trigger impide
modificarla o borrarla). Cada UPDATE solo se aplica si la fila sigue con los valores `antes` (si alguien la editó en la
app mientras tanto, se omite y se informa). La reversa restaura lo que nadie cambió después; los alumnos y apoderados
creados se conservan y las matrículas creadas pasan a `Anulada`.
Resultados: `etl/salida/<anio>/<rbd>/lista_revisar.csv` (solo planilla, solo RGM, apoderado distinto, domicilio distinto,
retiros protegidos, reactivaciones, identidad distinta...).
Estructura: `plan_carga.py` (lógica pura), `cargar.py` (SQL, registro, reversa), `ficha.py` (limpieza), `crudo.py`.
Planillas con datos corridos respecto del encabezado (bloque apoderado) se realinean por el contenido.
