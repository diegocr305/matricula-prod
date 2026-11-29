# Hallazgos de la normativa EDE (leída de los documentos originales)

Fuentes en esta carpeta: `REX_3355_Estandar_Datos_Educacion.txt` (Res. Ex. 3.355/2020) y
`REX_917.txt` (Res. Ex. 917/2021, texto refundido). La Circular 30 (Res. Ex. 0030/2021) del
Descargas es un PDF escaneado sin texto: falta transcribir el punto 5.1 (correlativo).

## Confirmado en el texto
1. El estándar se basa en **CEDS versión 7.1** (publicado en ceds.ed.gov). Usar solo
   `CEDS-V7_1-with-Extend` y `NDS-Reference-v7_1`. CEDS-V13, template v14 y Connecticut son
   ejemplos de otras versiones: sirven de referencia, no de modelo a implementar.
2. La Res. 917 solo cambia el nombre "Encargado" por "Secretario Técnico del Estándar" y fija
   el texto refundido. El contenido técnico es el de la 3.355.
3. Versión inicial del estándar: cubre el **registro de matrícula electrónico** y el **libro de
   clases digital**.
4. Registro mínimo de matrícula (5.2.1): correlativo; RUN o IPE; nombres y apellidos paterno y
   materno; sexo; fecha de nacimiento; nivel; curso; local escolar (principal o anexo);
   fecha de matrícula; domicilio del alumno; identificación completa de padres, madres,
   apoderados o tutores; contacto (domicilio, teléfono, correo); en retiro, fecha y motivo.
5. Libro de clases (5.2.2.1) incluye "número de lista" y "número del registro de matrícula":
   el correlativo debe ser estable y referenciable durante todo el año.
6. El estándar NO define el formato del correlativo.
7. Protocolo de traspaso (5.1): bajar la **estructura de BD oficial vacía** desde
   ede.mineduc.cl, poblarla, cifrarla con una clave simétrica aleatoria de 50+ caracteres, cifrar
   esa clave con el certificado público del requirente (PKCS1_OAEP), validar integridad, y
   entregar un ZIP con: BD cifrada, archivo de clave cifrado y log de validación sin cifrar.

## Consecuencia de diseño
La entrega al Mineduc es una BD con la estructura oficial (tablas CEDS NDS). Por eso el modelo
en inglés de esta carpeta no es un modelo propio: es el destino. El RGM (español, schema
`matriculas`) se queda como está y se proyecta hacia el modelo EDE mediante vistas/exportador.

## Res. Ex. 0030/2021 (texto de la Circular), punto 5 — leído del documento
- 5.1 Correlativo: "para cada nivel y modalidad de enseñanza, el registro deberá comenzar desde
  el número 1 en adelante" hasta completar los matriculados de ese subgrupo. Cronológico: por
  fecha de matrícula, independiente del curso. Continuo: no exigible en registros digitales.
  => Regla: UNIQUE y secuencia por (establecimiento, año, nivel+modalidad). NO por curso.
- 5.1 La matrícula efectiva (matriculados - bajas) debe ser igual a la suma de inscritos en los
  libros de clases por nivel y modalidad. Debe coincidir con SIGE.
- 5.1 Toda creación/modificación/eliminación debe quedar registrada con el usuario identificado.
- 5.2 Contenido mínimo + columna de observaciones (cambio de apoderado, curso o nombre social).
  Educación de adultos: no es obligatorio registrar padres/apoderados.
- 5.3 Altas: certificado de promoción y certificado de traslado/baja. Alta en el nuevo
  establecimiento, baja en el de origen.
- 5.4 Bajas: fecha, motivo y aquiescencia del apoderado (firma, declaración jurada simple
  escaneada o verificador de identidad). Entregar Certificado de Baja de Matrícula sin condicionarlo a pago.
- 5.5 Excedentes: n° y fecha de la resolución; no se reemplaza sin nueva resolución.
- 5.6 Intercambio, 5.7 Práctica (si es en jornada escolar: solo observación, sin nuevo ingreso;
  si es tras egresar: matrícula nueva con condición "en práctica"), 5.8 Migrantes (IPE +
  documento del país de origen; matrícula provisoria -> definitiva con n° de convalidación).
- 6 El libro de clases digital solo es válido si el registro de matrícula es digital. Debe ser
  exportable y trazable. Vigencia de registros digitales: desde el año escolar 2022.
- Nota: la 0030 es la Resolución que aprueba la Circular; el texto de la Circular está en su
  resuelvo 1°.

## Medición en la base (matriculas.matricula, solo lectura)
- Índice actual `matricula_folio_unico_por_curso`: (establecimiento, año, cod_tipo_ensenanza,
  curso, numero_correlativo). La secuencia es por curso, la norma pide por nivel y modalidad.
- Con la regla de la norma, casi todas las filas quedan en grupos duplicados:
  2022 19.932 de 20.693; 2023 18.799 de 19.454; 2024 17.768 de 18.359; 2025 17.826 de 18.397;
  2026 14.477 de 14.848.
- `cod_tipo_ensenanza` usa códigos SIGE (10, 110, 165, 167, 212-218, 310, 363, 410, 463, 510,
  563, 610, 663, 810) y 3 filas con NULL. Hace falta una tabla de equivalencia código SIGE ->
  nivel/modalidad EDE (8 niveles).
- 13.359 matrículas con fecha_retiro y sin motivo_retiro (la norma exige ambos; regla fn2CA).
- No hay excedentes ni alumnos en práctica registrados (columnas existen).

## Pendiente
- Bajar de ede.mineduc.cl la estructura oficial de BD y el script Python de validación.