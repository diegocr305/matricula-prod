"""Reglas del procedimiento de baja por ausencia prolongada — Res. Ex. N° 0432/2023 (modifica la Circular 30).

Lógica pura (sin BD), probada en tests/test_reglas_ausencia.py.

Procedimiento (días hábiles contados desde el primer día de ausencia injustificada continua):
  i)   > 20 días hábiles: contacto telefónico con padre, madre o apoderado.
  ii)  si no hubo contacto, dentro de 10 días hábiles: correo electrónico registrado o carta certificada.
  iii) sin respuesta en 10 días hábiles: al menos una visita domiciliaria.
  - Si en cualquier etapa se ubica al apoderado y no justifica: protocolo de vulneración de derechos y
    denuncia a Tribunales de Familia. NO procede la baja.
  - Si resultan inubicables: informe fundado, ratificado por la dirección, con medios de verificación.
  - Baja solo con >= 40 días hábiles de ausencia continua + las 3 gestiones sin contacto + informe.
Los contactos deben usar los datos oficiales del Registro de Matrícula. No es medida disciplinaria.
Nota: los días hábiles cuentan lunes a viernes menos FERIADOS (mantener la lista al día).
"""
from datetime import date, datetime, timedelta

DIAS_PRIMER_CONTACTO = 20
DIAS_ETAPA = 10
DIAS_BAJA = 40
MOTIVO_BAJA = "Baja por ausencia prolongada (Res. Ex. 0432/2023)"

# Feriados nacionales (irrenunciables y no laborables). Actualizar cada año.
FERIADOS = {
    date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 4), date(2026, 5, 1), date(2026, 5, 21),
    date(2026, 6, 21), date(2026, 6, 29), date(2026, 7, 16), date(2026, 8, 15), date(2026, 9, 18),
    date(2026, 9, 19), date(2026, 10, 12), date(2026, 10, 31), date(2026, 11, 1), date(2026, 12, 8),
    date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 3, 26), date(2027, 3, 27), date(2027, 5, 1), date(2027, 5, 21),
    date(2027, 6, 21), date(2027, 6, 29), date(2027, 7, 16), date(2027, 8, 15), date(2027, 9, 17),
    date(2027, 9, 18), date(2027, 9, 19), date(2027, 10, 11), date(2027, 10, 31), date(2027, 11, 1),
    date(2027, 12, 8), date(2027, 12, 25),
}


def _d(x):
    return x.date() if isinstance(x, datetime) else x


def es_habil(d: date) -> bool:
    return d.weekday() < 5 and d not in FERIADOS


def dias_habiles(desde: date, hasta: date) -> int:
    """Días hábiles desde `desde` (inclusive) hasta `hasta` (inclusive)."""
    desde, hasta = _d(desde), _d(hasta)
    if not desde or not hasta or hasta < desde:
        return 0
    n, d = 0, desde
    while d <= hasta:
        n += es_habil(d)
        d += timedelta(days=1)
    return n


def sumar_habiles(desde: date, n: int) -> date:
    """Fecha en que se cumple el día hábil número n contado desde `desde` (inclusive)."""
    d, cuenta = _d(desde), 0
    while True:
        if es_habil(d):
            cuenta += 1
            if cuenta >= n:
                return d
        d += timedelta(days=1)


def evaluar(fecha_inicio: date, gestiones: list, hoy: date) -> dict:
    """gestiones: [{tipo, fecha_hora, contacto_logrado, tiene_documento}] -> estado del procedimiento.

    Devuelve: dias_habiles, etapa, alerta (texto), nivel ('info'|'warning'|'danger'),
    plazo (fecha límite de la etapa actual), puede_dar_baja, faltantes (lista).
    """
    hoy = _d(hoy)
    dias = dias_habiles(fecha_inicio, hoy)
    por_tipo = {}
    for g in sorted(gestiones, key=lambda g: g["fecha_hora"]):
        por_tipo.setdefault(g["tipo"], []).append(g)
    contacto = next((g for g in gestiones if g.get("contacto_logrado") and g["tipo"] != "informe_direccion"), None)
    llamada, correo, visita = (por_tipo.get(t, [None])[0] for t in ("llamada", "correo_carta", "visita"))
    informe = next((g for g in por_tipo.get("informe_direccion", []) if g.get("tiene_documento")), None)
    r = {"dias_habiles": dias, "puede_dar_baja": False, "faltantes": [], "plazo": None,
         "fecha_20": sumar_habiles(fecha_inicio, DIAS_PRIMER_CONTACTO + 1),
         "fecha_40": sumar_habiles(fecha_inicio, DIAS_BAJA)}

    if contacto:
        return {**r, "etapa": "ubicado", "nivel": "danger",
                "alerta": "Se tomó contacto con el apoderado. Si no justifica la ausencia, aplique el protocolo de "
                          "vulneración de derechos y denuncie a Tribunales de Familia. NO procede la baja."}
    if dias <= DIAS_PRIMER_CONTACTO and not llamada:
        return {**r, "etapa": "observacion", "nivel": "info", "plazo": r["fecha_20"],
                "alerta": f"En observación: {dias} días hábiles de ausencia. Al superar {DIAS_PRIMER_CONTACTO} "
                          f"(el {r['fecha_20']:%d-%m-%Y}) debe llamar al apoderado."}
    if not llamada:
        return {**r, "etapa": "llamada", "nivel": "warning", "plazo": r["fecha_20"],
                "alerta": f"{dias} días hábiles de ausencia: llame al padre, madre o apoderado (paso i) usando "
                          "el teléfono del Registro de Matrícula y registre el resultado."}
    plazo_correo = sumar_habiles(r["fecha_20"], DIAS_ETAPA)
    if not correo:
        return {**r, "etapa": "correo_carta", "nivel": "warning", "plazo": plazo_correo,
                "alerta": f"Sin contacto telefónico: envíe correo al e-mail registrado o carta certificada al "
                          f"domicilio (paso ii) antes del {plazo_correo:%d-%m-%Y}."}
    plazo_visita = sumar_habiles(_d(correo["fecha_hora"]), DIAS_ETAPA + 1)
    if not visita:
        if _d(hoy) < plazo_visita:
            return {**r, "etapa": "esperando_respuesta", "nivel": "info", "plazo": plazo_visita,
                    "alerta": f"Esperando respuesta al correo/carta hasta el {plazo_visita:%d-%m-%Y}. Si no responde, "
                              "realice una visita domiciliaria (paso iii)."}
        return {**r, "etapa": "visita", "nivel": "warning", "plazo": plazo_visita,
                "alerta": "Sin respuesta al correo/carta: realice al menos una visita domiciliaria (paso iii) y "
                          "registre fecha y hora."}
    if not informe:
        return {**r, "etapa": "informe", "nivel": "warning",
                "alerta": "Gestiones sin contacto. Levante el informe fundado (nombre del estudiante y apoderado, "
                          "gestiones, medios usados, fecha y hora de la visita), ratificado por la dirección, y "
                          "adjúntelo."}
    if dias < DIAS_BAJA:
        return {**r, "etapa": "espera_40", "nivel": "info", "plazo": r["fecha_40"],
                "alerta": f"Procedimiento completo. La baja procede al cumplir {DIAS_BAJA} días hábiles de ausencia "
                          f"continua (el {r['fecha_40']:%d-%m-%Y}); hoy van {dias}."}
    return {**r, "etapa": "baja_procedente", "nivel": "danger", "puede_dar_baja": True,
            "alerta": f"Procede la baja excepcional: {dias} días hábiles de ausencia continua, gestiones "
                      "completas sin contacto e informe ratificado. Se registrará con el informe adjunto."}
