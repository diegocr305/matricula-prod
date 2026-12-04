# reglas_alerta_otro_colegio.py
"""Reglas puras de la alerta al colegio de ORIGEN cuando otro colegio matricula a un alumno con matrícula vigente
del mismo año (steering 26). No toca la BD ni anula nada."""

ESTADOS_VIGENTES = ("Activa", "Pendiente Retiro", "Pendiente Firma")
ESTADO_ABIERTA = "abierta"
ESTADO_INFORMATIVA = "informativa"
ESTADO_RESUELTA = "resuelta"
ESTADOS_ALERTA = (ESTADO_ABIERTA, ESTADO_INFORMATIVA, ESTADO_RESUELTA)

# Posiciones de la consulta matriculas_previas de crear_nueva_matricula_db.
_I_ID, _I_ANIO, _I_ESTADO, _I_ID_EST = 0, 4, 5, 6


def detectar_origenes(matriculas_previas, anio, id_est_destino) -> list:
    """Filas previas vigentes del mismo año en un establecimiento distinto al de destino."""
    salida = []
    for mp in matriculas_previas or []:
        if mp[_I_ANIO] == anio and mp[_I_ESTADO] in ESTADOS_VIGENTES and mp[_I_ID_EST] != id_est_destino:
            salida.append(mp)
    return salida


def estado_inicial(origen_ya_cerrado_por_traslado: bool) -> str:
    """'informativa' si el sistema ya cerró el origen por traslado; 'abierta' si sigue vigente."""
    return ESTADO_INFORMATIVA if origen_ya_cerrado_por_traslado else ESTADO_ABIERTA
