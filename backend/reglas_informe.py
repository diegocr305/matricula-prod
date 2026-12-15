"""Reglas puras de los informes semanales por correo (UATP y Director/a). Sin BD, sin red.
Solo conteos, nombres de colegio, etiquetas de curso y enlaces: nunca RUN ni nombres de alumnos o apoderados."""
from datetime import date, datetime

import reglas_panel_proceso as rpp
import reglas_vista_ejecutiva as rve

DIAS_PENDIENTE_FIRMA = 2   # una matricula 'Pendiente Firma' con mas de estos dias se informa al Director/a
POCAS_VACANTES = 5         # un curso con esta cantidad de vacantes o menos se informa como "con pocas vacantes"
TIPOS = ("uatp", "director")


def semana_clave(fecha) -> str:
    """Semana ISO 'YYYY-Www' (el anio es el ISO, no el calendario)."""
    if isinstance(fecha, datetime):
        fecha = fecha.date()
    iso = fecha.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def dia_clave(fecha) -> str:
    """Clave anti-repeticion por dia de envio: fecha compacta 'YYYYMMDD' (8 caracteres, cabe en informe_envio.semana varchar(8);
    no colisiona con las filas semanales antiguas 'YYYY-Www'). `fecha` es la fecha local America/Santiago."""
    if isinstance(fecha, datetime):
        fecha = fecha.date()
    return fecha.strftime("%Y%m%d")
def toca_enviar(ahora_local: datetime, dia_semana, hora: int, ya_enviado: bool) -> bool:
    """True en cualquiera de los dias configurados (`dia_semana`: un entero o una coleccion de enteros, 0 = lunes), desde la hora
    configurada y si ese dia aun no se envio. Con `>=` un reinicio o un retraso el mismo dia igual envia una sola vez
    (lo garantiza el registro por dia, `dia_clave`). Con un solo dia sale una vez por semana, como antes."""
    dias = (dia_semana,) if isinstance(dia_semana, int) else tuple(dia_semana)
    return (not ya_enviado) and ahora_local.weekday() in dias and ahora_local.hour >= hora
def colegios_en_rojo(filas: list) -> list:
    """Colegios con semaforo rojo que deben cumplir el proceso, con su accion sugerida."""
    return [{"id_establecimiento": f.get("id_establecimiento"), "rbd": f.get("rbd"), "nombre": f.get("nombre"),
             "accion_sugerida": f.get("accion_sugerida") or ""}
            for f in filas if f.get("semaforo") == rpp.SEM_ROJO and f.get("requiere_proceso")]


def _ref(f: dict) -> dict:
    return {"rbd": f.get("rbd"), "nombre": f.get("nombre")}


def cursos_pocas_vacantes(estructura: list, ocupacion: dict, umbral: int = POCAS_VACANTES) -> list:
    """Cursos de la estructura con capacidad registrada y vacantes <= umbral. Solo etiqueta y numeros.
    `ocupacion` es {(tipo, grado, letra): (matriculados, por confirmar)}."""
    salida = []
    for c in estructura:
        cap = c.get("capacidad_autorizada")
        if cap is None:
            continue
        mat = ocupacion.get((c.get("cod_tipo_ensenanza"), c.get("cod_grado"), (c.get("letra") or "").upper()), (0, 0))[0]
        vacantes = int(cap) - int(mat)
        if vacantes <= umbral:
            salida.append({"curso": c.get("curso_etiqueta") or f"{c.get('cod_grado')}{c.get('letra') or ''}",
                           "capacidad": int(cap), "matriculados": int(mat), "vacantes": vacantes})
    return salida


def construir_resumen_uatp(resumen: dict, previas: dict = None) -> dict:
    """Resumen para UATP y TI desde monitoreo_slep: totales, colegios en rojo, sin estructura confirmada y sin iniciar."""
    filas = resumen.get("colegios") or []
    requieren = [f for f in filas if f.get("requiere_proceso")]
    proyectados = sum(int(f.get("proyectados") or 0) for f in requieren)
    matriculados = sum(int(f.get("matriculados_proyeccion") or 0) for f in requieren)
    return {
        "anio": resumen.get("anio"),
        "proyectados": proyectados,
        "matriculados": matriculados,
        "pct_avance": round(matriculados * 100.0 / proyectados, 1) if proyectados else None,
        "pendientes_firma": sum(int(f.get("pendientes_firma") or 0) for f in requieren),
        "nuevos_sae_sin_matricular": sum(int(f.get("nuevos_sae_pendientes") or 0) for f in requieren),
        "por_confirmar": sum(int(f.get("por_confirmar") or 0) for f in requieren),
        "totales": rve.totales_por_grupo(filas),
        "colegios_total": len(requieren),
        "colegios_activos": sum(1 for f in requieren if f.get("estado") == "activo"),
        "colegios_rojo": colegios_en_rojo(filas),
        "sin_estructura_confirmada": [_ref(f) for f in requieren if not f.get("estructura_confirmada")],
        "sin_iniciar": [_ref(f) for f in requieren if f.get("estado") == "no_iniciado"],
        "top_avance": top_avance(filas),
        "top_atencion": top_atencion(filas),
        "variacion": variacion(filas, previas),
    }


def construir_resumen_director(fila: dict, extra: dict) -> dict:
    """Datos del correo al Director/a de un colegio. `extra`: pendientes_firma_antiguos (conteo) y cursos_pocas_vacantes."""
    return {
        "nombre": fila.get("nombre"),
        "rbd": fila.get("rbd"),
        "estado": fila.get("estado"),
        "estructura_confirmada": bool(fila.get("estructura_confirmada")),
        "proyectados": int(fila.get("proyectados") or 0),
        "matriculados": int(fila.get("matriculados_proyeccion") or 0),
        "pct_avance": fila.get("pct_avance_proyectado"),
        "pendientes_firma": int(fila.get("pendientes_firma") or 0),
        "pendientes_firma_antiguos": int((extra or {}).get("pendientes_firma_antiguos") or 0),
        "nuevos_sae_sin_matricular": int(fila.get("nuevos_sae_pendientes") or 0),
        "cursos_sin_capacidad": int(fila.get("cursos_sin_capacidad") or 0),
        "cursos_pocas_vacantes": [{"curso": c["curso"], "vacantes": c["vacantes"]}
                                  for c in ((extra or {}).get("cursos_pocas_vacantes") or [])],
        "accion_sugerida": fila.get("accion_sugerida") or "",
        "por_confirmar": int(fila.get("por_confirmar") or 0),
        "variacion": (extra or {}).get("variacion"),
    }


# ------------------------------------------------------------------ variacion semanal, rankings y lista de verificacion
def variacion(filas: list, previas: dict = None, solo_proceso: bool = True):
    """Variacion respecto de la semana anterior para los colegios de `filas` que tienen foto previa en `previas`
    ({id_establecimiento: {proyectados, matriculados}}). None si no hay historial (la flecha se omite).
    Compara el mismo conjunto de colegios en ambas fechas, asi un colegio sin historial no distorsiona la cifra."""
    if not previas:
        return None
    comunes = [f for f in filas if f.get("id_establecimiento") in previas and (f.get("requiere_proceso") or not solo_proceso)]
    if not comunes:
        return None
    pro_ahora = sum(int(f.get("proyectados") or 0) for f in comunes)
    mat_ahora = sum(int(f.get("matriculados_proyeccion") or 0) for f in comunes)
    pro_prev = sum(int(previas[f["id_establecimiento"]].get("proyectados") or 0) for f in comunes)
    mat_prev = sum(int(previas[f["id_establecimiento"]].get("matriculados") or 0) for f in comunes)
    pct_ahora = round(mat_ahora * 100.0 / pro_ahora, 1) if pro_ahora else None
    pct_prev = round(mat_prev * 100.0 / pro_prev, 1) if pro_prev else None
    return {"delta_matriculados": mat_ahora - mat_prev, "pct_previo": pct_prev,
            "delta_pp": round(pct_ahora - pct_prev, 1) if pct_ahora is not None and pct_prev is not None else None}


def _fila_ranking(f: dict, motivo: str = "") -> dict:
    return {"rbd": f.get("rbd"), "nombre": f.get("nombre"), "semaforo": f.get("semaforo"), "motivo": motivo,
            "pct_avance": f.get("pct_avance_proyectado"), "proyectados": int(f.get("proyectados") or 0),
            "matriculados": int(f.get("matriculados_proyeccion") or 0)}


def top_avance(filas: list, n: int = 5) -> list:
    """Los n colegios con mas avance (misma regla que la Vista ejecutiva). Solo RBD, nombre y cifras."""
    por_id = {f.get("id_establecimiento"): f for f in filas}
    return [_fila_ranking(por_id[r["id_establecimiento"]]) for r in rve.ranking(filas, n)["mas_avance"]]


MOTIVOS_ATENCION = ((rve.NO_INICIADO, "No ha iniciado el proceso"), (rve.ACTIVO_SIN_FIRMAS, "Proceso activo sin firmas"),
                    (rve.SIN_CAPACIDAD, "Tiene cursos sin capacidad"))


def top_atencion(filas: list, n: int = 5) -> list:
    """Los n colegios que mas requieren atencion: sin iniciar, activos sin firmas o con cursos sin capacidad, en ese orden de
    prioridad y, dentro de cada motivo, de mayor a menor cantidad de proyectados. Solo RBD, nombre y cifras."""
    salida = []
    for codigo, motivo in MOTIVOS_ATENCION:
        grupo = [f for f in filas if f.get("requiere_proceso") and rve.etiqueta_estado(f)[0] == codigo]
        grupo.sort(key=lambda f: (-(int(f.get("proyectados") or 0)), f.get("nombre") or ""))
        for f in grupo:
            m = f"{int(f.get('cursos_sin_capacidad') or 0)} curso(s) sin capacidad" if codigo == rve.SIN_CAPACIDAD else motivo
            salida.append(_fila_ranking(f, m))
    return salida[:n]


def checklist_director(d: dict, enlaces: dict) -> list:
    """Lista de verificacion del Director/a: [(estado, texto, enlace, etiqueta)] con estado 'ok' | 'mal' | 'aviso'.
    `enlaces` trae las URL de las pantallas que resuelven cada pendiente (claves: cursos, revision, matriculas, oferta)."""
    items = []
    if d.get("estructura_confirmada"):
        items.append(("ok", "La estructura de cursos y cupos del año está confirmada."))
    else:
        items.append(("mal", "La estructura de cursos y cupos del año aún no está confirmada.", enlaces.get("cursos"),
                      "Confirmar cursos y cupos"))
    if d.get("estado") == "activo":
        items.append(("ok", "El proceso de matrícula está activado en su establecimiento."))
    else:
        items.append(("mal", "El proceso de matrícula aún no está activado en su establecimiento.", enlaces.get("revision"),
                      "Revisar y activar el proceso"))
    antiguos = int(d.get("pendientes_firma_antiguos") or 0)
    total = int(d.get("pendientes_firma") or 0)
    if antiguos:
        items.append(("aviso", f"Pendientes de firma: {total}, de ellos {antiguos} con más de {DIAS_PENDIENTE_FIRMA} días. "
                               "Use el filtro «Pendientes de firma» de Admisión Escolar.", enlaces.get("matriculas"),
                      "Ver pendientes de firma"))
    else:
        items.append(("ok", f"Pendientes de firma: {total}; ninguno con más de {DIAS_PENDIENTE_FIRMA} días."))
    sae = int(d.get("nuevos_sae_sin_matricular") or 0)
    if sae:
        items.append(("aviso", f"Nuevos del SAE sin matricular: {sae}.", enlaces.get("matriculas"), "Ir a Admisión Escolar"))
    else:
        items.append(("ok", "No hay nuevos del SAE sin matricular."))
    sin_cap = int(d.get("cursos_sin_capacidad") or 0)
    pocas = d.get("cursos_pocas_vacantes") or []
    if sin_cap:
        items.append(("mal", f"Cursos sin capacidad registrada: {sin_cap}.", enlaces.get("cursos"), "Registrar capacidad"))
    if pocas:
        items.append(("aviso", "Cursos con pocas vacantes: " + ", ".join(f"{c['curso']} ({c['vacantes']})" for c in pocas) + ".",
                      enlaces.get("oferta"), "Ver oferta educativa"))
    if not sin_cap and not pocas:
        items.append(("ok", "Todos los cursos tienen capacidad registrada y vacantes disponibles."))
    return items