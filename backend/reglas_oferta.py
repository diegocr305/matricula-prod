"""Reglas PURAS (sin BD) de la oferta educativa: vacantes, semaforo, validacion y avisos del wizard.

Decision (plan, punto 2): MATRICULADO = matricula del ano y colegio con estado IN ESTADOS_MATRICULADO y
fecha_retiro IS NULL, que NO sea una pre-matricula. Las pre-matriculas (estado 'Pendiente Firma' o
estado_renovacion 'Por renovar' / 'Pendiente firma') se informan aparte como EN PROCESO: no descuentan
vacantes ni cuentan para 'sobre capacidad' en el semaforo; solo el aviso del wizard las suma.
Vacantes = capacidad autorizada - matriculados (puede ser negativa). `cupos_ofrecidos` ya no se ingresa: se guarda igual a la capacidad.
Espejo de umbrales: no hay espejo en el frontend; el servidor entrega el semaforo y los avisos ya calculados.
"""
from typing import Optional

ESTADOS_MATRICULADO = ("Activa", "Pendiente Retiro")
ESTADOS_EN_PROCESO = ("Pendiente Firma",)
RENOVACION_EN_PROCESO = ("por renovar", "pendiente firma")  # en minusculas: se compara con lower()

# Fragmentos SQL (alias m = matriculas.matricula). Una sola definicion para listado, monitoreo y wizard.
_LISTA_EN_PROCESO = ", ".join(f"'{e}'" for e in RENOVACION_EN_PROCESO)
# 'Pendiente Firma' con estado_firma 'Firmada' (firma digital ya recibida; el barrido la pasara a 'Activa') cuenta como
# MATRICULADA y no como en proceso, mientras el barrido no corre.
_SQL_FIRMADA_PENDIENTE_ACTIVAR = "(m.estado = 'Pendiente Firma' AND lower(COALESCE(m.estado_firma, '')) = 'firmada')"
SQL_ES_EN_PROCESO = (
    "(m.fecha_retiro IS NULL AND m.estado IN ('Activa', 'Pendiente Retiro', 'Pendiente Firma') "
    f"AND (m.estado = 'Pendiente Firma' OR lower(COALESCE(m.estado_renovacion, '')) IN ({_LISTA_EN_PROCESO})) "
    f"AND NOT {_SQL_FIRMADA_PENDIENTE_ACTIVAR} "
    "AND lower(COALESCE(m.estado_renovacion, '')) <> 'no renueva')"
)
SQL_ES_MATRICULADO = (
    "(m.fecha_retiro IS NULL AND ((m.estado IN ('Activa', 'Pendiente Retiro') "
    f"AND lower(COALESCE(m.estado_renovacion, '')) NOT IN ({_LISTA_EN_PROCESO}) "
    "AND lower(COALESCE(m.estado_renovacion, '')) <> 'no renueva') "
    f"OR {_SQL_FIRMADA_PENDIENTE_ACTIVAR}))"
)

SEMAFOROS = ("sin_datos", "sin_reconocimiento", "sobre_capacidad", "en_capacidad", "ok")
COLOR_SEMAFORO = {
    "sin_datos": "gris", "sin_reconocimiento": "rojo", "sobre_capacidad": "rojo",
    "en_capacidad": "amarillo", "ok": "verde",
}
ETIQUETA_SEMAFORO = {
    "sin_datos": "Sin datos", "sin_reconocimiento": "Sin reconocimiento oficial",
    "sobre_capacidad": "Sobre capacidad", "en_capacidad": "En capacidad", "ok": "Con cupos",
}


def calcular_vacantes(cupos_ofrecidos: Optional[int], matriculados: int, capacidad: Optional[int] = None) -> dict:
    """vacantes = total del curso - matriculados (None si no hay total registrado). El total del curso es la
    capacidad autorizada (cupos_ofrecidos es solo su copia, ver limite_cupos); el primer parametro recibe ese total;
    holgura_capacidad = capacidad - matriculados (None si no hay capacidad registrada)."""
    return {
        "vacantes": None if cupos_ofrecidos is None else int(cupos_ofrecidos) - int(matriculados),
        "holgura_capacidad": None if capacidad is None else int(capacidad) - int(matriculados),
    }


def semaforo_oferta(fila: Optional[dict], matriculados: int = 0) -> str:
    """Estado del curso. `fila` es la oferta registrada (None = sin fila).
    Prioridad: sin_datos, sin_reconocimiento, sobre_capacidad, en_capacidad, ok."""
    if not fila:
        return "sin_datos"
    reconocimiento = fila.get("reconocimiento_oficial")
    capacidad = fila.get("capacidad_autorizada")
    cupos = limite_cupos(capacidad, fila.get("cupos_ofrecidos"))
    if reconocimiento is None and capacidad is None and cupos is None:
        return "sin_datos"
    if reconocimiento is not True:
        return "sin_reconocimiento"  # False, o NULL con otros datos registrados
    if cupos is not None and matriculados > cupos:
        return "sobre_capacidad"
    if cupos is not None and matriculados == cupos:
        return "en_capacidad"
    return "ok"


def validar_fila_oferta(fila: dict) -> dict:
    """Normaliza y valida una fila de oferta. Lanza ValueError con el mensaje para el usuario."""
    def entero(clave, nombre, obligatorio=False):
        v = fila.get(clave)
        if v is None or v == "":
            if obligatorio:
                raise ValueError(f"{nombre} es obligatorio.")
            return None
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise ValueError(f"{nombre} debe ser un numero entero.")
        if n < 0:
            raise ValueError(f"{nombre} no puede ser negativo.")
        return n

    etiqueta = str(fila.get("curso_etiqueta") or "").strip()
    if not etiqueta:
        raise ValueError("El nombre del curso es obligatorio.")
    reconocimiento = fila.get("reconocimiento_oficial")
    if reconocimiento is not None and not isinstance(reconocimiento, bool):
        raise ValueError("El reconocimiento oficial debe ser Si, No o sin registrar.")
    numero = str(fila.get("rex_reconocimiento_numero") or "").strip() or None
    if reconocimiento is True and not numero:
        raise ValueError(f"{etiqueta}: el reconocimiento oficial exige el numero de la resolucion.")
    # El Director/a indica SOLO la capacidad autorizada (maximo de estudiantes de la sala). `cupos_ofrecidos` ya no se
    # ingresa: se escribe siempre igual a la capacidad (la columna se mantiene para consultas y reportes). Una fila
    # legada sin capacidad pero con cupos toma esos cupos como capacidad. Los cupos que envie el cliente se ignoran.
    capacidad = entero("capacidad_autorizada", "La capacidad autorizada")
    if capacidad is None:
        capacidad = entero("cupos_ofrecidos", "Los cupos ofrecidos")
    return {
        "cod_tipo_ensenanza": entero("cod_tipo_ensenanza", "El tipo de ensenanza", True),
        "cod_grado": entero("cod_grado", "El grado", True),
        "letra": str(fila.get("letra") or "").strip().upper(),
        "curso_etiqueta": etiqueta[:80],
        "reconocimiento_oficial": reconocimiento,
        "rex_reconocimiento_numero": numero,
        "rex_reconocimiento_fecha": fila.get("rex_reconocimiento_fecha") or None,
        "capacidad_autorizada": capacidad,
        "cupos_ofrecidos": capacidad,
        "observaciones": (str(fila.get("observaciones") or "").strip() or None),
    }


def llave_curso(fila: dict) -> tuple:
    return (fila["cod_tipo_ensenanza"], fila["cod_grado"], str(fila.get("letra") or ""))


def combinar_cursos_y_oferta(cursos: list, ofertas: list) -> list:
    """Une los cursos del colegio (con matriculados y en_proceso) con las filas de oferta registradas.
    Un curso sin oferta sale sin datos; una oferta sin curso sale con 0 matriculados. Ordenado por grado y letra."""
    por_llave = {}
    for c in cursos:
        por_llave[llave_curso(c)] = {
            "cod_tipo_ensenanza": c["cod_tipo_ensenanza"], "cod_grado": c["cod_grado"], "letra": c.get("letra") or "",
            "curso_etiqueta": c["curso_etiqueta"], "matriculados": int(c.get("matriculados") or 0),
            "en_proceso": int(c.get("en_proceso") or 0), "oferta": None,
        }
    for o in ofertas:
        k = llave_curso(o)
        item = por_llave.setdefault(k, {
            "cod_tipo_ensenanza": o["cod_tipo_ensenanza"], "cod_grado": o["cod_grado"], "letra": o.get("letra") or "",
            "curso_etiqueta": o["curso_etiqueta"], "matriculados": 0, "en_proceso": 0, "oferta": None,
        })
        item["oferta"] = o
    filas = []
    for item in por_llave.values():
        o = item.pop("oferta") or {}
        fila = {
            **item,
            "reconocimiento_oficial": o.get("reconocimiento_oficial"),
            "rex_reconocimiento_numero": o.get("rex_reconocimiento_numero"),
            "rex_reconocimiento_fecha": o.get("rex_reconocimiento_fecha"),
            "capacidad_autorizada": o.get("capacidad_autorizada"),
            "cupos_ofrecidos": o.get("cupos_ofrecidos"),
            "observaciones": o.get("observaciones"),
        }
        fila.update(calcular_vacantes(limite_cupos(fila["capacidad_autorizada"], fila["cupos_ofrecidos"]),
                                      fila["matriculados"], fila["capacidad_autorizada"]))
        fila["por_confirmar"] = fila["en_proceso"]
        fila.update(calcular_ocupacion(limite_cupos(fila["capacidad_autorizada"], fila["cupos_ofrecidos"]),
                                       fila["matriculados"], fila["en_proceso"]))
        fila["semaforo"] = semaforo_oferta(o or None, fila["matriculados"])
        fila["color"] = COLOR_SEMAFORO[fila["semaforo"]]
        filas.append(fila)
    return sorted(filas, key=lambda f: (f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]))


def limite_cupos(capacidad: Optional[int], cupos_ofrecidos: Optional[int] = None) -> Optional[int]:
    """Numero que manda para el sobrecupo: la capacidad autorizada registrada (criterio vigente, steering 23);
    si no hay capacidad, los cupos ofrecidos. None = nada registrado (no se bloquea ni se avisa)."""
    if capacidad is not None:
        return int(capacidad)
    return None if cupos_ofrecidos is None else int(cupos_ofrecidos)
def calcular_ocupacion(limite: Optional[int], matriculados: int, por_confirmar: int) -> dict:
    """Numeros del contador por curso. vacantes_hoy = cupos - matriculados; vacantes_si_confirman = cupos - matriculados
    - por_confirmar. ocupacion: 'sin_vacantes' (rojo: sin vacantes hoy), 'no_alcanza' (amarillo: no alcanza para los
    por confirmar), 'ok' (verde) o 'sin_datos' (gris: sin cupos registrados). Por confirmar = pre-matriculas
    'Por renovar' / 'Pendiente firma' (el contador de 'en proceso')."""
    m, p = int(matriculados), int(por_confirmar)
    if limite is None:
        return {"cupos": None, "vacantes_hoy": None, "vacantes_si_confirman": None, "ocupacion": "sin_datos"}
    hoy, si = int(limite) - m, int(limite) - m - p
    return {"cupos": int(limite), "vacantes_hoy": hoy, "vacantes_si_confirman": si,
            "ocupacion": "sin_vacantes" if hoy <= 0 else ("no_alcanza" if si < 0 else "ok")}
def anexar_vacantes(filas: list, nuevos_sae_por_grado: dict) -> list:
    """Columnas calculadas por el sistema para cada curso (el Director/a solo ingresa la capacidad):
    por_confirmar (continuidad aun sin confirmar), matriculados, vacantes_hoy = capacidad - matriculados y
    vacantes_proyectadas = capacidad - matriculados - por confirmar - nuevos SAE pendientes.
    Los nuevos SAE vienen por GRADO (el SAE no asigna letra): con un solo curso en el grado se descuentan de ese curso;
    con varios, `vacantes_proyectadas` es la del grado completo (suma de capacidades) y se repite en cada curso
    (`cursos_en_grado` > 1 le indica a la pantalla que es del grado). Cada fila necesita cod_tipo_ensenanza,
    cod_grado, capacidad_autorizada (y cupos_ofrecidos opcional), matriculados y en_proceso. Muta y devuelve `filas`."""
    # Equivalencia de media (steering 28): los nuevos SAE 310 de un grado sin cursos 310 pero con cursos TP se cuentan en el grupo TP,
    # y los tipos TP de un mismo grado forman un solo grupo.
    import reglas_proyeccion
    grupos = reglas_proyeccion.construir_grupos_media([(f["cod_tipo_ensenanza"], f["cod_grado"]) for f in filas])
    nuevos_sae_por_grado = reglas_proyeccion.agrupar_conteos(nuevos_sae_por_grado, grupos)
    por_grado = {}
    for f in filas:
        por_grado.setdefault(reglas_proyeccion.grupo_de(grupos, f["cod_tipo_ensenanza"], f["cod_grado"]), []).append(f)
    for (tipo, grado), cursos in por_grado.items():
        nuevos = int((nuevos_sae_por_grado or {}).get((tipo, grado), 0) or 0)
        limites = [limite_cupos(c.get("capacidad_autorizada"), c.get("cupos_ofrecidos")) for c in cursos]
        completo = all(x is not None for x in limites)
        total_grado = None
        if completo:
            total_grado = sum(limites) - sum(int(c.get("matriculados") or 0) + int(c.get("en_proceso") or 0) for c in cursos) - nuevos
        for c, lim in zip(cursos, limites):
            m, p = int(c.get("matriculados") or 0), int(c.get("en_proceso") or 0)
            c["por_confirmar"] = p
            c["nuevos_sae_grado"] = nuevos
            c["cursos_en_grado"] = len(cursos)
            c["vacantes_hoy"] = None if lim is None else lim - m
            if len(cursos) == 1:
                c["vacantes_proyectadas"] = None if lim is None else lim - m - p - nuevos
            else:
                c["vacantes_proyectadas"] = total_grado
    return filas
def texto_por_confirmar(n: int) -> str:
    plural = "s" if n != 1 else ""
    return (f"Hay {n} pre-matricula{plural} por confirmar en este curso; "
            "si todas confirman, quedara en sobrecupo.")
def avisos_wizard(oferta: Optional[dict], matriculados: int, en_proceso: int) -> list:
    """Avisos NO bloqueantes del paso 3 del wizard. Sin datos registrados no hay aviso.
    Cada aviso: {codigo, nivel ('amarillo'|'rojo'), texto}. El sobrecupo se mide con MATRICULADOS reales; las
    pre-matriculas por confirmar (en_proceso) solo generan un aviso amarillo si, al confirmar todas, se pasaria."""
    if semaforo_oferta(oferta) == "sin_datos":
        return []
    avisos = []
    if (oferta or {}).get("reconocimiento_oficial") is not True:
        avisos.append({"codigo": "sin_reconocimiento", "nivel": "rojo",
                       "texto": "El curso no tiene reconocimiento oficial registrado."})
    limite = limite_cupos((oferta or {}).get("capacidad_autorizada"), (oferta or {}).get("cupos_ofrecidos"))
    if limite is not None:
        m, p = int(matriculados), int(en_proceso)
        if m > limite:
            avisos.append({"codigo": "sobre_capacidad", "nivel": "rojo",
                           "texto": f"El curso supera sus cupos ({m} matriculados de {limite})."})
        elif m == limite:
            avisos.append({"codigo": "en_capacidad", "nivel": "amarillo",
                           "texto": f"El curso esta completo ({m} matriculados de {limite} cupos)."})
        elif p > 0 and m + p >= limite:
            avisos.append({"codigo": "por_confirmar", "nivel": "amarillo", "texto": texto_por_confirmar(p)})
    return avisos
def bloquea_sobrecupo(capacidad: Optional[int], matriculados: int, en_proceso: int, ya_cuenta: bool = False) -> bool:
    """Regla ANTERIOR (matriculados + en proceso + 1 sobre la capacidad). Ya no se usa para matricular (ver
    bloquea_matricula_por_cupos); queda para la reasignacion masiva por letra del proceso anual."""
    if capacidad is None or ya_cuenta:
        return False
    return int(matriculados) + int(en_proceso) + 1 > int(capacidad)
def bloquea_matricula_por_cupos(limite: Optional[int], matriculados: int, ya_cuenta: bool = False, tolerancia: int = 0) -> bool:
    """True si NO se puede matricular a un alumno mas (Matriculador, Docente_Jefe): los MATRICULADOS reales ya llegaron
    al limite de cupos. Las pre-matriculas por confirmar no bloquean. Sin limite registrado no bloquea. ya_cuenta: el
    alumno ya esta contado en ese curso (reasignacion o confirmar su propia pre-matricula): no suma."""
    if limite is None or ya_cuenta:
        return False
    return int(matriculados) >= int(limite) + max(0, int(tolerancia or 0))
def mensaje_sobrecupo(curso: str, total: int, capacidad: int) -> str:
    return (f"El curso '{curso}' no tiene vacantes ({total} de {capacidad} cupos autorizados, contando matriculas en proceso). "
            "La matricula sobre la capacidad debe realizarla el Director/a del establecimiento.")
def mensaje_sin_vacantes(curso: str, matriculados: int, limite: int, tolerancia: int = 0) -> str:
    extra = f" (ya se usaron los {tolerancia} cupos de tolerancia)" if tolerancia else ""
    return (f"El curso '{curso}' no tiene vacantes ({matriculados} matriculados de {limite} cupos{extra}). "
            "La matricula sobre la capacidad debe realizarla el Director/a del establecimiento.")
def resumen_por_colegio(filas: list) -> list:
    """Agrupa filas de monitoreo (con id_establecimiento, rbd, nombre) por colegio y cuenta cada semaforo."""
    colegios = {}
    for f in filas:
        c = colegios.setdefault(f["id_establecimiento"], {
            "id_establecimiento": f["id_establecimiento"], "rbd": f.get("rbd"), "nombre": f.get("nombre"),
            "cursos": 0, "matriculados": 0, "en_proceso": 0, "vacantes": 0,
            "conteos": {s: 0 for s in SEMAFOROS},
        })
        c["cursos"] += 1
        c["matriculados"] += f["matriculados"]
        c["en_proceso"] += f["en_proceso"]
        if f["vacantes"] is not None:
            c["vacantes"] += f["vacantes"]
        c["conteos"][f["semaforo"]] += 1
    return sorted(colegios.values(), key=lambda c: (c["nombre"] or "", c["id_establecimiento"]))
