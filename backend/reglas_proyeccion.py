"""Reglas PURAS (sin BD) de la proyeccion de demanda contra cupos y de las alertas del proceso anual (steering 28).
demanda = continuidad + nuevos_sae (los nuevos SAE que aun no tienen matricula del anio: sin doble conteo).
oferta  = suma de cupos ofrecidos de los cursos del grado.
Estados por grado: deficit (demanda > oferta), holgura_excesiva (oferta - demanda >= max(HOLGURA_MIN_CUPOS, HOLGURA_PCT * oferta)),
equilibrado, sin_oferta (hay demanda y ningun cupo) y sin_demanda (hay cupos y ninguna demanda).
Las alertas nunca llevan RUN ni nombres de personas."""
from typing import Optional
HOLGURA_PCT = 0.25
HOLGURA_MIN_CUPOS = 10
DEFICIT = "deficit"
HOLGURA_EXCESIVA = "holgura_excesiva"
EQUILIBRADO = "equilibrado"
SIN_OFERTA = "sin_oferta"
SIN_DEMANDA = "sin_demanda"
ESTADOS_PROYECCION = (DEFICIT, HOLGURA_EXCESIVA, EQUILIBRADO, SIN_OFERTA, SIN_DEMANDA)
CRITICA, ADVERTENCIA, INFO = "critica", "advertencia", "info"
def _lista_cupos(cupos) -> list:
    if cupos is None:
        return []
    if isinstance(cupos, (list, tuple)):
        return [int(c) for c in cupos if c is not None]
    return [int(cupos)]
def umbral_holgura(oferta: int) -> float:
    return max(HOLGURA_MIN_CUPOS, HOLGURA_PCT * oferta)
def proyectar_grado(continuidad: int, nuevos_sae: int, cupos) -> dict:
    """cupos: entero (oferta total) o lista de cupos por curso. Devuelve demanda, oferta, diferencia, estado y curso_de_mas
    (quitar el curso con menos cupos seguiria cubriendo la demanda)."""
    por_curso = _lista_cupos(cupos)
    oferta = sum(por_curso)
    demanda = max(0, int(continuidad or 0)) + max(0, int(nuevos_sae or 0))
    diferencia = oferta - demanda
    if oferta == 0 and demanda > 0:
        estado = SIN_OFERTA
    elif demanda == 0 and oferta > 0:
        estado = SIN_DEMANDA
    elif demanda > oferta:
        estado = DEFICIT
    elif oferta > 0 and diferencia >= umbral_holgura(oferta):
        estado = HOLGURA_EXCESIVA
    else:
        estado = EQUILIBRADO
    curso_de_mas = len(por_curso) > 1 and (oferta - min(por_curso)) >= demanda
    return {"continuidad": int(continuidad or 0), "nuevos_sae": int(nuevos_sae or 0), "demanda": demanda,
            "oferta": oferta, "diferencia": diferencia, "estado": estado, "curso_de_mas": curso_de_mas}
# ------------------------------------------------------------------ equivalencia de media (310 <-> tecnico-profesional)
TIPO_MEDIA_HC = 310
TIPOS_MEDIA_TP = (410, 510, 610, 710, 810)
def es_media_tp(tipo) -> bool:
    return tipo in TIPOS_MEDIA_TP
def construir_grupos_media(pares_estructura) -> dict:
    """Equivalencia de media para la demanda (steering 28): la lista SAE registra media como 310 (humanista-cientifico), pero
    muchos liceos la imparten como tecnico-profesional (410 a 810) y no tienen cursos 310 en ese grado.
    pares_estructura: iterable de (cod_tipo, cod_grado) de los cursos del anio (estructura, u oferta/curso si no hay estructura).
    Devuelve {(tipo, grado): (tipo_grupo, grado)} SOLO para los pares que cambian de grupo:
      - En un grado con cursos TP, todos los tipos TP del grado forman un solo grupo, representado por el tipo TP menor.
      - Si ademas el grado NO tiene cursos 310, la demanda 310 del grado se cuenta en ese grupo TP.
      - Un grado con 310 y TP: 310 queda aparte (no cambia nada para 310) y los TP se agrupan entre si.
    Un grado sin cursos TP no cambia."""
    por_grado = {}
    for tipo, grado in pares_estructura or []:
        if tipo is None or grado is None:
            continue
        por_grado.setdefault(int(grado), set()).add(int(tipo))
    mapa = {}
    for grado, tipos in por_grado.items():
        tp = sorted(t for t in tipos if es_media_tp(t))
        if not tp:
            continue
        rep = tp[0]
        for t in TIPOS_MEDIA_TP:
            if t != rep:
                mapa[(t, grado)] = (rep, grado)
        if TIPO_MEDIA_HC not in tipos:
            mapa[(TIPO_MEDIA_HC, grado)] = (rep, grado)
    return mapa
def grupo_de(mapa: dict, tipo, grado) -> tuple:
    return mapa.get((tipo, grado), (tipo, grado))
def agrupar_conteos(conteos: dict, mapa: dict, sumar_claves=None) -> dict:
    """Suma los valores de {(tipo, grado): n | dict de enteros} segun el mapa de grupos. Los dict se suman clave a clave."""
    res = {}
    for clave, v in (conteos or {}).items():
        destino = grupo_de(mapa, clave[0], clave[1])
        if isinstance(v, dict):
            acc = res.setdefault(destino, {})
            for k, n in v.items():
                acc[k] = acc.get(k, 0) + int(n or 0)
        else:
            res[destino] = res.get(destino, 0) + int(v or 0)
    return res
def avance(matriculados: int, confirmados: int, firmados: int, proyectado: int) -> dict:
    """Avance sobre lo proyectado (porcentaje con un decimal; None si no hay proyectado)."""
    def pct(n):
        return None if not proyectado else round(100.0 * n / proyectado, 1)
    return {"proyectado": int(proyectado or 0), "matriculados": int(matriculados or 0), "confirmados": int(confirmados or 0),
            "firmados": int(firmados or 0), "pct_matriculados": pct(matriculados), "pct_confirmados": pct(confirmados),
            "pct_firmados": pct(firmados)}
def _alerta(codigo, nivel, texto, cantidad=1) -> dict:
    return {"codigo": codigo, "nivel": nivel, "texto": texto, "cantidad": int(cantidad)}
def construir_alertas(*, estado_proceso: str, sae_aplicable: bool, lista_sae: bool, sae_no_aplica: bool,
                      estructura_confirmada: bool, grados: list, cursos: list, pasos_pendientes: list,
                      prematricula_fuera_lista: Optional[int] = None, continua_sin_prematricula: Optional[int] = None,
                      prematricula_curso_no_confirmado: int = 0, modificaciones_tras_activar: int = 0) -> list:
    """grados: [{etiqueta, estado, demanda, oferta, diferencia, curso_de_mas}]. cursos: [{etiqueta, capacidad, cupos}].
    Devuelve alertas {codigo, nivel, texto, cantidad} ordenadas critica, advertencia, info."""
    alertas = []
    if sae_aplicable and not lista_sae and not sae_no_aplica:
        alertas.append(_alerta("sin_lista_sae", CRITICA,
                               "No hay lista SAE cargada: la demanda de alumnos nuevos no se puede calcular."))
    if not estructura_confirmada:
        alertas.append(_alerta("estructura_no_confirmada", ADVERTENCIA,
                               "La estructura de cursos y cupos aun no esta confirmada por el Director/a."))
    for g in grados:
        et = g["etiqueta"]
        if g["estado"] == SIN_OFERTA:
            alertas.append(_alerta("grado_con_demanda_sin_cursos", CRITICA,
                                   f"{et}: hay {g['demanda']} alumnos esperados y ningun curso con cupos.", g["demanda"]))
        elif g["estado"] == DEFICIT:
            alertas.append(_alerta("deficit_cupos", CRITICA,
                                   f"{et}: faltan {-g['diferencia']} cupos ({g['demanda']} esperados, {g['oferta']} cupos).",
                                   -g["diferencia"]))
        elif g["estado"] == SIN_DEMANDA:
            alertas.append(_alerta("curso_sin_demanda", ADVERTENCIA,
                                   f"{et}: hay {g['oferta']} cupos y ninguna demanda esperada.", g["oferta"]))
        elif g["estado"] == HOLGURA_EXCESIVA:
            extra = " Podria sobrar un curso." if g.get("curso_de_mas") else ""
            alertas.append(_alerta("holgura_excesiva", ADVERTENCIA,
                                   f"{et}: sobran {g['diferencia']} cupos ({g['demanda']} esperados, {g['oferta']} cupos)." + extra,
                                   g["diferencia"]))
    for c in cursos:
        if c.get("capacidad") is not None and c.get("cupos") is not None and c["cupos"] > c["capacidad"]:
            alertas.append(_alerta("cupos_sobre_capacidad", CRITICA,
                                   f"{c['etiqueta']}: los cupos ofrecidos ({c['cupos']}) superan la capacidad autorizada ({c['capacidad']}).",
                                   c["cupos"] - c["capacidad"]))
    if prematricula_curso_no_confirmado:
        alertas.append(_alerta("prematricula_en_curso_no_confirmado", CRITICA,
                               f"{prematricula_curso_no_confirmado} alumnos de continuidad estan en cursos que no estan en la estructura confirmada.",
                               prematricula_curso_no_confirmado))
    if prematricula_fuera_lista:
        alertas.append(_alerta("prematricula_fuera_de_lista_sae", ADVERTENCIA,
                               f"{prematricula_fuera_lista} pre-matriculas no figuran en la lista SAE.", prematricula_fuera_lista))
    if continua_sin_prematricula:
        alertas.append(_alerta("continua_sin_prematricula", ADVERTENCIA,
                               f"{continua_sin_prematricula} alumnos que el SAE marca como continuidad no tienen pre-matricula.",
                               continua_sin_prematricula))
    if pasos_pendientes and estado_proceso != "activo":
        alertas.append(_alerta("paso_activacion_pendiente", INFO,
                               "Faltan pasos para activar el proceso: " + "; ".join(pasos_pendientes) + ".", len(pasos_pendientes)))
    if modificaciones_tras_activar:
        alertas.append(_alerta("estructura_modificada_despues_de_activar", INFO,
                               f"La estructura se modifico {modificaciones_tras_activar} vez/veces despues de activar el proceso.",
                               modificaciones_tras_activar))
    orden = {CRITICA: 0, ADVERTENCIA: 1, INFO: 2}
    return sorted(alertas, key=lambda a: orden[a["nivel"]])
def contar_por_nivel(alertas: list) -> dict:
    cuenta = {CRITICA: 0, ADVERTENCIA: 0, INFO: 0}
    for a in alertas:
        cuenta[a["nivel"]] += 1
    return cuenta
