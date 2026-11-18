"""Pipeline ETL de consolidación SIGE + planilla del colegio + RGM.

Etapas (ver etl/README.md):
    extraer    -> lee SIGE (.xls-HTML), planilla (.xlsx) y RGM (BD, solo lectura)
    transformar-> deja cada alumno en un formato canónico (RUT, curso, fechas, retiros)
    analizar   -> cruza las fuentes por cuerpo de RUT, clasifica diferencias y mide calidad
    plan       -> propone acciones (completar, normalizar, revisar, crear, retirar)
    cargar     -> (pendiente) aplica un plan aprobado en una transacción

Esta versión es de SOLO LECTURA: no escribe en la base de datos.
"""
