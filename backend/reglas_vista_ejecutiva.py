"""Reglas puras (sin BD) de la vista ejecutiva del proceso de matricula (Director Ejecutivo, UATP).
Se calculan sobre las filas de proyeccion_service.monitoreo_slep (una por establecimiento). Solo conteos, sin datos personales.

REGLA UNICA de cifras: en TODAS las superficies ejecutivas (vista, PDF, foto diaria, informes) `matriculados` es
fila['matriculados_proyeccion'] (la misma base del % de avance del cuadro Proyeccion del Panel de Control) y las firmas son
fila['firmadas_clave_unica'] y fila['firmadas_papel']. Nunca se mezclan con fila['matriculados'] del monitoreo."""
from typing import Optional

import reglas_cuadro_proyeccion as rcp

NO_REQUIERE = "no_requiere"
NO_INICIADO = "no_iniciado"
CONFIGURANDO = "configurando"
FALTA_ACTIVAR = "falta_activar"
SIN_CAPACIDAD = "sin_capacidad"
ACTIVO_SIN_FIRMAS = "activo_sin_firmas"
EN_CURSO = "en_curso"


def anio_admision_vigente(info: dict) -> int:
    """Ano del proceso: el mayor permitido si el periodo siguiente esta abierto; si no, el ano actual.
    `info` es la respuesta de matricula_service.info_anios_matricula()."""
    if info.get("siguiente_abierto") and info.get("anios_permitidos"):
        return int(max(info["anios_permitidos"]))
    return int(info["anio_actual"])


def etiqueta_estado(fila: dict) -> tuple:
    """(codigo, texto) del estado de configuracion de un colegio, por prioridad."""
    if not fila.get("requiere_proceso"):
        return NO_REQUIERE, "No requiere"
    estado = fila.get("estado")
    if estado == "no_iniciado":
        return NO_INICIADO, "No ha iniciado"
    if estado == "en_configuracion":
        if not fila.get("estructura_confirmada"):
            return CONFIGURANDO, "Configurando: falta confirmar la estructura"
        return FALTA_ACTIVAR, "Estructura confirmada: falta activar"
    n = int(fila.get("cursos_sin_capacidad") or 0)
    if n > 0:
        return SIN_CAPACIDAD, f"{n} curso(s) sin capacidad"
    if estado in ("activo", "cerrado") and int(fila.get("firmadas") or 0) == 0:
        return ACTIVO_SIN_FIRMAS, "Activo sin firmas"
    return EN_CURSO, "En curso"


def ordenar_semaforo_avance(filas: list) -> list:
    """Los que requieren proceso por % de avance desc (desempate: proyectados desc, nombre); 'No requiere' al final por nombre."""
    req = [f for f in filas if f.get("requiere_proceso")]
    no = [f for f in filas if not f.get("requiere_proceso")]
    req.sort(key=lambda f: (-(f.get("pct_avance_proyectado") if f.get("pct_avance_proyectado") is not None else -1),
                            -(f.get("proyectados") or 0), f.get("nombre") or ""))
    no.sort(key=lambda f: f.get("nombre") or "")
    return req + no


def _ref(f: dict, **extra) -> dict:
    return {"id_establecimiento": f["id_establecimiento"], "rbd": f.get("rbd"), "nombre": f.get("nombre"), **extra}


def clasificar_configuracion(filas: list) -> dict:
    """Listas de colegios por situacion de configuracion. Solo cuentan los que requieren proceso."""
    salida = {"no_iniciado": [], "en_configuracion": [], "estructura_confirmada_sin_activar": [],
              "con_cursos_sin_capacidad": [], "activos_sin_firmas": []}
    for f in filas:
        if not f.get("requiere_proceso"):
            continue
        estado = f.get("estado")
        if estado == "no_iniciado":
            salida["no_iniciado"].append(_ref(f))
        elif estado == "en_configuracion":
            salida["en_configuracion"].append(_ref(f))
            if f.get("estructura_confirmada"):
                salida["estructura_confirmada_sin_activar"].append(_ref(f))
        n = int(f.get("cursos_sin_capacidad") or 0)
        if n > 0:
            salida["con_cursos_sin_capacidad"].append(_ref(f, cantidad=n))
        if estado in ("activo", "cerrado") and int(f.get("firmadas") or 0) == 0:
            salida["activos_sin_firmas"].append(_ref(f))
    return salida


def ranking(filas: list, n: int = 5) -> dict:
    """Mayor avance y mas atrasados entre los colegios que requieren proceso y tienen proyectados > 0. Disjuntos si hay menos de 2n."""
    base = [f for f in filas if f.get("requiere_proceso") and (f.get("proyectados") or 0) > 0]
    orden = sorted(base, key=lambda f: (-(f.get("pct_avance_proyectado") or 0), -(f.get("proyectados") or 0), f.get("nombre") or ""))

    def item(f):
        return _ref(f, pct_avance=f.get("pct_avance_proyectado"), proyectados=f["proyectados"],
                    matriculados=f.get("matriculados_proyeccion") or 0)
    mejores = orden[:n]
    ids = {f["id_establecimiento"] for f in mejores}
    peores = [f for f in reversed(orden) if f["id_establecimiento"] not in ids][:n]
    return {"mas_avance": [item(f) for f in mejores], "mas_atrasados": [item(f) for f in peores]}


def sumar_grupo(filas: list) -> dict:
    """Cifras de un grupo de colegios. Misma definicion en todos los grupos: matriculados = matriculados_proyeccion y
    por confirmar = por_confirmar del monitoreo (SQL_POR_CONFIRMAR, la regla del Panel de Control)."""
    proyectados = sum(f.get("proyectados") or 0 for f in filas)
    matriculados = sum(f.get("matriculados_proyeccion") or 0 for f in filas)
    return {
        "proyectados": proyectados,
        "matriculados": matriculados,
        "pct_avance": rcp.pct(matriculados, proyectados),
        "por_confirmar": sum(f.get("por_confirmar") or 0 for f in filas),
        "pendientes_firma": sum(f.get("pendientes_firma") or 0 for f in filas),
        "firmadas_cu": sum(f.get("firmadas_clave_unica") or 0 for f in filas),
        "firmadas_papel": sum(f.get("firmadas_papel") or 0 for f in filas),
        "nuevos_sae_sin_matricular": sum(f.get("nuevos_sae_pendientes") or 0 for f in filas),
        "colegios_activos": sum(1 for f in filas if f.get("estado") == "activo"),
        "colegios_total": len(filas),
    }
VTF = "vtf"
ESPECIAL = "especial"
ADULTOS = "adultos"
OTROS = "otros"
SUBGRUPOS = ((VTF, "Jardines VTF"), (ESPECIAL, "Escuelas de educación especial"), (ADULTOS, "Educación de adultos"),
             (OTROS, "Otros sin proceso SAE"))
def clasificar_subgrupo(pesos) -> str:
    """Subgrupo de un colegio que NO requiere proceso SAE, segun los tipos de ensenanza que imparte (sin lista de RBD).
    `pesos` = {cod_tipo_ensenanza: matriculas no anuladas del ano y del ano anterior} (los tipos solo presentes en la oferta
    educativa van con 0). Reglas, en este orden:
      1. sin tipos conocidos -> otros;
      2. todos los tipos son parvularia (10) -> vtf (jardin VTF);
      3. mas de la mitad del peso en educacion especial (212 a 218) -> especial;
      4. mas de la mitad del peso en adultos (165, 167, 363, 463, 563, 663) -> adultos;
      5. cualquier otro caso -> otros.
    Si todos los pesos son 0 (solo oferta) cada tipo pesa 1."""
    from catalogo_ensenanza import codigos_grupo_nivel
    from reglas_promocion import es_especial
    tipos = {}
    for k, v in (pesos or {}).items():
        try:
            tipos[int(k)] = int(v or 0)
        except (TypeError, ValueError):
            continue
    if not tipos:
        return OTROS
    if set(tipos) <= {10}:
        return VTF
    if sum(tipos.values()) == 0:
        tipos = {k: 1 for k in tipos}
    total = sum(tipos.values())
    adultos = set(codigos_grupo_nivel("adultos") or [])
    if sum(v for k, v in tipos.items() if es_especial(k)) * 2 > total:
        return ESPECIAL
    if sum(v for k, v in tipos.items() if k in adultos) * 2 > total:
        return ADULTOS
    return OTROS
def todos_los_niveles(f: dict) -> dict:
    """Fila de un colegio sin proceso SAE contada en TODOS sus niveles (incluye educacion especial y adultos).
    matriculados = `matriculados` del monitoreo (todos los niveles, como la tarjeta del Panel). La proyeccion solo cubre
    parvularia, basica y media, asi que lo matriculado fuera de ella cuenta tambien como proyectado (no hay continuidad
    proyectada para esos niveles): proyectados = proyectados + max(0, matriculados - matriculados_proyeccion). Asi el
    avance no supera el 100 % por un nivel sin proyeccion. `por_confirmar` ya cuenta todos los niveles."""
    base = int(f.get("matriculados_proyeccion") or 0)
    todos = int(f["matriculados"]) if f.get("matriculados") is not None else base
    todos = max(todos, base)
    return {**f, "matriculados_proyeccion": todos, "proyectados": int(f.get("proyectados") or 0) + (todos - base),
            "subgrupo": clasificar_subgrupo(f.get("tipos_pesos"))}
def totales_por_grupo(filas: list) -> dict:
    """Totales por grupo. `sae`: requiere_proceso=True (matriculados = matriculados_proyeccion, base del Panel). `subgrupos`:
    jardines VTF, escuelas especiales, adultos y otros (colegios con requiere_proceso=False, clasificados por los tipos que
    imparten y contados en TODOS sus niveles; solo los que tienen establecimientos). `no_requiere`: suma de los subgrupos.
    `total_slep` = sae + no_requiere. `equivalente_panel`: la misma suma con la base del cuadro Proyeccion del Panel (sin
    especial ni adultos), para explicar la diferencia con el total."""
    sae = [f for f in filas if f.get("requiere_proceso")]
    no = [todos_los_niveles(f) for f in filas if not f.get("requiere_proceso")]
    subgrupos = []
    for clave, titulo in SUBGRUPOS:
        g = [f for f in no if f["subgrupo"] == clave]
        if g:
            subgrupos.append({"clave": clave, "titulo": titulo, "rbds": sorted(str(f.get("rbd")) for f in g), **sumar_grupo(g)})
    p = sumar_grupo(filas)
    return {"sae": sumar_grupo(sae), "subgrupos": subgrupos, "no_requiere": sumar_grupo(no), "total_slep": sumar_grupo(sae + no),
            "equivalente_panel": {k: p[k] for k in ("proyectados", "matriculados", "por_confirmar", "pct_avance")}}
NOTA_TOTAL = ("Total SLEP = colegios SAE (parvularia, básica y media) + grupos sin proceso SAE (todos sus niveles, incluida "
              "educación especial y adultos).")
def bloques_totales(tot: dict) -> list:
    """[(titulo, grupo)] para PDF e informes: SAE, cada subgrupo con establecimientos y Total SLEP."""
    return ([("Colegios con proceso de matrícula (SAE)", tot["sae"])]
            + [(f"{g['titulo']} (sin proceso SAE)", g) for g in tot.get("subgrupos", [])]
            + [("Total SLEP", tot["total_slep"])])
def nota_panel(tot: dict) -> str:
    """Texto que explica la diferencia con el cuadro Proyeccion del Panel de Control (vacio si coincide)."""
    p, t = tot.get("equivalente_panel") or {}, tot["total_slep"]
    if not p or (p.get("proyectados"), p.get("matriculados")) == (t["proyectados"], t["matriculados"]):
        return ""
    return (f"El cuadro Proyección del Panel de Control no incluye educación especial ni adultos: muestra {p['proyectados']} "
            f"proyectados y {p['matriculados']} matriculados.")
def indicadores(filas: list) -> dict:
    """Los indicadores ejecutivos del grupo con proceso SAE (ver REGLA UNICA en el docstring del modulo)."""
    return sumar_grupo([f for f in filas if f.get("requiere_proceso")])