"""Informes semanales por correo del proceso de matricula (UATP/TI y Director/a). Solo conteos: sin RUN ni nombres de alumnos.
Cada informe se envia una vez por semana ISO (tabla informe_envio, UNIQUE tipo + colegio + semana: el claim se hace con
INSERT ... ON CONFLICT DO NOTHING). Apagados por defecto (INFORME_UATP_ACTIVO / INFORME_DIRECTOR_ACTIVO). Todo correo sale
por correo_limitador.enviar con email_html.construir_correo (ver email_service.enviar_informe_*).
Sin la tabla (apply_foto_diaria_migration.py sin aplicar) no se envia nada y se avisa una sola vez en el log."""
import logging
from datetime import datetime, date, timedelta
from typing import Optional

import config
import roles
import reglas_informe as ri
from database import get_db_connection
from reglas_vista_ejecutiva import anio_admision_vigente
from services import aviso_service, email_service, foto_diaria_service, proyeccion_service
from services.modulo_academico import existe_tabla

log = logging.getLogger("uvicorn.error")
TABLA = "informe_envio"
ZONA = "America/Santiago"
_aviso_sin_tabla = {"hecho": False}


class InformeNoDisponible(Exception):
    """Falta la tabla, el SMTP o los destinatarios: el router lo traduce a 503."""


def ahora_local() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(ZONA))
    except Exception:  # sin base de zonas horarias (tzdata): se usa la hora del servidor
        return datetime.now()


# ------------------------------------------------------------------ enlaces
def enlace_vista(anio: int) -> str:
    return f"{config.FRONTEND_URL}/vista-ejecutiva?anio={anio}"


def enlaces_director(anio: int) -> dict:
    """Pantallas que resuelven cada pendiente del Director/a. Admision Escolar (/matriculas) no lee parametros de URL: se enlaza
    la pantalla y el correo indica el filtro a usar."""
    base = config.FRONTEND_URL
    return {"cursos": f"{base}/proceso-anual?paso=cursos&anio={anio}", "revision": enlace_director(anio),
            "matriculas": f"{base}/matriculas", "oferta": f"{base}/oferta"}


def enlace_director(anio: int) -> str:
    return f"{config.FRONTEND_URL}/proceso-anual?paso=revision&anio={anio}"


# ------------------------------------------------------------------ destinatarios
def destinatarios_uatp(cur) -> list:
    """Correos de usuarios activos con rol UATP o admin_slep (sin repetidos)."""
    cur.execute("SELECT email_institucional FROM matriculas.usuario "
                "WHERE activo = true AND lower(rol) IN ('uatp', 'admin_slep') AND email_institucional IS NOT NULL")
    vistos, salida = set(), []
    for (correo,) in cur.fetchall():
        c = (correo or "").strip()
        if c and c.lower() not in vistos:
            vistos.add(c.lower())
            salida.append(c)
    return salida


def destinatarios_director(cur, id_est: int) -> list:
    """Correos de los accesos activos con rol Colegio (Director/a) del establecimiento."""
    vistos, salida = set(), []
    for d in aviso_service.destinatarios_colegio(cur, id_est, [roles.COLEGIO]):
        c = (d.get("correo") or "").strip()
        if c and c.lower() not in vistos:
            vistos.add(c.lower())
            salida.append(c)
    return salida


# ------------------------------------------------------------------ datos
def _pendientes_antiguos(cur, id_est: int, anio: int) -> int:
    """Conteo (sin personas) de matriculas 'Pendiente Firma' con mas de DIAS_PENDIENTE_FIRMA dias."""
    limite = date.today() - timedelta(days=ri.DIAS_PENDIENTE_FIRMA)
    cur.execute("SELECT COUNT(*) FROM matriculas.matricula WHERE id_establecimiento = %s AND anio_escolar = %s "
                "AND estado = 'Pendiente Firma' AND fecha_matricula IS NOT NULL AND fecha_matricula <= %s",
                (id_est, anio, limite))
    return int(cur.fetchone()[0] or 0)


def _pocas_vacantes(cur, id_est: int, anio: int) -> list:
    from services import proceso_anual_service as pas
    return ri.cursos_pocas_vacantes(pas._estructura(cur, id_est, anio), pas._ocupacion_por_curso_letra(cur, id_est, anio))


def datos_director(cur, id_est: int, anio: int, fila: Optional[dict] = None) -> Optional[dict]:
    """Datos del correo al Director/a (None si el colegio no figura en el monitoreo)."""
    if fila is None:
        filas = proyeccion_service.monitoreo_slep(anio, id_est)["colegios"]
        fila = next((f for f in filas if f.get("id_establecimiento") == id_est), None)
        if fila is None:
            return None
    extra = {"pendientes_firma_antiguos": _pendientes_antiguos(cur, id_est, anio),
             "variacion": ri.variacion([fila], foto_diaria_service.fotos_previas(cur, anio), solo_proceso=False),
             "cursos_pocas_vacantes": _pocas_vacantes(cur, id_est, anio)}
    return ri.construir_resumen_director(fila, extra)


# ------------------------------------------------------------------ registro semanal (anti-repeticion)
def tabla_disponible(cur) -> bool:
    return existe_tabla(cur, TABLA)


def ya_enviado(cur, tipo: str, id_est: int, semana: str) -> bool:
    cur.execute("SELECT 1 FROM matriculas.informe_envio WHERE tipo = %s AND id_establecimiento = %s AND semana = %s",
                (tipo, id_est, semana))
    return cur.fetchone() is not None


def reclamar(cur, tipo: str, id_est: int, semana: str) -> Optional[int]:
    """Reserva el envio de la semana. None si ya estaba reservado o enviado (otro barrido, reinicio, otro worker)."""
    cur.execute("INSERT INTO matriculas.informe_envio (tipo, id_establecimiento, semana, resultado) VALUES (%s, %s, %s, 'enviando') "
                "ON CONFLICT (tipo, id_establecimiento, semana) DO NOTHING RETURNING id", (tipo, id_est, semana))
    fila = cur.fetchone()
    return fila[0] if fila else None


def liberar(cur, id_claim: int) -> None:
    cur.execute("DELETE FROM matriculas.informe_envio WHERE id = %s", (id_claim,))


def cerrar(cur, id_claim: int, destinatarios: int, resultado: str) -> None:
    cur.execute("UPDATE matriculas.informe_envio SET destinatarios = %s, resultado = %s, enviado_en = now() WHERE id = %s",
                (destinatarios, resultado, id_claim))


# ------------------------------------------------------------------ envios
def _excel_uatp(datos: dict) -> bytes:
    buffer, _ = proyeccion_service.generar_excel_monitoreo(
        datos, {"usuario": "Informe semanal", "emitido": datetime.now().strftime("%d-%m-%Y %H:%M")})
    return buffer.getvalue()


def _enviar_a_uatp(cur, anio: int) -> int:
    """Calcula y envia el informe a UATP + TI. Devuelve cuantos correos salieron. No toca el registro semanal."""
    destinos = destinatarios_uatp(cur)
    if not destinos:
        raise InformeNoDisponible("No hay usuarios UATP ni TI activos con correo.")
    datos = proyeccion_service.monitoreo_slep(anio)
    resumen = ri.construir_resumen_uatp(datos, foto_diaria_service.fotos_previas(cur, anio))
    excel = _excel_uatp(datos)
    return email_service.enviar_informe_uatp(destinos, resumen, excel, anio, enlace_vista(anio))


def enviar_uatp_ahora(anio: Optional[int] = None) -> dict:
    """Boton de TI: envia ya, aunque INFORME_UATP_ACTIVO sea false, sin consumir el claim semanal."""
    if not (config.EMAIL_REMITENTE and config.PASSWORD_APP):
        raise InformeNoDisponible("El correo (SMTP) no esta configurado en el servidor.")
    anio = anio or anio_admision_vigente(_info_anios())
    conn = get_db_connection()
    try:
        n = _enviar_a_uatp(conn.cursor(), anio)
    finally:
        conn.close()
    if n == 0:
        raise InformeNoDisponible("No se pudo enviar ningun correo; revise el registro del servidor.")
    return {"anio": anio, "destinatarios": n}


def vista_previa_director(id_est: int, anio: Optional[int] = None) -> Optional[dict]:
    """HTML y texto del correo al Director/a de un colegio, sin enviar nada. None si el colegio no figura."""
    anio = anio or anio_admision_vigente(_info_anios())
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        datos = datos_director(cur, id_est, anio)
        if datos is None:
            return None
        n = len(destinatarios_director(cur, id_est))
    finally:
        conn.close()
    msg = email_service.armar_informe_director(["vista-previa@slepvalparaiso.cl"], datos, anio, enlace_director(anio),
                                              enlaces=enlaces_director(anio))
    cuerpo = msg.get_body(("html",))
    plano = msg.get_body(("plain",))
    return {"asunto": msg["Subject"], "html": cuerpo.get_content() if cuerpo else "",
            "texto": plano.get_content() if plano else "", "destinatarios_cantidad": n}


def _info_anios():
    from services.matricula_service import info_anios_matricula
    return info_anios_matricula()


def enviar_semanal(ahora: Optional[datetime] = None) -> dict:
    """Barrido horario. Envia el informe de la semana (UATP y/o Directores) si las banderas estan activas y toca por dia/hora.
    Nunca repite el mismo dia de envio. Devuelve conteos."""
    resultado = {"uatp": 0, "directores": 0, "colegios": 0}
    if not (config.INFORME_UATP_ACTIVO or config.INFORME_DIRECTOR_ACTIVO):
        return resultado
    ahora = ahora or ahora_local()
    if not ri.toca_enviar(ahora, config.INFORME_DIAS_SEMANA, config.INFORME_HORA, False):
        return resultado
    semana = ri.dia_clave(ahora)  # un envio por dia configurado (clave YYYYMMDD en la columna `semana`)
    anio = anio_admision_vigente(_info_anios())
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        if not tabla_disponible(cur):
            if not _aviso_sin_tabla["hecho"]:
                _aviso_sin_tabla["hecho"] = True
                log.warning("[INFORMES] Falta la tabla informe_envio: aplique apply_foto_diaria_migration.py. No se envia nada.")
            return resultado
        if config.INFORME_UATP_ACTIVO:
            resultado["uatp"] = _semanal_uatp(conn, cur, semana, anio)
        if config.INFORME_DIRECTOR_ACTIVO:
            r = _semanal_directores(conn, cur, semana, anio)
            resultado["directores"], resultado["colegios"] = r
    finally:
        conn.close()
    return resultado


def _semanal_uatp(conn, cur, semana: str, anio: int) -> int:
    id_claim = reclamar(cur, "uatp", 0, semana)
    conn.commit()
    if id_claim is None:
        return 0
    try:
        n = _enviar_a_uatp(cur, anio)
    except Exception as e:
        log.warning("[INFORMES] UATP: %s", e)
        n = 0
    if n:
        cerrar(cur, id_claim, n, "enviado")
    else:
        liberar(cur, id_claim)  # fallo total: se reintenta en la hora siguiente
    conn.commit()
    return n


def _semanal_directores(conn, cur, semana: str, anio: int) -> tuple:
    filas = [f for f in proyeccion_service.monitoreo_slep(anio)["colegios"] if f.get("requiere_proceso")]
    correos, colegios = 0, 0
    for fila in filas:
        id_est = fila["id_establecimiento"]
        try:
            if ya_enviado(cur, "director", id_est, semana):
                continue
            destinos = destinatarios_director(cur, id_est)
            if not destinos:
                continue
            id_claim = reclamar(cur, "director", id_est, semana)
            conn.commit()
            if id_claim is None:
                continue
            try:
                datos = datos_director(cur, id_est, anio, fila)
                n = email_service.enviar_informe_director(destinos, datos, anio, enlace_director(anio), enlaces_director(anio))
            except Exception as e:
                log.warning("[INFORMES] colegio %s: %s", id_est, e)
                n = 0
            if n:
                cerrar(cur, id_claim, n, "enviado")
                correos += n
                colegios += 1
            else:
                liberar(cur, id_claim)
            conn.commit()
        except Exception as e:
            conn.rollback()
            log.warning("[INFORMES] colegio %s: %s", id_est, e)
    return correos, colegios
