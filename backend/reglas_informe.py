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


def toca_enviar(ahora_local: datetime, dia_semana: int, hora: int, ya_enviado: bool) -> bool:
    """True solo el dia configurado, desde la hora configurada y si la semana aun no se envio.
    Con `>=` un reinicio o un retraso el mismo dia igual envia una sola vez (lo garantiza el registro semanal)."""
    return (not ya_enviado) and ahora_local.weekday() == dia_semana and ahora_local.hour >= hora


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


def construir_resumen_uatp(resumen: dict) -> dict:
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
    }
