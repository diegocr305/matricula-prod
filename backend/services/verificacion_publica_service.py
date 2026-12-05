"""Verificacion publica de documentos y registro de certificados (steering 25, decisiones 9 y 12).

verificar_codigo() responde SIEMPRE con la misma forma: un codigo mal formado, inexistente o de un documento que
el registro no conoce devuelve el mismo cuerpo (no revela cual de los casos fue). Entrega datos minimos:
tipo, colegio, fecha de emision, estado, huella y, solo en certificados, las iniciales del alumno.
Un documento sensible muestra unicamente valido, estado y huella.
"""
import hashlib
import hmac
import logging
from typing import Optional

import reglas_documental as reglas
from database import get_db_connection
from services.modulo_academico import existe_tabla

logger = logging.getLogger(__name__)

MENSAJE_NO_VERIFICABLE = "No pudimos verificar este código. Revise que esté bien escrito."
_ETIQUETAS_CERTIFICADO = {
    "MATRICULA": "Certificado de matrícula",
    "RETIRO": "Certificado de retiro",
    "CAMBIO_CURSO": "Certificado de cambio de curso",
    "COMPROBANTE_INGRESO": "Comprobante de ingreso",
}


def respuesta_no_verificable() -> dict:
    return {"valido": False, "mensaje": MENSAJE_NO_VERIFICABLE}


def _etiqueta(tipo: str) -> str:
    return reglas.etiqueta_tipo(tipo) if reglas.tipo_valido(tipo) else _ETIQUETAS_CERTIFICADO.get(tipo, "Documento")


def iniciales(nombre_completo: str) -> str:
    """Iniciales de cada palabra del nombre (maximo 4): 'Ana Perez Soto' -> 'A.P.S.'."""
    partes = [p for p in str(nombre_completo or "").split() if p]
    return "".join(p[0].upper() + "." for p in partes[:4])


def _buscar_registro(codigo: str) -> Optional[tuple]:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, "documento_verificacion"):
            return None
        cur.execute("SELECT v.tipo, e.nombre, v.fecha_emision, v.estado, v.huella, v.sensible, v.iniciales "
                    "FROM matriculas.documento_verificacion v "
                    "LEFT JOIN matriculas.establecimiento e ON e.id_establecimiento = v.id_establecimiento "
                    "WHERE v.codigo = %s", (codigo,))
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def buscar_referencia(codigo: str) -> Optional[tuple]:
    """(ref_tipo, ref_id, tipo) del registro de un codigo RGM ya normalizado, o None. Para el verificador con RUT."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, "documento_verificacion"):
            return None
        cur.execute("SELECT ref_tipo, ref_id, tipo FROM matriculas.documento_verificacion WHERE codigo = %s", (codigo,))
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def fecha_emision(codigo: str):
    """Fecha de emision (date) de un codigo RGM ya normalizado, o None."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not existe_tabla(cur, "documento_verificacion"):
            return None
        cur.execute("SELECT fecha_emision FROM matriculas.documento_verificacion WHERE codigo = %s", (codigo,))
        f = cur.fetchone()
        return f[0] if f else None
    finally:
        cur.close()
        conn.close()


def _verificar_legado(id_matricula: int, hash_ingresado: str) -> Optional[dict]:
    """Codigos VLP-{id}-{hash} anteriores al registro: se recalcula la huella sin pedir RUT."""
    from services.documento_service import obtener_datos_bd
    datos = obtener_datos_bd(id_matricula)
    if not datos:
        return None
    hash_base = f"{datos['rut']}-{id_matricula}-SLEP{datos['anio']}"
    hash_real = hashlib.sha256(hash_base.encode("utf-8")).hexdigest()[:6].upper()
    if not hmac.compare_digest(hash_real, hash_ingresado):
        return None
    # El codigo VLP- tiene solo 24 bits: se confirma autenticidad y tipo, sin colegio ni iniciales del alumno.
    return {"valido": True, "estado": "vigente", "tipo": "Certificado emitido por el establecimiento",
            "fecha_emision": None, "huella": None, "sensible": False, "legado": True}


def verificar_codigo(codigo) -> dict:
    """Cuerpo publico para un codigo ingresado por una persona (o leido de un QR)."""
    legado = reglas.parsear_codigo_legado(codigo)
    if legado:
        return _verificar_legado(*legado) or respuesta_no_verificable()
    normal = reglas.normalizar_codigo(codigo)
    if not normal:
        return respuesta_no_verificable()
    fila = _buscar_registro(normal)
    if not fila:
        return respuesta_no_verificable()
    tipo, colegio, fecha, estado, huella, sensible, ini = fila
    if sensible:
        return {"valido": True, "estado": estado, "huella": (huella or "").strip() or None, "sensible": True}
    return {"valido": True, "estado": estado, "tipo": _etiqueta(tipo), "colegio": colegio,
            "fecha_emision": fecha.isoformat() if fecha else None, "huella": (huella or "").strip() or None,
            "iniciales": ini or None, "sensible": False}


def registrar_certificado(tipo: str, id_matricula: int, datos_alumno: dict) -> str:
    """Registra el certificado en documento_verificacion y devuelve su codigo RGM-XXXX-XXXX-XXXX. Si la migracion no
    esta aplicada o el registro falla, devuelve el codigo historico VLP-{id}-{hash} y la emision sigue (steering 25).
    Usa su propia conexion y transaccion: nunca contamina la del llamador."""
    from services import pdf_institucional as inst
    hash_base = f"{datos_alumno['rut']}-{id_matricula}-SLEP{datos_alumno['anio']}"
    legado = f"VLP-{id_matricula}-{hashlib.sha256(hash_base.encode('utf-8')).hexdigest()[:6].upper()}"
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            if not existe_tabla(cur, "documento_verificacion"):
                return legado
            # Reutiliza el codigo del mismo dia, matricula y tipo si los datos no cambiaron (misma huella).
            cur.execute("SELECT codigo, huella FROM matriculas.documento_verificacion WHERE ref_tipo = 'matricula' "
                        "AND ref_id = %s AND tipo = %s AND estado = 'vigente' AND fecha_emision = CURRENT_DATE "
                        "ORDER BY codigo LIMIT 1", (id_matricula, tipo))
            previo = cur.fetchone()
            if previo and (previo[1] or "").strip() == inst.huella_datos(datos_alumno, tipo, previo[0]):
                conn.rollback()
                return previo[0]
            codigo = reglas.generar_codigo_publico()
            huella = inst.huella_datos(datos_alumno, tipo, codigo)
            cur.execute(
                "INSERT INTO matriculas.documento_verificacion (codigo, tipo, id_establecimiento, fecha_emision, estado, huella, "
                "sensible, iniciales, ref_tipo, ref_id) SELECT %s, %s, m.id_establecimiento, CURRENT_DATE, 'vigente', %s, false, "
                "%s, 'matricula', m.id_matricula FROM matriculas.matricula m WHERE m.id_matricula = %s "
                "ON CONFLICT (codigo) DO NOTHING",
                (codigo, tipo, huella, iniciales(datos_alumno.get("nombre_completo")), id_matricula))
            if cur.rowcount == 1:
                conn.commit()
                return codigo
            conn.rollback()
            return legado
        finally:
            cur.close()
            conn.close()
    except Exception as exc:  # nunca rompe la emision del certificado
        logger.warning("No se pudo registrar el certificado en documento_verificacion: %s", type(exc).__name__)
        return legado
