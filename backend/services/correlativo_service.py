"""Correlativo del Registro de Matrícula (Res. Ex. 0030/2021, punto 5.1).

Desde ANIO_INICIO_CORRELATIVO_EDE el correlativo es por (establecimiento, año, nivel EDE 01-08):
parte en 1, es único y se asigna en orden cronológico (al formalizar la matrícula), sin importar
el curso. Lo entrega un contador atómico (tabla matriculas.correlativo_contador), así dos
funcionarios a la vez nunca obtienen el mismo número. Un cambio de curso dentro del mismo nivel
EDE conserva el número; si cambia de nivel EDE, recibe el siguiente del nivel nuevo.

Años anteriores (2022-2026): se mantiene la numeración histórica por curso (no se renumera).
"""
from catalogo_ensenanza import nivel_ede

ANIO_INICIO_CORRELATIVO_EDE = 2027


def usa_correlativo_ede(anio) -> bool:
    try:
        return int(anio) >= ANIO_INICIO_CORRELATIVO_EDE
    except (TypeError, ValueError):
        return False


def siguiente_correlativo_ede(cur, id_establecimiento, anio, cod_tipo_ensenanza) -> int:
    """Siguiente número del nivel EDE (atómico, dentro de la transacción del llamador)."""
    nivel = nivel_ede(cod_tipo_ensenanza) or "00"
    cur.execute("""
        INSERT INTO matriculas.correlativo_contador (id_establecimiento, anio_escolar, nivel_ede, ultimo)
        VALUES (%s, %s, %s, 1)
        ON CONFLICT (id_establecimiento, anio_escolar, nivel_ede)
        DO UPDATE SET ultimo = matriculas.correlativo_contador.ultimo + 1
        RETURNING ultimo
    """, (id_establecimiento, int(anio), nivel))
    return cur.fetchone()[0]


def correlativo_tras_cambio_curso(cur, id_establecimiento, anio, cod_antes, cod_nuevo, actual):
    """Correlativo EDE tras un cambio de curso: se conserva si el nivel EDE no cambia."""
    if actual and nivel_ede(cod_antes) == nivel_ede(cod_nuevo):
        return actual
    return siguiente_correlativo_ede(cur, id_establecimiento, anio, cod_nuevo)
