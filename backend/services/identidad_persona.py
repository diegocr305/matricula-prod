"""Protección de la identidad de una persona (apoderado, suplente, padre o madre).

Problema que resuelve (caso "Diego Amones"): al crear o editar un estudiante con el RUN
de un apoderado que YA existía, el sistema pisaba su nombre con lo que tipeó el
funcionario. Si el RUN estaba mal digitado, se renombraba a otra persona real, y esa
persona puede ser apoderado de otros estudiantes (hermanos).

Reglas:
- El nombre de una persona existente NO se sobrescribe desde el flujo de otro estudiante.
  Solo se completa si estaba vacío o era un texto de relleno ("Apoderado", "Titular", ...).
- Si el nombre tipeado no se parece al ya registrado para ese RUN, se responde 409 con
  el nombre registrado, para que el funcionario revise el RUN.
- Cambiar el RUN de la persona vinculada no renombra la fila compartida: si otro
  estudiante la usa, se crea una persona nueva.
"""
import re
import unicodedata

from fastapi import HTTPException

from services.utils import normalizar_rut

# Valores de relleno que el sistema guardó cuando no había dato real.
RELLENOS = {"", "apoderado", "titular", "suplente", "pendiente", "sin registro", "sin registrar",
            "no informado", "sin informacion", "sin datos"}


def _norm(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z]+", t))


def es_relleno(texto) -> bool:
    return _norm(texto) in RELLENOS


def nombres_compatibles(guardado: tuple, nuevo: tuple) -> bool:
    """guardado/nuevo = (nombres, apellido_paterno, apellido_materno).

    Compatible si falta información para comparar, si el apellido paterno coincide,
    o si comparten al menos dos palabras (tolera tildes, mayúsculas, segundo nombre
    omitido y apellidos invertidos)."""
    g_nom, g_pat = _norm(guardado[0]), _norm(guardado[1])
    n_nom, n_pat = _norm(nuevo[0]), _norm(nuevo[1])
    if es_relleno(g_nom) and es_relleno(g_pat):
        return True
    if (es_relleno(n_nom) or not n_nom) and (es_relleno(n_pat) or not n_pat):
        return True
    if g_pat and n_pat and not es_relleno(g_pat) and g_pat == n_pat:
        return True
    tok_g = set(" ".join(_norm(x) for x in guardado).split()) - RELLENOS
    tok_n = set(" ".join(_norm(x) for x in nuevo).split()) - RELLENOS
    return len(tok_g & tok_n) >= 2


def verificar_identidad(cur, id_persona, nombres, apellido_paterno, apellido_materno, etiqueta: str):
    """409 si el nombre tipeado no corresponde a la persona registrada con ese RUN."""
    cur.execute("SELECT rut_pasaporte, nombres, apellido_paterno, apellido_materno "
                "FROM matriculas.apoderado WHERE id_apoderado = %s", (id_persona,))
    fila = cur.fetchone()
    if not fila:
        return
    guardado = (fila[1], fila[2], fila[3])
    if not nombres_compatibles(guardado, (nombres, apellido_paterno, apellido_materno)):
        registrado = " ".join(x for x in guardado if x and not es_relleno(x)).strip()
        raise HTTPException(
            status_code=409,
            detail=(f"El RUN {fila[0]} {etiqueta} ya está registrado a nombre de "
                    f"'{registrado}'. Revise el RUN. Si es la misma persona, use el nombre registrado; "
                    f"si el nombre registrado está mal, corríjalo desde la ficha de esa persona."),
        )


def sql_completar_identidad() -> str:
    """Fragmento SET que solo completa el nombre si el guardado está vacío o es relleno.
    Recibe 3 parámetros: nombres, apellido_paterno, apellido_materno."""
    def campo(col):
        return (f"{col} = CASE WHEN COALESCE(TRIM({col}), '') = '' "
                f"OR LOWER(TRIM({col})) IN ('apoderado','titular','suplente','pendiente','sin registro','sin registrar','no informado') "
                f"THEN COALESCE(NULLIF(%s, ''), {col}) ELSE {col} END")
    return ", ".join(campo(c) for c in ("nombres", "apellido_paterno", "apellido_materno"))


def persona_compartida(cur, id_persona, id_estudiante) -> bool:
    """True si la persona está vinculada a OTRO estudiante (como titular, suplente, padre o madre)."""
    cur.execute("""SELECT 1 FROM matriculas.estudiante
                   WHERE id_estudiante <> %s
                     AND %s IN (id_apoderado_principal, id_apoderado_suplente, id_padre, id_madre)
                   LIMIT 1""", (id_estudiante, id_persona))
    return cur.fetchone() is not None


def mismo_rut(cur, id_persona, rut_nuevo) -> bool:
    """True si la fila ya tiene ese RUN (comparando normalizado) o tiene un RUN de relleno (PEND-...)."""
    cur.execute("SELECT rut_pasaporte FROM matriculas.apoderado WHERE id_apoderado = %s", (id_persona,))
    fila = cur.fetchone()
    if not fila:
        return False
    actual = fila[0] or ""
    return not actual.strip() or actual.upper().startswith("PEND-") or normalizar_rut(actual) == normalizar_rut(rut_nuevo)
