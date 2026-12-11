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
def totales_por_grupo(filas: list) -> dict:
    """Tres niveles de totales: `sae` (colegios con proceso, requiere_proceso=True), `no_requiere` (jardines VTF y escuela
    especial: requiere_proceso=False; el grupo sale del dato, no de una lista de RBD) y `total_slep` (todos; coincide con
    el bloque Proyeccion del Panel de Control para el mismo ano). Siempre total_slep = sae + no_requiere."""
    sae = [f for f in filas if f.get("requiere_proceso")]
    no = [f for f in filas if not f.get("requiere_proceso")]
    return {"sae": sumar_grupo(sae), "no_requiere": sumar_grupo(no), "total_slep": sumar_grupo(filas)}
def indicadores(filas: list) -> dict:
    """Los indicadores ejecutivos del grupo con proceso SAE (ver REGLA UNICA en el docstring del modulo)."""
    return sumar_grupo([f for f in filas if f.get("requiere_proceso")])