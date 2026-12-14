"""Reglas PURAS (sin BD) del cuadro «Proyeccion {anio}» del Panel de Control (steering 28).
Dos porcentajes distintos, siempre juntos:
- % avance   = matriculados / proyectados   (avance del proceso: cuanto de lo esperado ya se matriculo).
- % ocupacion = matriculados / capacidad     (ocupacion de las salas: cuanto de la capacidad autorizada esta usada).
Proyectados = continuidad + nuevos SAE que aun no tienen matricula (sin «se va», sin doble conteo).
Un dato que no se puede calcular (sin estructura, sin lista SAE, sin proyectados) es None, nunca 0: la pantalla dice «sin datos»."""
from typing import Optional
import reglas_promocion as rp

NIVELES_ORDEN = {rp.NIVEL_PARVULARIA: 0, rp.NIVEL_BASICA: 1, rp.NIVEL_MEDIA: 2}
SAE_CARGADA, SAE_NO_APLICA, SAE_PENDIENTE = "cargada", "no_aplica", "pendiente"
MODO_ESTABLECIMIENTO = "establecimiento"
_SUMAS = ("capacidad", "proyectados", "matriculados", "por_confirmar", "pendientes_firma", "nuevos_pendientes", "mat_en_capacidad")


def pct(numerador: int, denominador: int) -> Optional[float]:
    """Porcentaje con un decimal; None si el denominador es 0 o falta (no hay base para calcularlo)."""
    return round(100.0 * numerador / denominador, 1) if denominador and denominador > 0 else None


def orden_nivel(nombre: str) -> tuple:
    return (NIVELES_ORDEN.get(nombre, 99), nombre)


def fila_nivel(nivel: str, *, capacidad=0, proyectados=0, matriculados=0, por_confirmar=0, pendientes_firma=0,
               nuevos_pendientes=0, mat_en_capacidad=None) -> dict:
    """Fila de un nivel con sus acumulados. mat_en_capacidad = matriculados de los cursos/colegios que SI tienen capacidad
    registrada (base de los vacantes y de la ocupacion); por defecto, todos si la fila tiene capacidad."""
    capacidad = int(capacidad or 0)
    matriculados = int(matriculados or 0)
    if mat_en_capacidad is None:
        mat_en_capacidad = matriculados if capacidad > 0 else 0
    return {"nivel": nivel, "capacidad": capacidad, "proyectados": int(proyectados or 0), "matriculados": matriculados,
            "por_confirmar": int(por_confirmar or 0), "pendientes_firma": int(pendientes_firma or 0),
            "nuevos_pendientes": int(nuevos_pendientes or 0), "mat_en_capacidad": int(mat_en_capacidad)}


def _terminar(f: dict) -> dict:
    """Agrega vacantes y porcentajes (None = sin datos) y quita el campo interno."""
    cap = f["capacidad"]
    out = {k: v for k, v in f.items() if k != "mat_en_capacidad"}
    out["vacantes"] = cap - f["mat_en_capacidad"] if cap > 0 else None
    out["pct_avance"] = pct(f["matriculados"], f["proyectados"])
    out["pct_ocupacion"] = pct(f["mat_en_capacidad"], cap)
    return out


def sumar_filas(filas: list, nivel: str = "Total") -> dict:
    return fila_nivel(nivel, **{k: sum(f[k] for f in filas) for k in _SUMAS})


def armar_cuadro(filas_por_grado: list, *, sae_estado: str, sae_aplicable: bool, tiene_estructura: bool) -> dict:
    """filas_por_grado: filas de fila_nivel (una por grado o grupo de grados; se juntan por nivel).
    sae_estado: cargada | no_aplica | pendiente. Devuelve totales, desglose por nivel ordenado y el detalle de lo que falta."""
    por_nivel = {}
    for f in filas_por_grado:
        por_nivel.setdefault(f["nivel"], []).append(f)
    niveles = [sumar_filas(fs, n) for n, fs in sorted(por_nivel.items(), key=lambda kv: orden_nivel(kv[0]))]
    total = sumar_filas(niveles)
    sae_sin_lista = bool(sae_aplicable and sae_estado == SAE_PENDIENTE)
    cuadro = {
        "totales": _terminar(total), "por_nivel": [_terminar(n) for n in niveles],
        "sin_datos": {"capacidad": not (total["capacidad"] > 0), "estructura": not tiene_estructura, "lista_sae": sae_sin_lista,
                      "proyectados": not (total["proyectados"] > 0)},
        "sae_estado": sae_estado,
    }
    if sae_sin_lista:
        # Sin lista SAE los nuevos no se pueden contar: no es 0, es desconocido.
        cuadro["totales"]["nuevos_pendientes"] = None
        for n in cuadro["por_nivel"]:
            n["nuevos_pendientes"] = None
    return cuadro


def combinar_cuadros(cuadros: list) -> dict:
    """Vista SLEP: suma los cuadros de varios colegios. La ocupacion y las vacantes usan solo los colegios con capacidad
    registrada (si no, un colegio sin estructura inflaria el porcentaje). Cada cuadro trae `_filas` (filas por grado sin terminar)."""
    filas = [f for c in cuadros for f in c["_filas"]]
    con_datos = [c for c in cuadros if c["_filas"]]
    cuadro = armar_cuadro(filas, sae_estado=SAE_CARGADA, sae_aplicable=False, tiene_estructura=bool(filas))
    sin_sae = sum(1 for c in con_datos if c["sin_datos"]["lista_sae"])
    sin_cap = sum(1 for c in con_datos if c["sin_datos"]["capacidad"])
    cuadro["colegios"] = {"con_datos": len(con_datos), "sin_lista_sae": sin_sae, "sin_capacidad": sin_cap}
    cuadro["sin_datos"]["lista_sae"] = bool(con_datos) and sin_sae == len(con_datos)
    cuadro["sae_estado"] = SAE_PENDIENTE if cuadro["sin_datos"]["lista_sae"] else SAE_CARGADA
    return cuadro

def armar_cuadro_establecimiento(cursos: list, totales: dict, sin_estructura: bool) -> dict:
    """Cuadro «Matricula del establecimiento» para colegios que NO participan del SAE (especiales, adultos, jardines VTF):
    cuenta todos sus niveles y no calcula proyectados ni avance. cursos = [{curso, capacidad, matriculados, por_confirmar}];
    totales = {matriculados, por_confirmar, pendientes_firma} del colegio (alumnos distintos, definiciones del Panel).
    Vacantes y ocupacion usan solo los cursos con capacidad registrada; sin capacidad son None (sin datos), nunca 0."""
    filas = []
    for c in cursos:
        cap = int(c.get("capacidad") or 0)
        mat = int(c.get("matriculados") or 0)
        filas.append({"curso": c["curso"], "capacidad": cap, "matriculados": mat, "por_confirmar": int(c.get("por_confirmar") or 0),
                      "vacantes": cap - mat if cap > 0 else None})
    capacidad = sum(f["capacidad"] for f in filas)
    mat_cap = sum(f["matriculados"] for f in filas if f["capacidad"] > 0)
    tot = {"matriculados": int(totales.get("matriculados") or 0), "por_confirmar": int(totales.get("por_confirmar") or 0),
           "pendientes_firma": int(totales.get("pendientes_firma") or 0), "capacidad": capacidad,
           "vacantes": capacidad - mat_cap if capacidad > 0 else None, "pct_ocupacion": pct(mat_cap, capacidad)}
    return {"modo": MODO_ESTABLECIMIENTO, "totales": tot, "cursos": filas, "sin_datos": {"estructura": bool(sin_estructura), "capacidad": not capacidad > 0}}