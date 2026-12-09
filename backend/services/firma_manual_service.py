"""Firma manual (papel) de la matricula (steering 06 y 05). Ficha imprimible, registro con escaneo y descarga del escaneo.

Efecto al registrar (mismo que sync-matricula al llegar la firma digital, mas el paso a 'Activa'):
  estado_firma='Firmada', estado_renovacion='Firmada', metodo_firma='manual_papel', las 4 respuestas, y si la
  matricula estaba en 'Pendiente Firma' pasa a 'Activa'. Queda la ruta del escaneo y quien y cuando.
Errores de dato: 403, 404, 409, 413, 422 y 503 (migracion no aplicada); nunca 401."""
import logging
import uuid

from fastapi import HTTPException
from psycopg2.extras import Json

import reglas_firma_manual as reglas
import roles
from alcance_cursos import exigir_curso_en_alcance
from database import get_db_connection
from services import storage_service
from services.correo_estado_service import _columna_existe
from services.matricula_service import verificar_acceso_matricula_db

logger = logging.getLogger("firma_manual")

COLUMNAS_NUEVAS = ("ruta_documento_firma_manual", "firma_manual_por", "firma_manual_en")
SCRIPT_MIGRACION = "apply_firma_manual_migration.py"


def migracion_aplicada(cur) -> bool:
    try:
        return all(_columna_existe(cur, c) for c in COLUMNAS_NUEVAS)
    except Exception:
        return False


def _exigir_permiso(usuario: dict) -> None:
    if not roles.puede_registrar_firma_manual(usuario.get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede registrar firmas manuales.")


def _exigir_migracion(cur) -> None:
    if not migracion_aplicada(cur):
        raise HTTPException(
            status_code=503,
            detail=f"Firma manual no disponible: falta aplicar la migración {SCRIPT_MIGRACION}.")


_SQL_DATOS = """
    SELECT m.id_matricula, m.estado, m.estado_renovacion, m.estado_firma, m.anio_escolar, m.curso,
           m.id_establecimiento, est.nombre, est.rbd,
           e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno,
           a.rut_pasaporte, a.nombres, a.apellido_paterno, a.apellido_materno, a.correo_electronico, m.metodo_firma
    FROM matricula m
    JOIN estudiante e ON e.id_estudiante = m.id_estudiante
    JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento
    LEFT JOIN apoderado a ON a.id_apoderado = e.id_apoderado_principal
    WHERE m.id_matricula = %s"""


def _nombre(*partes) -> str:
    return " ".join(str(p).strip() for p in partes if p and str(p).strip())


def _datos(fila) -> dict:
    return {
        "id_matricula": fila[0], "estado": fila[1], "estado_renovacion": fila[2], "estado_firma": fila[3],
        "anio": fila[4], "curso": fila[5], "id_establecimiento": fila[6], "nombre_colegio": fila[7], "rbd": fila[8],
        "rut_alumno": fila[9], "nombre_alumno": _nombre(fila[10], fila[11], fila[12]),
        "rut_apoderado": fila[13] or "", "nombre_apoderado": _nombre(fila[14], fila[15], fila[16]),
        "correo_apoderado": fila[17] or "", "metodo_firma": fila[18] if len(fila) > 18 else None,
    }


def _cargar(cur, id_matricula: int, usuario: dict, bloquear: bool = False) -> dict:
    cur.execute(_SQL_DATOS + (" FOR UPDATE OF m" if bloquear else ""), (id_matricula,))
    fila = cur.fetchone()
    if not fila:
        raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
    datos = _datos(fila)
    # Perfiles de colegio: solo su establecimiento y, si estan acotados, solo sus cursos (se revalida con la fila bloqueada).
    if not roles.es_slep(usuario.get("rol")):
        if not usuario.get("id_establecimiento") or datos["id_establecimiento"] != usuario.get("id_establecimiento"):
            raise HTTPException(status_code=403, detail="No tiene permisos sobre matrículas de otro establecimiento.")
        exigir_curso_en_alcance(usuario, datos["anio"], datos["curso"])
    return datos


def generar_ficha(id_matricula: int, usuario: dict):
    """PDF de la ficha para firmar a mano. 409 si la matricula ya esta firmada o anulada."""
    _exigir_permiso(usuario)
    verificar_acceso_matricula_db(id_matricula, usuario)
    from services.pdf_ficha_firma_manual import generar_ficha_firma_manual_pdf
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        datos = _cargar(cur, id_matricula, usuario)
    finally:
        cur.close()
        conn.close()
    reglas.validar_firmable(datos["estado"], datos["estado_renovacion"], datos["estado_firma"], datos["metodo_firma"])
    return generar_ficha_firma_manual_pdf(datos), datos


def _ruta_respaldo(cur, id_matricula: int, id_documento: int) -> str:
    """Ruta de un respaldo (documento_matricula) vigente de ESA matricula; 422 si no corresponde."""
    try:
        cur.execute("SELECT ruta FROM matriculas.documento_matricula "
                    "WHERE id_documento = %s AND id_matricula = %s AND NOT anulado", (id_documento, id_matricula))
        fila = cur.fetchone()
    except Exception as e:
        raise HTTPException(status_code=422, detail="No se pudo leer el documento adjunto indicado.") from e
    if not fila or not fila[0]:
        raise HTTPException(status_code=422, detail="El documento indicado no corresponde a esta matrícula o está anulado.")
    reglas.extension_escaneo(fila[0])
    return fila[0]


def registrar(id_matricula: int, respuestas: dict, contenido: bytes, nombre_archivo: str, usuario: dict,
              id_documento: int = None) -> dict:
    """Registra la firma en papel. `respuestas` ya validada por reglas.validar_respuestas.
    El escaneo viene como archivo nuevo O como `id_documento` de un respaldo ya adjunto a la matricula (no ambos)."""
    _exigir_permiso(usuario)
    reglas.validar_fuente_escaneo(contenido, id_documento)
    ext = None
    if id_documento is None:
        ext = reglas.extension_escaneo(nombre_archivo)
        storage_service.validar_tamano_archivo(contenido, nombre_archivo or "escaneo")
    verificar_acceso_matricula_db(id_matricula, usuario)

    conn = get_db_connection()
    cur = conn.cursor()
    clave = None
    try:
        _exigir_migracion(cur)
        datos = _cargar(cur, id_matricula, usuario, bloquear=True)
        reglas.validar_firmable(datos["estado"], datos["estado_renovacion"], datos["estado_firma"], datos["metodo_firma"])
        nuevo_estado = reglas.estado_resultante(datos["estado"])

        if id_documento is not None:
            ruta = _ruta_respaldo(cur, id_matricula, id_documento)  # se referencia: no se copia ni se borra
        else:
            clave = f"firmas_manuales/firma_mat_{id_matricula}_{uuid.uuid4().hex[:8]}{ext}"
            storage_service.guardar_archivo(contenido, clave, content_type=reglas.CONTENT_TYPES[ext])
            ruta = clave

        id_usuario = usuario.get("id_usuario")
        cur.execute(
            """UPDATE matricula
               SET estado = %s, estado_firma = 'Firmada', estado_renovacion = 'Firmada', metodo_firma = %s,
                   opcion_religion = %s, acepta_compromiso = %s, autoriza_entrevista = %s, autoriza_imagen = %s,
                   ruta_documento_firma_manual = %s, firma_manual_por = %s, firma_manual_en = now(),
                   id_usuario_ejecutor = COALESCE(%s, id_usuario_ejecutor)
               WHERE id_matricula = %s""",
            (nuevo_estado, reglas.METODO_FIRMA_MANUAL, respuestas["opcion_religion"], respuestas["acepta_compromiso"],
             respuestas["autoriza_entrevista"], respuestas["autoriza_imagen"], ruta, id_usuario, id_usuario, id_matricula))

        _registrar_en_firma_matricula(cur, datos, respuestas)
        conn.commit()
        return {
            "mensaje": "Firma manual registrada.", "id_matricula": id_matricula, "estado": nuevo_estado,
            "estado_firma": "Firmada", "estado_renovacion": "Firmada", "metodo_firma": reglas.METODO_FIRMA_MANUAL,
        }
    except HTTPException:
        conn.rollback()
        _borrar_huerfano(clave)
        raise
    except Exception as e:
        conn.rollback()
        _borrar_huerfano(clave)
        logger.exception("Error registrando firma manual de la matricula %s", id_matricula)
        raise HTTPException(status_code=500, detail="No se pudo registrar la firma manual.") from e
    finally:
        cur.close()
        conn.close()


def _borrar_huerfano(clave) -> None:
    if clave:
        try:
            storage_service.eliminar_archivo(clave)
        except Exception:
            logger.warning("No se pudo borrar el escaneo huérfano %s", clave)


def _registrar_en_firma_matricula(cur, datos: dict, respuestas: dict) -> None:
    """Fila en firma_matricula sin simple_tramite_id (la tabla lo permite: NULL y el indice unico es parcial).
    Dentro de un SAVEPOINT: si la tabla no existe o difiere, la firma igual queda registrada en matricula."""
    try:
        cur.execute("SAVEPOINT sp_firma_manual")
        cur.execute(
            """INSERT INTO firma_matricula (id_matricula, simple_tramite_id, rut_alumno, rut_apoderado, rut_firmante,
                   nombre_firmante, anio_escolar, estado, metodo, respuestas, correo_apoderado, fecha_firma)
               VALUES (%s, NULL, %s, %s, %s, %s, %s, 'firmado', %s, %s, %s, now())""",
            (datos["id_matricula"], datos["rut_alumno"], datos["rut_apoderado"], datos["rut_apoderado"],
             datos["nombre_apoderado"] or None, datos["anio"], reglas.METODO_FIRMA_MANUAL,
             Json({"religion": respuestas["opcion_religion"],
                   "acepta_acta": "SI" if respuestas["acepta_compromiso"] else "NO",
                   "autoriza_entrevista": "SI" if respuestas["autoriza_entrevista"] else "NO",
                   "autoriza_imagenes": "SI" if respuestas["autoriza_imagen"] else "NO"}),
             datos["correo_apoderado"] or None))
        cur.execute("RELEASE SAVEPOINT sp_firma_manual")
    except Exception:
        logger.warning("No se registró la fila de firma_matricula de la matrícula %s", datos.get("id_matricula"))
        try:
            cur.execute("ROLLBACK TO SAVEPOINT sp_firma_manual")
        except Exception:
            pass


def obtener_escaneo(id_matricula: int, usuario: dict):
    """(bytes, content_type, nombre) del escaneo de la firma manual. 404 si no tiene."""
    verificar_acceso_matricula_db(id_matricula, usuario)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        _exigir_migracion(cur)
        cur.execute("SELECT ruta_documento_firma_manual FROM matricula WHERE id_matricula = %s", (id_matricula,))
        fila = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if not fila:
        raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
    if not fila[0]:
        raise HTTPException(status_code=404, detail="La matrícula no tiene escaneo de firma manual.")
    try:
        return storage_service.obtener_archivo_bytes(fila[0])
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="El escaneo no está disponible en el almacenamiento.")
