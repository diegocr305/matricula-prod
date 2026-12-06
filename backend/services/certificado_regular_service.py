"""Certificado de alumno regular: regla de emision por colegio y ano, configuracion y envio por correo (steering 25).

Las reglas puras viven en reglas_certificado_regular.py. Aqui solo se lee/escribe la tabla
matriculas.certificado_regular_config y se lee el hito `inicio_clases` del calendario. Sin la migracion
(apply_certificado_regular_migration.py) todo sigue funcionando con los valores por defecto.
"""
import logging
from datetime import date
from typing import Optional

from fastapi import HTTPException

import calendario_escolar as cal
import reglas_certificado_regular as regla
from config import CERTIFICADO_ENVIO_AUTOMATICO
from database import get_db_connection
from reglas_correo_estado import correo_valido
from services.modulo_academico import existe_tabla

logger = logging.getLogger(__name__)
TABLA = "certificado_regular_config"
MIGRACION = "apply_certificado_regular_migration.py"
TIPO_AUDITORIA = "envio_certificado"


def _iso(d) -> Optional[str]:
    return d.isoformat() if d else None


def leer_config(cur, id_establecimiento: int, anio: int) -> dict:
    """Configuracion del colegio para el ano; valores por defecto si no hay fila o no hay tabla."""
    defecto = {"configurado": False, "fecha_habilitacion": None, "antes_de_inicio": regla.ANTES_CERTIFICADO_MATRICULA,
               "envio_automatico": None}
    if not id_establecimiento or not existe_tabla(cur, TABLA):
        return defecto
    cur.execute("SELECT fecha_habilitacion, antes_de_inicio, envio_automatico FROM matriculas.certificado_regular_config "
                "WHERE id_establecimiento = %s AND anio = %s", (id_establecimiento, anio))
    f = cur.fetchone()
    if not f:
        return defecto
    return {"configurado": True, "fecha_habilitacion": f[0], "antes_de_inicio": f[1], "envio_automatico": bool(f[2])}


def leer_inicio_clases(cur, id_establecimiento: int, anio: int) -> Optional[date]:
    """Hito inicio_clases del calendario del ano para el regimen del colegio; None si no hay calendario."""
    from services import calendario_service as cs
    try:
        if not existe_tabla(cur, "calendario_periodo") or not existe_tabla(cur, "colegio_regimen"):
            return None
        reg = cs.leer_regimen(cur, id_establecimiento, anio)
        periodos, _ = cs.leer_datos_regionales(cur, anio)
        inicio, _fin = cal._limites_de_clases(periodos, reg["regimen"], reg["con_jec"], reg["epja"])
        return inicio
    except Exception as e:  # el certificado no debe caerse por el calendario
        logger.warning("No se pudo leer el inicio de clases (colegio %s, ano %s): %s", id_establecimiento, anio, e)
        return None


def evaluar_en_cursor(cur, id_establecimiento: int, anio: int, hoy: Optional[date] = None) -> dict:
    cfg = leer_config(cur, id_establecimiento, anio)
    inicio = leer_inicio_clases(cur, id_establecimiento, anio)
    ev = regla.evaluar(int(anio), hoy or date.today(), inicio, cfg["fecha_habilitacion"], cfg["antes_de_inicio"])
    ev["inicio_clases_calendario"] = inicio
    ev["config"] = cfg
    return ev


def serializar(ev: dict) -> dict:
    cfg = ev["config"]
    return {
        "variante": ev["variante"], "mensaje": ev["mensaje"], "aviso": ev["aviso"], "fuente": ev["fuente"],
        "habilitado_desde": _iso(ev["habilitado_desde"]), "inicio_clases_calendario": _iso(ev["inicio_clases_calendario"]),
        "configurado": cfg["configurado"], "fecha_habilitacion_colegio": _iso(cfg["fecha_habilitacion"]),
        "antes_de_inicio": cfg["antes_de_inicio"],
        "envio_automatico": envio_automatico_efectivo(cfg),
        "envio_automatico_por_entorno": cfg["envio_automatico"] is None and CERTIFICADO_ENVIO_AUTOMATICO,
    }


def envio_automatico_efectivo(cfg: dict) -> bool:
    """La configuracion del colegio manda; sin fila se usa la bandera de entorno (apagada por defecto)."""
    if cfg.get("envio_automatico") is None:
        return bool(CERTIFICADO_ENVIO_AUTOMATICO)
    return bool(cfg["envio_automatico"])


def estado(id_establecimiento: int, anio: int, hoy: Optional[date] = None) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return serializar(evaluar_en_cursor(cur, id_establecimiento, anio, hoy))
    finally:
        cur.close()
        conn.close()


def aplicar_regla(datos: dict, tipo: str, hoy: Optional[date] = None) -> Optional[dict]:
    """Aplica la regla al certificado de MATRICULA: 409 si el colegio bloquea antes del inicio de clases; marca
    `certificado_variante` en `datos` si corresponde el certificado de matricula anticipado. Devuelve la evaluacion
    serializada (o None si el tipo no esta afectado)."""
    if tipo != regla.TIPO_AFECTADO or not datos.get("id_establecimiento") or not datos.get("anio"):
        return None
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        ev = evaluar_en_cursor(cur, datos.get("id_establecimiento"), datos.get("anio"), hoy)
    finally:
        cur.close()
        conn.close()
    if ev["variante"] == regla.VARIANTE_BLOQUEADA:
        raise HTTPException(status_code=409, detail=ev["mensaje"])
    if ev["variante"] == regla.VARIANTE_ANTICIPADA:
        datos["certificado_variante"] = regla.VARIANTE_ANTICIPADA
        if ev["habilitado_desde"]:
            datos["alumno_regular_desde"] = ev["habilitado_desde"].strftime("%d/%m/%Y")
    return serializar(ev)


def guardar_config(id_establecimiento: int, anio: int, fecha_habilitacion: Optional[date], antes_de_inicio: str,
                   envio_automatico: bool, id_usuario) -> dict:
    try:
        politica = regla.validar_politica(antes_de_inicio)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if fecha_habilitacion and fecha_habilitacion.year != int(anio):
        raise HTTPException(status_code=422, detail="La fecha de habilitación debe estar dentro del año escolar indicado.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, TABLA):
            raise HTTPException(status_code=503, detail=f"Falta aplicar la migración {MIGRACION}.")
        cur.execute("SELECT 1 FROM matriculas.establecimiento WHERE id_establecimiento = %s", (id_establecimiento,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="El establecimiento no existe.")
        cur.execute(
            "INSERT INTO matriculas.certificado_regular_config "
            "(id_establecimiento, anio, fecha_habilitacion, antes_de_inicio, envio_automatico, actualizado_por, actualizado_en) "
            "VALUES (%s, %s, %s, %s, %s, %s, now()) "
            "ON CONFLICT (id_establecimiento, anio) DO UPDATE SET fecha_habilitacion = EXCLUDED.fecha_habilitacion, "
            "antes_de_inicio = EXCLUDED.antes_de_inicio, envio_automatico = EXCLUDED.envio_automatico, "
            "actualizado_por = EXCLUDED.actualizado_por, actualizado_en = now()",
            (id_establecimiento, anio, fecha_habilitacion, politica, bool(envio_automatico), id_usuario))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close()
        conn.close()
    return estado(id_establecimiento, anio)


# ------------------------------------------------------------------ envio por correo
def normalizar_destinatarios(destinatarios, titular: Optional[str] = None, automatico: bool = False) -> list:
    """Lista de correos validos, sin repetidos (sin distinguir mayusculas). 422 si alguno es invalido.
    Con envio automatico activo se agrega el correo registrado del titular (si es valido)."""
    salida, vistos = [], set()
    for c in list(destinatarios or []):
        c = str(c or "").strip()
        if not c:
            continue
        if not correo_valido(c):
            raise HTTPException(status_code=422, detail=f"El correo '{c}' no es válido.")
        if c.lower() not in vistos:
            vistos.add(c.lower())
            salida.append(c)
    if automatico and titular and correo_valido(titular) and titular.strip().lower() not in vistos:
        salida.append(titular.strip())
    if regla.excede_tope_destinatarios(salida):
        raise HTTPException(status_code=422, detail=regla.mensaje_tope_destinatarios())
    return salida


def ya_enviado_hoy(id_matricula: int, tipo: str, correo: str) -> bool:
    """True si la bitacora ya registra un envio correcto de este certificado a ese correo hoy."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT 1 FROM auditoria_exportacion WHERE tipo_exportacion = %s AND fecha::date = CURRENT_DATE "
            "AND filtros->>'id_matricula' = %s AND filtros->>'tipo' = %s AND filtros->>'resultado' = 'enviado' "
            "AND filtros->'destinatarios' ? %s LIMIT 1", (TIPO_AUDITORIA, str(id_matricula), tipo, correo.lower()))
        return cur.fetchone() is not None
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()
        conn.close()


def registrar_envio(usuario: dict, id_establecimiento, id_matricula: int, tipo: str, destinatarios: list,
                    resultado: str, automatico: bool) -> None:
    """Bitacora: quien, cuando (fecha de la fila), a que correos y si salio. Usa auditoria_exportacion."""
    from services.auditoria_exportacion_service import registrar_exportacion
    registrar_exportacion(
        usuario, TIPO_AUDITORIA, "correo", id_establecimiento,
        {"id_matricula": id_matricula, "tipo": tipo, "destinatarios": [d.lower() for d in destinatarios],
         "resultado": resultado, "automatico": automatico},
        len(destinatarios))


def enviar_y_registrar(datos: dict, tipo: str, destinatarios: list, pdf_bytes: bytes, titulo_pdf: str,
                       codigo: str, usuario: dict, automatico: bool) -> None:
    """Envia por correo (plantilla institucional y limitador) y deja el registro. Pensado para BackgroundTasks."""
    from services.email_service import enviar_certificado_matricula
    ok, mensaje = enviar_certificado_matricula(destinatarios, pdf_bytes, titulo_pdf, datos, codigo)
    registrar_envio(usuario, datos.get("id_establecimiento"), datos.get("id_matricula"), tipo, destinatarios,
                    "enviado" if ok else f"error: {str(mensaje)[:120]}", automatico)
