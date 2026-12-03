"""Validacion de servidor del alcance (todo el colegio / un curso) y fechas de modificaciones y suspensiones."""
from fastapi import HTTPException

import reglas_alcance_calendario as reglas
from services.modulo_academico import existe_tabla


def validar_y_normalizar(cur, id_establecimiento: int, datos: dict, campos_fecha: tuple = ("fecha",)) -> tuple:
    """Valida anio, fechas y alcance de `datos`. Devuelve (tipo, grado, letra) normalizados. Lanza 422 en espanol.
    Si el alcance indica un curso, debe existir en la tabla `curso` de ese colegio y anio (cuando la tabla existe)."""
    try:
        anio = reglas.validar_anio(datos.get("anio"))
        for campo in campos_fecha:
            reglas.validar_fecha_en_anio(datos[campo], anio, "El dia indicado")
        for campo, nombre in (("rex_fecha", "La fecha de la REX"), ("oficio_fecha", "La fecha del oficio")):
            reglas.validar_fecha_documento(datos.get(campo), nombre)
        tipo, grado, letra = reglas.validar_alcance(datos.get("cod_tipo_ensenanza"), datos.get("cod_grado"), datos.get("letra"))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if tipo is not None and existe_tabla(cur, "curso"):
        sql = ("SELECT 1 FROM matriculas.curso WHERE id_establecimiento = %s AND anio = %s AND cod_tipo_ensenanza = %s")
        params = [id_establecimiento, anio, tipo]
        if grado is not None:
            sql += " AND cod_grado = %s"
            params.append(grado)
        if letra is not None:
            sql += " AND COALESCE(letra, '') = %s"
            params.append(letra)
        cur.execute(sql + " LIMIT 1", tuple(params))
        if not cur.fetchone():
            raise HTTPException(
                status_code=422,
                detail="El curso indicado no existe en este colegio para el anio " + str(anio) + ". Elija un curso de la lista.",
            )
    return tipo, grado, letra
