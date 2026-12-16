"""Reglas PURAS (sin BD) de la activacion del proceso anual por colegio (steering 28).
Estados: no_iniciado -> en_configuracion -> activo -> cerrado. Activar exige tres pasos obligatorios:
  1. estructura confirmada (cursos con capacidad y cupos, cupos <= capacidad),
  2. SAE: lista cargada o declarada 'no aplica' con motivo,
  3. regimen del colegio registrado (calendario).
El reconocimiento oficial es un cuarto item informativo (no obligatorio, steering 23).
"""
import re
from typing import Optional
import reglas_oferta
from catalogo_ensenanza import TIPOS_ENSENANZA
from reglas_anulacion import validar_motivo as _validar_motivo
from reglas_promocion import TIPOS_EXCLUIDOS, es_especial
NO_INICIADO = "no_iniciado"
EN_CONFIGURACION = "en_configuracion"
ACTIVO = "activo"
CERRADO = "cerrado"
ESTADOS = (NO_INICIADO, EN_CONFIGURACION, ACTIVO, CERRADO)
TRANSICIONES = {
    NO_INICIADO: (EN_CONFIGURACION,),
    EN_CONFIGURACION: (ACTIVO,),
    ACTIVO: (CERRADO,),
    CERRADO: (),
}
SAE_PENDIENTE = "pendiente"
SAE_CARGADA = "cargada"
SAE_NO_APLICA = "no_aplica"
SAE_ESTADOS = (SAE_PENDIENTE, SAE_CARGADA, SAE_NO_APLICA)
MOTIVO_MIN = 10
MOTIVO_MAX = 500
GRADO_MIN, GRADO_MAX = 1, 8
# Grados reales por tipo: parvularia usa 3 a 8 y 10 (1 y 2 existen con texto incoherente; se aceptan sin etiqueta fija) y
# educacion especial usa 22 a 25 (niveles), 1 a 8 y 31/32 (laboral).
GRADOS_PARVULARIA = tuple(range(1, 11))
GRADOS_ESPECIAL = (22, 23, 24, 25, 1, 2, 3, 4, 5, 6, 7, 8, 31, 32)
def tipo_admite_estructura(cod_tipo) -> bool:
    """La estructura (cursos y cupos) admite todo tipo del proceso mas la educacion especial (212 a 218). Adultos no."""
    return tipo_en_proceso(cod_tipo) or es_especial(cod_tipo)
def solo_especial(tipos) -> bool:
    """True si el colegio imparte educacion especial y ningun otro tipo del proceso (el proceso anual es opcional)."""
    tipos = {int(t) for t in (tipos or []) if t is not None}
    return bool(tipos) and all(es_especial(t) for t in tipos)
def grados_disponibles(tipos, historicos=(), guardados=()) -> list:
    """Grados que el selector de la estructura ofrece, por tipo. Parvularia: siempre Medio Mayor (3), Pre-kinder (4) y Kinder (5);
    mas los grados historicos del colegio. Especial: los grados de los tipos que el colegio imparte. Devuelve dicts
    {cod_tipo_ensenanza, cod_grado, etiqueta} sin repetir, ordenados."""
    from reglas_promocion import etiqueta_grado_curso
    pares = set()
    tipos = {int(t) for t in (tipos or []) if t is not None}
    pares |= {(10, 3), (10, 4), (10, 5)}  # el selector siempre ofrece parvularia (steering 28)
    for t in sorted(t for t in tipos if es_especial(t)):
        pares |= {(t, g) for g in GRADOS_ESPECIAL}
    for t, g in list(historicos or []) + list(guardados or []):
        try:
            t, g = int(t), int(g)
        except (TypeError, ValueError):
            continue
        if t == 10 or es_especial(t):
            pares.add((t, g))
    salida = []
    for t, g in sorted(pares):
        if t == 10 and g not in GRADOS_PARVULARIA:
            continue
        if es_especial(t) and g not in GRADOS_ESPECIAL:
            continue
        et = etiqueta_grado_curso(t, g)
        if et:
            salida.append({"cod_tipo_ensenanza": t, "cod_grado": g, "etiqueta": et})
    return salida
def grado_valido(cod_tipo, grado) -> bool:
    if int(cod_tipo) == 10:
        return grado in GRADOS_PARVULARIA
    if es_especial(cod_tipo):
        return grado in GRADOS_ESPECIAL
    return GRADO_MIN <= grado <= GRADO_MAX
_PATRON_LETRA = re.compile(r"^[A-Z]{1,3}$")
def transicion_valida(origen: str, destino: str) -> bool:
    return destino in TRANSICIONES.get(origen, ())
def validar_motivo(texto) -> str:
    """Motivo de 10 a 500 caracteres (422 en otro caso). Mismo criterio que la anulacion."""
    return _validar_motivo(texto)
def sae_aplicable_por_tipos(tipos) -> bool:
    """Decision 5: el SAE aplica si el colegio imparte algun tipo con SAE (basica o media). Sin tipos conocidos: aplica."""
    from reglas_promocion import TIPOS_CON_SAE
    tipos = {int(t) for t in (tipos or []) if t is not None}
    return True if not tipos else bool(tipos & set(TIPOS_CON_SAE))
def tipo_en_proceso(cod_tipo) -> bool:
    """Adultos y especial no entran al proceso anual (steering 08)."""
    try:
        return int(cod_tipo) not in TIPOS_EXCLUIDOS
    except (TypeError, ValueError):
        return False
def requiere_proceso(tipos) -> bool:
    """El proceso anual es obligatorio solo para colegios con basica o media (los tipos con SAE). Los jardines VTF (parvularia
    sin basica ni media), los colegios solo de educacion especial y los solo de adultos no lo requieren: quedan 'No requiere'
    y sin rojo en el monitoreo aunque tengan pre-matriculas."""
    from reglas_promocion import TIPOS_CON_SAE
    return bool({int(t) for t in (tipos or []) if t is not None} & set(TIPOS_CON_SAE))
def validar_estructura(filas: list, confirmar: bool = False) -> tuple:
    """Valida la estructura de cursos del anio. Devuelve (filas_validas, errores). No lanza.
    Siempre: tipo y grado del catalogo, letra de 1 a 3 letras, sin curso duplicado, cupos <= capacidad si ambos existen.
    Al confirmar ademas: al menos un curso y capacidad y cupos obligatorios en cada uno."""
    validas, errores, vistas = [], [], set()
    for i, f in enumerate(filas or [], start=1):
        try:
            v = reglas_oferta.validar_fila_oferta(f)
        except ValueError as e:
            errores.append(f"Fila {i}: {e}")
            continue
        et = v["curso_etiqueta"]
        if v["cod_tipo_ensenanza"] not in TIPOS_ENSENANZA and not es_especial(v["cod_tipo_ensenanza"]):
            errores.append(f"{et}: el tipo de ensenanza {v['cod_tipo_ensenanza']} no existe en el catalogo.")
            continue
        if not tipo_admite_estructura(v["cod_tipo_ensenanza"]):
            errores.append(f"{et}: los cursos de adultos no entran al proceso anual.")
            continue
        if not grado_valido(v["cod_tipo_ensenanza"], v["cod_grado"]):
            errores.append(f"{et}: el grado {v['cod_grado']} no corresponde al tipo de ensenanza {v['cod_tipo_ensenanza']}.")
            continue
        if not _PATRON_LETRA.match(v["letra"]):
            errores.append(f"{et}: la letra debe tener de 1 a 3 letras (A-Z).")
            continue
        llave = reglas_oferta.llave_curso(v)
        if llave in vistas:
            errores.append(f"{et}: el curso esta repetido.")
            continue
        vistas.add(llave)
        # Solo se pide la capacidad autorizada; los cupos se calculan (validar_fila_oferta los iguala a la capacidad).
        if confirmar and v["capacidad_autorizada"] is None:
            errores.append(f"{et}: para confirmar indique la capacidad autorizada (maximo de estudiantes de la sala).")
            continue
        validas.append(v)
    if confirmar and not filas:
        errores.append("Para confirmar la estructura agregue al menos un curso.")
    return validas, errores
def estructura_es_autoritativa(fila: Optional[dict], hay_guardado_previo: bool = False) -> bool:
    """True si el Director/a ya definio la estructura del anio (la guardo, la confirmo o el proceso esta activo o cerrado):
    la propuesta no vuelve a agregar cursos del anio anterior que no estan guardados en oferta_educativa."""
    f = fila or {}
    return bool(f.get("estructura_confirmada_en")) or f.get("estado") in (ACTIVO, CERRADO) or bool(hay_guardado_previo)


def calcular_checklist(estado_fila: Optional[dict], estructura: list, lista_sae: bool, no_aplica: bool,
                       regimen: Optional[dict], reconocimiento: Optional[dict] = None, sae_aplicable: bool = True) -> list:
    """Items {codigo, ok, obligatorio, detalle}. Se calcula, no se guarda.
    estado_fila: fila proceso_anual (o None). estructura: filas de oferta del anio. regimen: leer_regimen (campo configurado).
    reconocimiento: {con_dato, total} o None (se calcula de la estructura)."""
    fila = estado_fila or {}
    cursos = list(estructura or [])
    incompletos = [c for c in cursos if c.get("capacidad_autorizada") is None]
    sobre = []  # los cupos ya no se ingresan: son iguales a la capacidad
    confirmada = bool(fila.get("estructura_confirmada_en")) and bool(cursos) and not incompletos and not sobre
    if not cursos:
        det_est = "Aun no hay cursos registrados para el anio."
    elif sobre:
        det_est = f"{len(sobre)} curso(s) con cupos sobre la capacidad autorizada."
    elif incompletos:
        det_est = f"{len(incompletos)} curso(s) sin capacidad autorizada."
    elif not fila.get("estructura_confirmada_en"):
        det_est = "Cursos registrados, falta que el Director/a confirme la estructura."
    else:
        det_est = f"{len(cursos)} curso(s) confirmados."
    if lista_sae:
        det_sae = "Lista SAE cargada."
    elif no_aplica:
        det_sae = "El Director/a declaro que el SAE no aplica."
    elif not sae_aplicable:
        det_sae = "El colegio no imparte niveles con SAE: declare 'no aplica' con un motivo."
    else:
        det_sae = "Falta cargar la lista SAE o declarar que no aplica con un motivo."
    configurado = bool((regimen or {}).get("configurado"))
    if reconocimiento is None:
        reconocimiento = {"con_dato": sum(1 for c in cursos if c.get("reconocimiento_oficial") is not None), "total": len(cursos)}
    rec_ok = reconocimiento["total"] > 0 and reconocimiento["con_dato"] == reconocimiento["total"]
    pend_estructura = [c.get("curso_etiqueta") or "" for c in incompletos]
    pend_estructura += [c.get("curso_etiqueta") or "" for c in sobre if c not in incompletos]
    pend_reconocimiento = [c.get("curso_etiqueta") or "" for c in cursos if c.get("reconocimiento_oficial") is None]
    items = [
        {"codigo": "estructura", "ok": confirmada, "obligatorio": True, "detalle": det_est, "paso": "cursos",
         "pendientes": pend_estructura},
        {"codigo": "sae", "ok": bool(lista_sae or no_aplica), "obligatorio": True, "detalle": det_sae, "paso": "sae",
         "pendientes": []},
        {"codigo": "regimen", "ok": configurado, "obligatorio": True, "paso": "regimen", "pendientes": [],
         "detalle": "Regimen del colegio registrado." if configurado else "Falta registrar el regimen del colegio (Calendario y cursos)."},
        {"codigo": "reconocimiento", "ok": rec_ok, "obligatorio": False, "paso": "reconocimiento",
         "pendientes": pend_reconocimiento,
         "detalle": f"{reconocimiento['con_dato']} de {reconocimiento['total']} cursos con reconocimiento registrado."},
    ]
    for i in items:
        # cantidad: cursos pendientes si se listan; si no, 1 paso pendiente (0 si esta completo).
        i["cantidad"] = len(i["pendientes"]) if i["pendientes"] else (0 if i["ok"] else 1)
    return items
PASOS = ("cursos", "sae", "regimen", "reconocimiento", "revision")
def paso_siguiente(checklist: list, estado: str):
    """Primer paso obligatorio pendiente; 'revision' si solo falta activar; None si el proceso ya esta activo o cerrado."""
    if estado in (ACTIVO, CERRADO):
        return None
    for i in checklist:
        if i["obligatorio"] and not i["ok"]:
            return i["paso"]
    return "revision"
def motivos_no_activar(checklist: list, estado: str) -> list:
    """Frases simples de por que Activar esta deshabilitado (vacio si se puede activar o ya esta activo)."""
    if estado in (ACTIVO, CERRADO):
        return []
    motivos = [i["detalle"] for i in checklist if i["obligatorio"] and not i["ok"]]
    if not motivos and estado == NO_INICIADO:
        motivos.append("Aun no se inicia la configuracion del proceso.")
    return motivos
_TEXTO_FALTANTE = {
    "estructura": "la estructura de cursos y cupos confirmada por el Director/a",
    "sae": "la lista SAE cargada o declarada como no aplica",
    "regimen": "el regimen del colegio registrado",
}
def faltantes(checklist: list) -> list:
    """Textos de los pasos obligatorios que faltan (para el 409 de activar y del gate)."""
    return [_TEXTO_FALTANTE.get(i["codigo"], i["codigo"]) for i in checklist if i["obligatorio"] and not i["ok"]]
def puede_activar(checklist: list) -> bool:
    return not faltantes(checklist)


# ------------------------------------------------------------------ reasignacion al quitar un curso (steering 28)
ESTADOS_RENOVACION_MOVIBLES = ("por renovar", "pendiente firma")


def es_movible_sin_confirmar(estado, estado_renovacion) -> bool:
    """Pre-matriculas (Por renovar, Pendiente firma) se mueven solas; Firmadas o Activas confirmadas piden confirmacion."""
    if str(estado or "").strip().lower() == "pendiente firma":
        return True
    return str(estado_renovacion or "").strip().lower() in ESTADOS_RENOVACION_MOVIBLES


def validar_reasignaciones(reasignaciones, quitados: dict, nuevas: dict) -> dict:
    """quitados y nuevas: {(tipo, grado, letra): fila}. Devuelve {(tipo, grado, letra_origen): reasignacion normalizada}.
    El destino debe ser otro curso del mismo grado y tipo que queda en la estructura; sin curso solo si no hay otro del grado."""
    salida = {}
    for r in reasignaciones or []:
        tipo, grado = int(r["cod_tipo_ensenanza"]), int(r["cod_grado"])
        origen = (r.get("letra_origen") or "").strip().upper()
        destino = (r.get("letra_destino") or "").strip().upper()
        sin_curso = bool(r.get("sin_curso"))
        if (tipo, grado, origen) not in quitados:
            raise ValueError("La reasignacion indica un curso que no se esta quitando de la estructura.")
        if (tipo, grado, origen) in salida:
            raise ValueError("Hay dos reasignaciones para el mismo curso.")
        otros = [k for k in nuevas if k[0] == tipo and k[1] == grado]
        if sin_curso:
            if otros:
                raise ValueError("Hay otro curso del mismo grado en la estructura: elija uno como destino.")
            destino = ""
        else:
            if not destino or destino == origen or (tipo, grado, destino) not in nuevas:
                raise ValueError("El curso destino debe ser otro curso del mismo grado que queda en la estructura.")
        salida[(tipo, grado, origen)] = {"cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra_origen": origen,
                                         "letra_destino": destino, "sin_curso": sin_curso,
                                         "mover_confirmadas": bool(r.get("mover_confirmadas"))}
    return salida
