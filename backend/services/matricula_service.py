# services/matricula_service.py
import io
import os
import uuid
import pandas as pd
import hashlib
from datetime import datetime, date as _fecha
import config as _config
import openpyxl
from fastapi import HTTPException
from database import get_db_connection
from catalogo_ensenanza import nombre_tipo_ensenanza, PLACEHOLDER_SIGE
from reglas_estudiante import FECHA_NACIMIENTO_PENDIENTE
from reglas_sobrecupo import resolucion_pendiente
import reglas_plan_curso
from services.correlativo_service import (
    usa_correlativo_ede, siguiente_correlativo_ede, correlativo_tras_cambio_curso,
)


def _cod_actual_matricula(cur, id_matricula):
    """Código de enseñanza vigente de la matrícula (antes de un cambio de curso)."""
    cur.execute("SELECT cod_tipo_ensenanza FROM matricula WHERE id_matricula = %s", (id_matricula,))
    fila = cur.fetchone()
    return fila[0] if fila else None

# Importamos las herramientas desacopladas
from services.pdf_service import generar_certificado_pdf
from services import certificado_regular_service
from services.verificacion_publica_service import registrar_certificado
from services.email_service import (
    enviar_correo_retiro, 
    enviar_correo_cambio_curso,
    enviar_correo_solicitud_retiro,
    enviar_correo_confirmacion_retiro,
    enviar_correo_solicitud_cambio_curso,
    enviar_correo_confirmacion_cambio_curso
)
from services.utils import determinar_nivel_backend, normalizar_texto_curso
from services.utils import normalizar_texto_curso as normalizar_texto_curso_canonico
from services import storage_service
from services.establecimientos_service import obtener_capacidad_curso
import unicodedata
from typing import Optional
import reglas_reingreso as rr
import reglas_correo_estado
import re

import roles as roles_catalogo
from alcance_cursos import exigir_curso_en_alcance, condicion_alcance_matriculas, filtrar_cursos_permitidos
from alcance_cursos import clave_curso, etiqueta_curso
from filtros_curso import condicion_curso, cursos_por_anio_y_plan, sql_clave
from services.modulo_academico import existe_tabla
import adultos_sin_apoderado as adultos
import reglas_listado_matricula as rlm


def _es_usuario_acotado(usuario_actual) -> bool:
    """True si el usuario esta limitado a su propio establecimiento.

    Usa el catalogo central de roles (roles.py): todo rol que NO sea de nivel
    central SLEP queda acotado, incluidos Matriculador, Director, variantes de
    mayusculas y cualquier rol desconocido (seguro por defecto). Antes se
    comparaba contra la lista exacta ["Colegio", "Visualizador_Colegio"], lo que
    dejaba sin restriccion a los demas roles de colegio.
    """
    if not usuario_actual:
        return False
    return not roles_catalogo.es_slep(usuario_actual.get("rol"))


ESTADOS_PREMATRICULA_PENDIENTE = ("Por renovar", "Pendiente firma")


LOCK_CLASE_ESTUDIANTE = 7301  # espacio propio de pg_advisory_xact_lock(int, int): no choca con los locks por texto


def bloquear_estudiante(cursor, id_estudiante) -> None:
    """Serializa, dentro de la transacción, las operaciones que crean matrícula para un mismo alumno."""
    if id_estudiante is None:
        return
    cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", (LOCK_CLASE_ESTUDIANTE, int(id_estudiante)))


def detectar_prematricula_pendiente(matriculas_previas, anio_escolar, id_establecimiento):
    """Devuelve un mensaje si existe una pre-matrícula pendiente del MISMO año y
    establecimiento (filas de crear_nueva_matricula_db: [0]=id, [1]=curso, [4]=año,
    [6]=id_establecimiento, [11]=estado_renovacion). None si no hay conflicto."""
    for mp in matriculas_previas:
        if (len(mp) > 11 and mp[4] == anio_escolar and mp[6] == id_establecimiento
                and mp[11] in ESTADOS_PREMATRICULA_PENDIENTE):
            return (
                f"El estudiante ya tiene una pre-matrícula {anio_escolar} en este establecimiento "
                f"(curso '{mp[1]}', estado '{mp[11]}'). Use 'Confirmar renovación' sobre esa matrícula "
                f"en lugar de registrar una nueva, para no duplicarla."
            )
    return None


def verificar_acceso_matricula_db(id_matricula: int, usuario_actual) -> None:
    """Lanza 404/403 si el usuario (de colegio) intenta operar una matricula que no
    pertenece a su establecimiento. Los usuarios SLEP pasan sin restriccion."""
    if not _es_usuario_acotado(usuario_actual):
        return
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT id_establecimiento, anio_escolar, curso FROM matricula WHERE id_matricula = %s",
            (id_matricula,),
        )
        fila = cur.fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        id_est_user = usuario_actual.get("id_establecimiento")
        if not id_est_user or fila[0] != id_est_user:
            raise HTTPException(status_code=403, detail="No tiene permisos sobre matrículas de otro establecimiento.")
        # Alcance por curso (profesor jefe / encargado acotado): None = todo el colegio.
        exigir_curso_en_alcance(usuario_actual, fila[1], fila[2])
    finally:
        cur.close()
        conn.close()


def opciones_repitente_db(id_matricula: int, usuario_actual: dict) -> dict:
    """Cursos del mismo grado y tipo de ensenanza que el alumno cursaba el anio anterior, para marcar repitente en
    «Confirmar renovacion». Solo pre-matriculas 'Por renovar'. Mismo control de colegio y alcance que confirmar."""
    verificar_acceso_matricula_db(id_matricula, usuario_actual)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, id_estudiante, anio_escolar, estado_renovacion FROM matricula WHERE id_matricula = %s",
                    (id_matricula,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        if (f[3] or "").strip().lower() != "por renovar":
            return {"disponible": False, "cursos": [], "mensaje": "Solo se puede marcar repitente una matrícula 'Por renovar'."}
        from services import proceso_anual_service  # import diferido (evita ciclo)
        return proceso_anual_service.opciones_repitente(cur, f[0], f[1], f[2])
    finally:
        cur.close()
        conn.close()

def opciones_cambio_letra_db(id_matricula: int, usuario_actual: dict) -> dict:
    """Otras letras del MISMO tipo de ensenanza y grado de la pre-matricula (estructura del anio) para «Cambiar letra» en
    «Confirmar renovacion». Solo pre-matriculas 'Por renovar'. Mismo control de colegio y alcance que confirmar."""
    verificar_acceso_matricula_db(id_matricula, usuario_actual)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, anio_escolar, estado_renovacion, cod_tipo_ensenanza, cod_grado, "
                    "COALESCE(letra_curso, ''), curso FROM matricula WHERE id_matricula = %s", (id_matricula,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        id_est, anio, renov, tipo, grado, letra, curso = f
        if (renov or "").strip().lower() != "por renovar":
            return {"disponible": False, "cursos": [], "curso_actual": curso, "letra_actual": letra,
                    "mensaje": "Solo se puede cambiar la letra de una matrícula 'Por renovar'."}
        from services import proceso_anual_service  # import diferido (evita ciclo)
        return proceso_anual_service.opciones_cambio_letra(cur, id_est, anio, tipo, grado, letra, curso)
    finally:
        cur.close()
        conn.close()

def normalizar_texto_curso(t: str) -> str:
    if not t: return ''
    nfkd = unicodedata.normalize('NFKD', str(t))
    return ''.join([c for c in nfkd if not unicodedata.combining(c)]).lower().strip()

def obtener_rango_curso(curso_str: str, nivel_str: str = None, cod_grado: int = None, cod_tipo: int = None) -> int:
    c = normalizar_texto_curso(curso_str)
    n = normalizar_texto_curso(nivel_str)

    # 1. Parvularia
    cl = (c or '').lower()
    # Grupo heterogeneo (edades mezcladas, p. ej. jardines VTF): no tiene un grado comparable; 0 = no se compara.
    if 'heterog' in cl: return 0
    if re.search(r'transici[oó]n\s*1\b', cl): return 40
    if re.search(r'transici[oó]n\s*2\b', cl): return 50
    if 'sala cuna' in c: return 10
    if 'medio menor' in c: return 20
    if 'medio mayor' in c: return 30
    if 'pre-kinder' in c or 'prekinder' in c or '1er nivel de transicion' in c or '1er nivel transicion' in c: return 40
    if 'kinder' in c or '2do nivel de transicion' in c or '2do nivel transicion' in c: return 50
    if 'parvul' in n or 'transicion' in n: return 40

    # 2. Especial / Laboral
    if 'laboral' in c or 'taller' in c:
        m = re.search(r'(\d+)', c)
        grado = int(m.group(1)) if m else (cod_grado or 1)
        return 250 + grado

    # 3. Adultos
    if '1er nivel (1' in c or ('1er nivel' in c and 'medio' in c): return 202
    if '2do nivel (3' in c or ('2do nivel' in c and 'medio' in c): return 204
    if '3er nivel (4' in c or ('3er nivel' in c and 'medio' in c): return 204
    if 'nivel basico 1' in c: return 104
    if 'nivel basico 2' in c: return 106
    if 'nivel basico 3' in c: return 108

    # 4. Media regular
    if 'medio' in c or 'media' in c or 'media' in n:
        m = re.search(r'(\d+)', c)
        grado = int(m.group(1)) if m else (cod_grado or 1)
        return 200 + grado

    # 5. Basica regular
    if 'basico' in c or 'basica' in c or 'basica' in n or 'basic' in n:
        m = re.search(r'(\d+)', c)
        grado = int(m.group(1)) if m else (cod_grado or 1)
        return 100 + grado

    if cod_grado:
        if 'med' in n: return 200 + cod_grado
        if 'bas' in n: return 100 + cod_grado
        return 100 + cod_grado

    return 0

def es_propuesta_prematricula(mp) -> bool:
    """Una pre-matricula 'Por renovar' es una propuesta del sistema (supone promocion), no un hecho academico:
    no cuenta como curso ya cursado para regresion ni reingreso (hotfix retroceso). Pendiente firma y Firmada si cuentan."""
    er = mp[11] if len(mp) > 11 else None
    # 'No renueva': la propuesta se descarto (el alumno no continua o repite): tampoco es un curso cursado.
    return re.sub(r"\s+", " ", str(er or "")).strip().lower() in ("por renovar", "no renueva")


def historial_academico(matriculas_previas) -> list:
    return [mp for mp in matriculas_previas if not es_propuesta_prematricula(mp)]


def _evaluar_reingreso(matricula, matriculas_previas, rank_solicitado, ev_sae) -> Optional[str]:
    """Reglas de reingreso y salto (reglas_reingreso). Devuelve la nota de observaciones del reingreso (o None).
    Un salto real exige el motivo '[Salto de curso] <motivo>' (422 si falta); nunca bloquea por otra razon."""
    if rr.es_curso_adultos(matricula.curso, getattr(matricula, 'cod_tipo_ensenanza', None)):
        return None  # EPJA/adultos: niveles, no grados anuales (sin regla de salto)
    grado_dest = rr.grado_absoluto_desde_rango(rank_solicitado)
    anio_dest = matricula.anio_escolar
    previa = None
    for mp in historial_academico(matriculas_previas):
        if mp[4] is not None and anio_dest is not None and mp[4] < anio_dest and \
                rr.grado_absoluto_desde_rango(obtener_rango_curso(mp[1], mp[2], mp[3])) is not None:
            previa = mp
            break
    if grado_dest is None or previa is None:
        return None
    grado_prev = rr.grado_absoluto_desde_rango(obtener_rango_curso(previa[1], previa[2], previa[3]))
    res_sae = (ev_sae or {}).get("resultado") or {}
    coincide_sae = False
    try:
        cod_grado_sae, cod_tipo_sae = res_sae.get("cod_grado"), res_sae.get("cod_tipo_ensenanza")
        cod_grado, cod_tipo = getattr(matricula, 'cod_grado', None), getattr(matricula, 'cod_tipo_ensenanza', None)
        coincide_sae = (cod_grado_sae is not None and cod_grado is not None and int(cod_grado_sae) == int(cod_grado)
                        and (cod_tipo_sae is None or cod_tipo is None or int(cod_tipo_sae) == int(cod_tipo)))
    except (TypeError, ValueError):
        coincide_sae = False
    ev = rr.evaluar_transicion(grado_prev, previa[4], grado_dest, anio_dest, coincide_sae)
    if ev["tipo"] == rr.SALTO:
        if not rr.motivo_salto_valido(rr.extraer_motivo_salto(getattr(matricula, 'observaciones', None))):
            raise HTTPException(
                status_code=422,
                detail=f"El curso elegido adelanta al estudiante más grados que los años transcurridos desde su último registro "
                       f"('{previa[1]}', {previa[4]}). Indique el motivo (de {rr.MOTIVO_SALTO_MIN} a {rr.MOTIVO_SALTO_MAX} caracteres) "
                       f"para registrar el salto de curso.")
        return None
    if ev["tipo"] == rr.REINGRESO:
        return f"{rr.MARCA_REINGRESO} {rr.texto_reingreso(ev['anios'], previa[1], previa[4])}"
    return None


def formatear_nivel_curso(curso_str: str) -> str:
    texto = (curso_str or "").upper()
    match = re.search(r'\d+', texto)
    numero = match.group(0) if match else ""
    if "MEDIO" in texto or "MEDIA" in texto:
        return f"{numero}MEDIO"
    if "BÁSICO" in texto or "BASICO" in texto:
        return f"{numero}BASICO"
    if "KINDER" in texto or "KÍNDER" in texto:
        return "PREKINDER" if "PRE" in texto else "KINDER"
    return re.sub(r'[^A-Z0-9]', '', texto)

def formatear_nombre_apoderado_resumido(nombres: str, apellido_paterno: str) -> str:
    if not nombres and not apellido_paterno:
        return "Pendiente"
    
    nombres_str = (nombres or "").replace(",", "").strip()
    apellido_str = (apellido_paterno or "").replace(",", "").strip()
    
    if not nombres_str and not apellido_str:
        return "Pendiente"
    if nombres_str.lower() == "apoderado" and apellido_str.lower() == "pendiente":
        return "Pendiente"
        
    primer_nombre = nombres_str.split()[0] if nombres_str else ""
    primer_apellido = apellido_str.split()[0] if apellido_str else ""
    
    resultado = f"{primer_nombre} {primer_apellido}".strip()
    return resultado if resultado else "Pendiente"

def estado_para_invitacion_db(id_matricula: int):
    """(estado_renovacion, estado, metodo_firma) de la matricula; 404 si no existe."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT estado_renovacion, estado, metodo_firma FROM matricula WHERE id_matricula = %s", (id_matricula,))
        fila = cur.fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        return fila[0], fila[1], fila[2]
    finally:
        cur.close()
        conn.close()
def _columna_correo_lista(cur) -> bool:
    """True si la migracion apply_correo_estado_migration.py esta aplicada (cache positivo)."""
    from services import correo_estado_service
    try:
        return (correo_estado_service._columna_existe(cur, "correo_estado_enviado_en")
                and correo_estado_service._columna_existe(cur, "invitacion_firma_enviada_en"))
    except Exception:
        return False
def obtener_todas_matriculas_db(
    establecimiento_id: int = None,
    page: int = 1,
    page_size: int = 50,
    anio: int = None,
    busqueda: str = None,
    curso: str = None,
    codigo: int = None,
    estado: str = None,
    alcance=None,
):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        base_where = """
            FROM matricula m
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante
            LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
            LEFT JOIN apoderado asup ON e.id_apoderado_suplente = asup.id_apoderado
            LEFT JOIN catalogo_tipo_ensenanza cte ON m.cod_tipo_ensenanza = cte.codigo
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            WHERE 1=1
        """
        parametros = []

        if establecimiento_id is not None:
            base_where += " AND m.id_establecimiento = %s"
            parametros.append(establecimiento_id)

        if anio is not None:
            base_where += " AND m.anio_escolar = %s"
            parametros.append(anio)

        if codigo is not None:
            base_where += " AND m.cod_tipo_ensenanza = %s"
            parametros.append(codigo)

        if curso:
            sql_curso, params_curso = condicion_curso("m.curso", curso)
            if sql_curso:
                base_where += f" AND {sql_curso}"
                parametros.extend(params_curso)

        # Alcance por curso (profesor jefe / encargado acotado). None = sin restricción.
        if alcance is not None:
            sql_alc, params_alc = condicion_alcance_matriculas(cur, alcance, establecimiento_id, anio)
            if sql_alc:
                base_where += f" AND {sql_alc}"
                parametros.extend(params_alc)

        if estado and estado.strip():
            est_clean = estado.strip().lower()
            if est_clean in ['inactiva', 'retirado', 'retirada', 'inactivo']:
                base_where += " AND (m.estado IN ('Inactiva', 'Retirado', 'Retirada', 'Inactivo') OR m.fecha_retiro IS NOT NULL)"
            elif est_clean in ['traslado', 'traslados', 'trasladado', 'trasladados']:
                base_where += " AND (m.motivo_retiro ILIKE '%%Traslado%%' OR m.observaciones ILIKE '%%traslado%%')"
            elif est_clean in ['pendiente_traslado']:
                base_where += " AND m.motivo_cambio_curso LIKE %s"
                parametros.append("PENDIENTE_TRASLADO%")
            elif est_clean in ['pendiente retiro', 'pendiente_retiro']:
                base_where += " AND m.estado = %s"
                parametros.append("Pendiente Retiro")
            elif est_clean in ['por_confirmar', 'por confirmar']:
                # Pre-matriculas por confirmar (steering 23): misma definicion que el contador de ocupacion por curso.
                import reglas_oferta  # import diferido (evita ciclo)
                base_where += f" AND {reglas_oferta.SQL_ES_EN_PROCESO}"
            elif rlm.normalizar_clave(estado):
                # Matriculados / Faltan por renovar / Pendientes de firma (steering 30): mismas reglas que el Panel y el Excel.
                base_where += f" AND {rlm.SQL_POR_CLAVE[rlm.normalizar_clave(estado)]}"
            elif est_clean in ['activa', 'activo']:
                base_where += " AND m.estado = %s AND m.fecha_retiro IS NULL"
                parametros.append("Activa")
            else:
                base_where += " AND m.estado = %s"
                parametros.append(estado.strip())

        if busqueda and busqueda.strip():
            tokens = busqueda.strip().split()
            for token in tokens:
                like = f"%{token}%"
                base_where += """ AND (
                    e.nombres ILIKE %s OR e.apellido_paterno ILIKE %s OR
                    e.run_ipe ILIKE %s OR
                    a.nombres ILIKE %s OR a.apellido_paterno ILIKE %s OR
                    CAST(m.numero_correlativo AS TEXT) ILIKE %s
                )"""
                parametros.extend([like, like, like, like, like, like])

        # COUNT query
        cur.execute(f"SELECT COUNT(*) {base_where}", tuple(parametros))
        total = cur.fetchone()[0]

        # Data query
        offset = (page - 1) * page_size
        data_query = f"""
            SELECT m.id_matricula, m.numero_correlativo, m.nivel_ensenanza, m.curso, m.fecha_matricula, m.estado,
                   e.run_ipe, e.nombres, e.apellido_paterno, a.rut_pasaporte, a.nombres, a.apellido_paterno,
                   m.anio_escolar, cte.descripcion, est.rbd, m.cod_tipo_ensenanza, m.id_establecimiento,
                   m.es_excedente, m.numero_resolucion_excedente, m.fecha_resolucion_excedente, m.ruta_documento_resolucion,
                   m.motivo_cambio_curso, m.estado_renovacion,
                   asup.rut_pasaporte, asup.nombres, asup.apellido_paterno,
                   m.ruta_documento_traslado, m.motivo_retiro, m.fecha_retiro, m.observaciones,
                   m.estado_firma, m.metodo_firma
            {base_where}
            ORDER BY m.id_matricula DESC
            LIMIT %s OFFSET %s
        """
        # Anulación (steering 26): columnas nuevas solo si la migración está aplicada (si no, null/false).
        if existe_tabla(cur, "matricula_anulacion_solicitud"):
            sql_anul = (", m.motivo_anulacion, m.anulada_en, EXISTS (SELECT 1 FROM matricula_anulacion_solicitud s "
                        "WHERE s.id_matricula = m.id_matricula AND s.estado = 'pendiente')")
        else:
            sql_anul = ", NULL, NULL, false"
        # Correo por estado (steering 26): solo si la migracion esta aplicada (si no, NULL).
        if _columna_correo_lista(cur):
            sql_anul += ", m.correo_estado_enviado_en, m.invitacion_firma_enviada_en"
        else:
            sql_anul += ", NULL, NULL"
        # Firma manual (papel): solo si la migracion esta aplicada (si no, false/NULL).
        from services import firma_manual_service
        if firma_manual_service.migracion_aplicada(cur):
            sql_anul += ", (m.ruta_documento_firma_manual IS NOT NULL), m.firma_manual_en"
        else:
            sql_anul += ", false, NULL"
        data_query = data_query.replace("m.estado_firma, m.metodo_firma", "m.estado_firma, m.metodo_firma" + sql_anul, 1)
        cur.execute(data_query, tuple(parametros) + (page_size, offset))

        items = [{
            "id_matricula": f[0], "numero_correlativo": f[1], "nivel_ensenanza": f[2], "curso": f[3],
            "fecha_matricula": str(f[4]), "estado": f[5], "estudiante_rut": f[6], "estudiante_nombre": f"{f[7]} {f[8]}".strip(),
            "apoderado_rut": f[9] or "Sin registro", "apoderado_nombre": ("Estudiante adulto" if (not f[9] and adultos.es_rbd_sin_apoderado(f[14]))
                                 else formatear_nombre_apoderado_resumido(f[10], f[11])),
            "sin_apoderado_adulto": adultos.es_rbd_sin_apoderado(f[14]),
            "anio_escolar": f[12], "tipo_ensenanza": f[13] or "Plan General", "rbd": f[14] or "Sin RBD",
            "cod_tipo_ensenanza": f[15], "id_establecimiento": f[16],
            "es_excedente": bool(f[17]),
            "numero_resolucion_excedente": f[18],
            "fecha_resolucion_excedente": str(f[19]) if f[19] else None,
            "ruta_documento_resolucion": f[20],
            "motivo_cambio_curso": f[21],
            "estado_renovacion": f[22],
            "suplente_rut": f[23] or None,
            "suplente_nombre": formatear_nombre_apoderado_resumido(f[24], f[25]) if f[23] else None,
            "ruta_documento_traslado": f[26],
            "motivo_retiro": f[27],
            "fecha_retiro": str(f[28]) if f[28] else None,
            "observaciones": f[29],
            "estado_firma": f[30],
            "metodo_firma": f[31],
            "motivo_anulacion": f[32],
            "anulada_en": f[33].isoformat() if f[33] else None,
            "anulacion_solicitada": bool(f[34]),
            "correo_estado_enviado_en": f[35].isoformat() if f[35] else None,
            "invitacion_firma_enviada_en": f[36].isoformat() if f[36] else None,
            "tiene_escaneo_firma_manual": bool(f[37]),
            "firma_manual_en": f[38].isoformat() if f[38] else None,
            "resolucion_pendiente": resolucion_pendiente(f[17], f[20]),
        } for f in cur.fetchall()]

        import math
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, math.ceil(total / page_size)) if page_size > 0 else 1,
        }
    finally:
        cur.close()
        conn.close()

def confirmar_renovacion_db(id_matricula: int, usuario_actual: dict, repitente: Optional[dict] = None,
                            cambio_letra: Optional[dict] = None):
    """Confirma la renovacion de una matricula PRE-CREADA (Opcion A): pasa
    estado_renovacion de 'Por renovar' a 'Pendiente firma'. No crea matricula
    nueva. Los datos de estudiante/apoderado/ficha se guardan aparte con
    PUT /estudiante/{rut} antes de llamar aqui.

    Reglas:
    - La matricula debe existir (404 si no).
    - El colegio solo puede confirmar matriculas de su establecimiento (403).
    - Solo se confirma si estado_renovacion = 'Por renovar' (409 en otro caso,
      salvo que ya este 'Pendiente firma' -> idempotente, devuelve ok).
    - `repitente` ({"letra": "B"} o {}): el alumno repite. En la misma transaccion la pre-matricula pasa al mismo tipo y
      grado que cursaba el anio anterior (letra elegida; por defecto la de origen) y se agrega `[Repitente] Repite <curso>` a
      observaciones. 422 si el curso no existe; rigen alcance por curso, proceso anual, sobrecupo y SAE (steering 28).
    - `cambio_letra` ({"letra": "P", "cod_tipo_ensenanza"?, "cod_grado"?}): el alumno pasa a otro curso del MISMO grado (en media, de cualquier
      tipo 310-810, y se mueve cod_tipo_ensenanza; en basica, el mismo tipo) en la misma transaccion y con las mismas reglas, y se
      agrega `[Cambio de curso] <asignado> (tipo) -> <nuevo> (tipo)` a observaciones.
      Es excluyente con `repitente` (422).
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT m.id_establecimiento, m.estado_renovacion, m.anio_escolar,
                   e.run_ipe, e.id_apoderado_principal, e.id_apoderado_suplente, m.curso,
                   m.cod_tipo_ensenanza, m.id_estudiante
            FROM matricula m
            JOIN estudiante e ON e.id_estudiante = m.id_estudiante
            WHERE m.id_matricula = %s
        """, (id_matricula,))
        fila = cur.fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")

        id_est, estado_renov, anio, run_ipe, id_apod_ppal, id_apod_supl, curso_mat = fila[:7]
        cod_tipo_mat = fila[7] if len(fila) > 7 else None
        id_estudiante_mat = fila[8] if len(fila) > 8 else None

        # Permisos: un colegio solo confirma matriculas de su establecimiento.
        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or id_est != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para confirmar esta matrícula.")
            exigir_curso_en_alcance(usuario_actual, anio, curso_mat)

        # Idempotencia: si ya esta en 'Pendiente firma' o 'Firmada', no re-procesa.
        if estado_renov in ("Pendiente firma", "Firmada"):
            return {
                "ok": True, "id_matricula": id_matricula,
                "estado_renovacion": estado_renov, "rut_alumno": run_ipe,
                "anio_escolar": anio, "mensaje": "La renovación ya estaba registrada."
            }

        if estado_renov != "Por renovar":
            raise HTTPException(
                status_code=409,
                detail=f"La matrícula no está en estado 'Por renovar' (estado actual: {estado_renov or 'sin estado'})."
            )

        # Requisito para poder firmar en SIMPLE: debe existir apoderado cargado.
        # Colegios de adultos sin apoderado: el propio alumno queda como apoderado titular (firma en SIMPLE).
        if not id_apod_ppal and not id_apod_supl and adultos.es_establecimiento_sin_apoderado(cur, id_est):
            adultos.asegurar_apoderado_propio(cur, id_estudiante_mat)
            id_apod_ppal = True
        if not id_apod_ppal and not id_apod_supl:
            raise HTTPException(
                status_code=422,
                detail="El estudiante no tiene apoderado registrado. Actualice la ficha del apoderado antes de enviar a firma."
            )

        # Proceso anual (steering 28): con la bandera activa, el colegio debe tener el proceso activo y el curso en la estructura.
        from services import proceso_anual_service  # import diferido (evita ciclo)
        destino_rep = None
        nota_obs = None
        if repitente is not None and cambio_letra is not None:
            raise HTTPException(status_code=422, detail="«Alumno/a repitente» y «Cambiar letra» no se pueden usar juntos.")
        grado_mat = letra_mat = None
        if cambio_letra is not None:
            cur.execute("SELECT nivel_ensenanza, cod_grado, COALESCE(letra_curso, '') FROM matricula WHERE id_matricula = %s", (id_matricula,))
            nivel_mat, grado_mat, letra_mat = cur.fetchone()
            destino_rep = proceso_anual_service.resolver_destino_cambio_letra(
                cur, id_est, anio, cod_tipo_mat, grado_mat, nivel_mat, cambio_letra.get("letra"),
                tipo_pedido=cambio_letra.get("cod_tipo_ensenanza"), grado_pedido=cambio_letra.get("cod_grado"))
            if (destino_rep["tipo"], destino_rep["letra"].upper()) == (cod_tipo_mat, (letra_mat or "").upper()):
                destino_rep = None  # mismo curso asignado: nada que cambiar
            else:
                nota_obs = f"[Cambio de curso] {curso_mat} ({cod_tipo_mat}) -> {destino_rep['curso_etiqueta']} ({destino_rep['tipo']})"
        elif repitente is not None:
            cur.execute("SELECT cod_grado, COALESCE(letra_curso, '') FROM matricula WHERE id_matricula = %s", (id_matricula,))
            grado_mat, letra_mat = cur.fetchone()
            destino_rep = proceso_anual_service.resolver_destino_repitente(
                cur, id_est, id_estudiante_mat, anio, cod_tipo_mat, grado_mat, letra=(repitente or {}).get("letra"), desde_confirmacion=True)
            nota_obs = f"[Repitente] Repite {destino_rep['curso_etiqueta']}"
        if destino_rep:
            # El destino tambien debe estar dentro del alcance por curso del usuario.
            if _es_usuario_acotado(usuario_actual):
                exigir_curso_en_alcance(usuario_actual, anio, destino_rep["curso"])
            # Sobrecupo (steering 23): Matriculador y Docente_Jefe no pasan a un curso sin vacantes; si ya esta contado ahi, no suma.
            from services import oferta_service  # import diferido (evita ciclo)
            mismo = (destino_rep["tipo"], destino_rep["grado"], destino_rep["letra"].upper()) == (cod_tipo_mat, grado_mat, (letra_mat or "").upper())
            oferta_service.exigir_vacante_curso(
                cur, usuario_actual or {}, id_est, anio, destino_rep["curso"], ya_cuenta=mismo,
                codigo=(destino_rep["tipo"], destino_rep["grado"], destino_rep["letra"]))
            cod_tipo_mat, curso_mat = destino_rep["tipo"], destino_rep["curso"]
        proceso_anual_service.exigir_proceso_activo(
            cur, usuario_actual, anio, id_est, cod_tipo=cod_tipo_mat, curso_texto=curso_mat,
            **({"cod_grado": destino_rep["grado"], "letra": destino_rep["letra"]} if destino_rep else {}))
        # Reglas de la lista SAE (steering 27): un alumno que el SAE marca como 'se va' no se confirma sin excepcion.
        from services import sae_service  # import diferido (evita ciclo)
        ev_sae = sae_service.exigir_permiso_matricula(cur, usuario_actual, anio, id_est, id_matricula=id_matricula, run=run_ipe)

        if destino_rep:
            proceso_anual_service.aplicar_destino_repitente(cur, id_matricula, destino_rep)
            cur.execute("UPDATE matricula SET observaciones = CONCAT(COALESCE(observaciones, ''), "
                        "CASE WHEN COALESCE(observaciones, '') = '' THEN '' ELSE ' | ' END, %s) WHERE id_matricula = %s",
                        (nota_obs, id_matricula))
        cur.execute(
            "UPDATE matricula SET estado_renovacion = 'Pendiente firma' WHERE id_matricula = %s",
            (id_matricula,),
        )
        # Correlativo EDE: la pre-matrícula no tiene número; se asigna al formalizarse la
        # matrícula (orden cronológico, Res. Ex. 0030/2021 punto 5.1), con la fecha de hoy.
        if usa_correlativo_ede(anio):
            cur.execute("SELECT numero_correlativo, cod_tipo_ensenanza FROM matricula WHERE id_matricula = %s",
                        (id_matricula,))
            correl_actual, cod_actual = cur.fetchone()
            if correl_actual is None:
                nuevo = siguiente_correlativo_ede(cur, id_est, anio, cod_actual)
                cur.execute("UPDATE matricula SET numero_correlativo = %s, fecha_matricula = CURRENT_DATE "
                            "WHERE id_matricula = %s", (nuevo, id_matricula))
        sae_service.cerrar_tras_matricula(cur, ev_sae, anio, id_est, id_matricula)
        from services import correo_estado_service  # import diferido (evita ciclo)
        invitacion = correo_estado_service.preparar_invitacion(cur, id_matricula)
        conn.commit()
        return {
            "ok": True, "id_matricula": id_matricula,
            "estado_renovacion": "Pendiente firma", "rut_alumno": run_ipe,
            "anio_escolar": anio, "mensaje": "Renovación confirmada. Envíe a firma al apoderado.",
            "invitacion_firma": invitacion,
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error al confirmar renovación: {e}")
    finally:
        cur.close()
        conn.close()


def guardar_documento_resolucion_db(id_matricula: int, archivo_bytes: bytes, filename: str, usuario_actual: dict):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, es_excedente, anio_escolar, curso FROM matricula WHERE id_matricula = %s", (id_matricula,))
        mat = cur.fetchone()
        if not mat:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        
        # Validar permisos
        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or mat[0] != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para modificar esta matrícula.")
            exigir_curso_en_alcance(usuario_actual, mat[2], mat[3])

        ext = os.path.splitext(filename)[1].lower() if filename else ".pdf"
        if ext not in [".pdf", ".jpg", ".jpeg", ".png"]:
            ext = ".pdf"
            
        clave = f"resoluciones/res_mat_{id_matricula}_{uuid.uuid4().hex[:8]}{ext}"
        storage_service.guardar_archivo(archivo_bytes, clave, content_type="application/pdf")

        cur.execute("UPDATE matricula SET ruta_documento_resolucion = %s WHERE id_matricula = %s", (clave, id_matricula))
        conn.commit()
        return {"mensaje": "Documento de resolución guardado exitosamente.", "ruta": clave}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error al guardar documento de resolución: {e}")
    finally:
        cur.close()
        conn.close()

def obtener_ruta_documento_resolucion_db(id_matricula: int, usuario_actual: dict) -> str:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, ruta_documento_resolucion, anio_escolar, curso FROM matricula WHERE id_matricula = %s", (id_matricula,))
        mat = cur.fetchone()
        if not mat:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")

        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or mat[0] != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para consultar esta matrícula.")
            exigir_curso_en_alcance(usuario_actual, mat[2], mat[3])

        if not mat[1]:
            raise HTTPException(status_code=404, detail="Esta matrícula no tiene un documento de resolución adjunto.")

        return mat[1]
    finally:
        cur.close()
        conn.close()

def guardar_documento_traslado_db(id_matricula: int, archivo_bytes: bytes, filename: str, usuario_actual: dict):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, anio_escolar, curso FROM matricula WHERE id_matricula = %s", (id_matricula,))
        mat = cur.fetchone()
        if not mat:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        
        # Validar permisos
        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or mat[0] != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para modificar esta matrícula.")
            exigir_curso_en_alcance(usuario_actual, mat[1], mat[2])

        ext = os.path.splitext(filename)[1].lower() if filename else ".pdf"
        if ext not in [".pdf", ".jpg", ".jpeg", ".png"]:
            ext = ".pdf"
            
        clave = f"traslados/cert_traslado_mat_{id_matricula}_{uuid.uuid4().hex[:8]}{ext}"
        storage_service.guardar_archivo(archivo_bytes, clave, content_type="application/pdf")

        cur.execute("UPDATE matricula SET ruta_documento_traslado = %s WHERE id_matricula = %s", (clave, id_matricula))
        conn.commit()
        return {"mensaje": "Certificado de traslado guardado exitosamente.", "ruta": clave}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error al guardar certificado de traslado: {e}")
    finally:
        cur.close()
        conn.close()

def obtener_ruta_documento_traslado_db(id_matricula: int, usuario_actual: dict) -> str:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, ruta_documento_traslado, anio_escolar, curso FROM matricula WHERE id_matricula = %s", (id_matricula,))
        mat = cur.fetchone()
        if not mat:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")

        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or mat[0] != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para consultar esta matrícula.")
            exigir_curso_en_alcance(usuario_actual, mat[2], mat[3])

        if not mat[1]:
            raise HTTPException(status_code=404, detail="Esta matrícula no tiene un certificado de traslado adjunto.")

        return mat[1]
    finally:
        cur.close()
        conn.close()


def estado_inicial_matricula(metodo_firma) -> str:
    """Estado con que nace una matrícula nueva. Firma digital (Clave Única en SIMPLE): 'Pendiente Firma' hasta que el
    apoderado firme (el barrido la pasa a 'Activa' al quedar Firmada). Manual (papel): 'Activa'.
    MatriculaCreate no trae 'estado': antes se usaba siempre 'Activa', así la invitación a firmar nunca salía y se
    podía emitir el certificado sin firma."""
    return "Pendiente Firma" if (metodo_firma or "").strip().lower() == "digital" else "Activa"


def anios_matricula_permitidos(hoy=None, siguiente_abierto=None) -> list:
    """Años escolares en que hoy se puede crear una matrícula: el año actual (año calendario) y, si el período
    de admisión siguiente está abierto (config.ANIO_MATRICULA_SIGUIENTE_ABIERTO), también el siguiente.
    Función pura: 'hoy' y 'siguiente_abierto' se pueden inyectar en las pruebas."""
    hoy = hoy or _fecha.today()
    if siguiente_abierto is None:
        siguiente_abierto = _config.ANIO_MATRICULA_SIGUIENTE_ABIERTO
    return [hoy.year, hoy.year + 1] if siguiente_abierto else [hoy.year]


def validar_anio_matricula(anio, hoy=None, siguiente_abierto=None) -> int:
    """Devuelve el año como entero o lanza 422 si no está entre los permitidos."""
    permitidos = anios_matricula_permitidos(hoy, siguiente_abierto)
    try:
        anio_int = int(anio)
    except (TypeError, ValueError):
        anio_int = None
    if anio_int not in permitidos:
        actual = permitidos[0]
        if len(permitidos) == 1:
            detalle = f"Solo se puede matricular en el año escolar {actual}. El período de admisión {actual + 1} aún no está abierto."
        else:
            detalle = f"Solo se puede matricular en los años escolares {actual} y {actual + 1}."
        raise HTTPException(status_code=422, detail=detalle)
    return anio_int


def info_anios_matricula(hoy=None, siguiente_abierto=None) -> dict:
    """Respuesta de GET /matriculas/anios-permitidos."""
    hoy = hoy or _fecha.today()
    permitidos = anios_matricula_permitidos(hoy, siguiente_abierto)
    return {"anio_actual": hoy.year, "anios_permitidos": permitidos, "siguiente_abierto": len(permitidos) > 1}

def agregar_anios_permitidos(opciones: dict, hoy=None, siguiente_abierto=None) -> dict:
    """Suma los años de matrícula permitidos (p. ej. 2027 con el período abierto) a las
    opciones de filtro aunque aún no tengan matrículas. `anios_con_datos` conserva la lista
    original; `anio_defecto` es el mayor permitido solo si el período siguiente está abierto."""
    info = info_anios_matricula(hoy, siguiente_abierto)
    opciones = dict(opciones or {})
    con_datos = [a for a in (opciones.get("anios") or []) if a]
    opciones["anios_con_datos"] = con_datos
    opciones["anios"] = sorted(set(con_datos) | set(info["anios_permitidos"]), reverse=True)
    opciones["anio_defecto"] = max(info["anios_permitidos"]) if info["siguiente_abierto"] else None
    return opciones


def _candidatos_plan_curso(cursor, id_establecimiento, anio, curso_texto):
    """(cod_tipo, cod_grado, letra) de los cursos del colegio/año (tabla curso y estructura de oferta_educativa)
    cuya clave coincide con el texto del curso. Sin tablas o ante cualquier fallo: lista vacia (no cambia nada)."""
    from filtros_curso import sql_clave
    from alcance_cursos import clave_curso
    clave = clave_curso(curso_texto or "")
    if not clave:
        return []
    cursor.execute("SAVEPOINT plan_curso")
    try:
        filas = []
        cursor.execute(
            f"""SELECT cod_tipo_ensenanza, cod_grado, letra FROM matriculas.curso
                WHERE id_establecimiento = %s AND anio = %s AND ({sql_clave('curso_clave')} = %s OR %s = ANY(curso_textos))""",
            (id_establecimiento, anio, clave, curso_texto))
        filas += list(cursor.fetchall())
        cursor.execute(
            f"""SELECT cod_tipo_ensenanza, cod_grado, letra FROM matriculas.oferta_educativa
                WHERE id_establecimiento = %s AND anio = %s AND {sql_clave('curso_etiqueta')} = %s""",
            (id_establecimiento, anio, clave))
        filas += list(cursor.fetchall())
        cursor.execute("RELEASE SAVEPOINT plan_curso")
        return filas
    except Exception as e:
        print(f"[MATRICULA] No se pudo validar plan/curso: {e}")
        cursor.execute("ROLLBACK TO SAVEPOINT plan_curso")
        return []


def _alinear_plan_con_curso(cursor, matricula):
    """Plan y grado coherentes con el curso elegido (422 si es ambiguo). Antes de la regla de regresion."""
    cands = _candidatos_plan_curso(cursor, matricula.id_establecimiento, matricula.anio_escolar, matricula.curso)
    try:
        r = reglas_plan_curso.reconciliar(
            getattr(matricula, 'cod_tipo_ensenanza', None), getattr(matricula, 'cod_grado', None),
            getattr(matricula, 'letra_curso', None), cands)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if r["cambio"]:
        print(f"[MATRICULA] Plan/grado corregidos segun el curso '{matricula.curso}': "
              f"{getattr(matricula, 'cod_tipo_ensenanza', None)}/{getattr(matricula, 'cod_grado', None)} -> "
              f"{r['cod_tipo_ensenanza']}/{r['cod_grado']}")
        matricula.cod_tipo_ensenanza = r["cod_tipo_ensenanza"]
        matricula.cod_grado = r["cod_grado"]
        matricula.letra_curso = r["letra_curso"]
        nivel = reglas_plan_curso.nivel_por_plan(r["cod_tipo_ensenanza"])
        if nivel:
            matricula.nivel_ensenanza = nivel


def _linea_declaracion_admision(ev_sae, matriculas_previas, matricula, usuario) -> "str | None":
    """Declaracion de admision del colegio (steering 27). None si no aplica; 422 si aplica y falta o es invalida.
    La identidad (correo, rol) sale solo del JWT."""
    import reglas_declaracion_admision as rda
    from services import sae_service  # import diferido (evita ciclo)
    previas = [(mp[6], mp[4], mp[5], mp[11] if len(mp) > 11 else None) for mp in matriculas_previas]
    del_colegio = sae_service.es_del_colegio(previas, matricula.anio_escolar, matricula.id_establecimiento)
    ev_sae = ev_sae or {}
    # accion 'declarar' (no figura en el SAE con la etapa activa) siempre exige la declaracion: nunca pasa sin ella.
    if not (rda.requiere_declaracion(bool(ev_sae.get("lista_cargada")), del_colegio,
                                     getattr(matricula, 'cod_tipo_ensenanza', None), ev_sae.get("estado_sae"),
                                     _config.ANOTATE_LISTA_ACTIVO)
            or ev_sae.get("accion") == "declarar"):
        return None
    try:
        opcion, motivo = rda.validar_declaracion(getattr(matricula, 'declaracion_admision', None))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if opcion == rda.OPCION_PAPEL and str(usuario.get("rol") or "").strip().lower() not in rda.ROLES_PAPEL:
        raise HTTPException(status_code=403, detail=rda.MSG_PAPEL_ROL)
    return rda.linea_observacion(opcion, motivo, usuario.get("sub"), usuario.get("rol"))

def crear_nueva_matricula_db(matricula, usuario_actual=None):
    # Reglas que no necesitan la BD: se validan antes de abrir conexión.
    validar_anio_matricula(matricula.anio_escolar)
    from services.respaldo_service import observacion_documento_pendiente  # import diferido (evita ciclo)
    obs_documento_pendiente = observacion_documento_pendiente(
        getattr(matricula, 'documento_pendiente_tipo', None),
        getattr(matricula, 'documento_pendiente_motivo', None),
    )
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # Normalizar el texto del curso a su forma canónica ANTES de usarlo en el lock,
        # el correlativo y el INSERT. Evita duplicados tipo '8° básico A' vs '8° Básico A'
        # entre la matrícula manual y la carga masiva SIGE (ambas comparten el canónico).
        if getattr(matricula, 'curso', None):
            matricula.curso = normalizar_texto_curso(matricula.curso)
        # Bloqueo POR ALUMNO (primero, siempre en este orden para evitar interbloqueos): dos funcionarios que
        # matriculan al mismo alumno a la vez en cursos o colegios distintos quedan en fila; el segundo ve la
        # matrícula del primero en matriculas_previas y es rechazado por las validaciones de continuidad.
        bloquear_estudiante(cursor, matricula.id_estudiante)
        # Bloqueo a nivel de transacción para prevenir carreras concurrentes en el mismo curso/colegio/año
        clave_bloqueo = f"{matricula.id_establecimiento}-{matricula.anio_escolar}-{matricula.curso}"
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (clave_bloqueo,))

        # 0. Obtener datos del colegio de destino
        cursor.execute("SELECT id_establecimiento, nombre, rbd FROM establecimiento WHERE id_establecimiento = %s", (matricula.id_establecimiento,))
        est_dest_row = cursor.fetchone()
        nombre_est_dest = est_dest_row[1] if est_dest_row else f"Establecimiento #{matricula.id_establecimiento}"
        rbd_est_dest = est_dest_row[2] if est_dest_row else ""

        # Plan y grado deben corresponder al curso elegido (hotfix plan/curso): corrige un payload incoherente.
        _alinear_plan_con_curso(cursor, matricula)

        # 1. Validar antecedentes del estudiante: no permitir matricular en un curso inferior al ya cursado
        cursor.execute("""
            SELECT m.id_matricula, m.curso, m.nivel_ensenanza, m.cod_grado, m.anio_escolar, m.estado,
                   m.id_establecimiento, est.nombre, est.rbd, m.fecha_retiro, m.observaciones,
                   m.estado_renovacion
            FROM matricula m
            LEFT JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            WHERE m.id_estudiante = %s AND m.estado != 'Anulada'
            ORDER BY m.anio_escolar DESC, m.fecha_matricula DESC NULLS LAST, m.id_matricula DESC
        """, (matricula.id_estudiante,))
        matriculas_previas = cursor.fetchall()

        # Continuidad: si el estudiante ya tiene una PRE-MATRÍCULA del mismo año en este
        # establecimiento (pendiente de confirmar o de firma), no se crea otra ni se anula
        # en silencio. Se debe usar "Confirmar renovación" sobre la existente.
        conflicto = detectar_prematricula_pendiente(
            matriculas_previas, matricula.anio_escolar, matricula.id_establecimiento
        )
        if conflicto:
            raise HTTPException(status_code=409, detail=conflicto)

        # Proceso anual (steering 28): con la bandera activa, el colegio debe tener el proceso activo y el curso en la estructura.
        from services import proceso_anual_service  # import diferido (evita ciclo)
        proceso_anual_service.exigir_proceso_activo(
            cursor, usuario_actual or {}, matricula.anio_escolar, matricula.id_establecimiento,
            getattr(matricula, 'cod_tipo_ensenanza', None), getattr(matricula, 'cod_grado', None),
            getattr(matricula, 'letra_curso', None), matricula.curso)
        # Reglas de la lista SAE (steering 27): sin lista cargada o sin tabla no cambia nada; con lista bloquea (409)
        # al alumno que se va o no postulo, salvo excepcion autorizada por la Direccion.
        from services import sae_service  # import diferido (evita ciclo)
        ev_sae = sae_service.exigir_permiso_matricula(
            cursor, usuario_actual or {}, matricula.anio_escolar, matricula.id_establecimiento, matricula.id_estudiante,
            getattr(matricula, 'cod_tipo_ensenanza', None), getattr(matricula, 'cod_grado', None),
            previas=[(mp[6], mp[4], mp[5], mp[11] if len(mp) > 11 else None) for mp in matriculas_previas],
            validar_nivel=True,  # solo matricula nueva: el nivel debe coincidir con el del SAE
            admite_declaracion=True)  # etapa Anotate en la lista: 'no figura' se matricula con declaracion

        # Declaracion de admision (steering 27): colegio sin lista SAE y alumno nuevo en el colegio. 422 si falta.
        linea_declaracion = _linea_declaracion_admision(ev_sae, matriculas_previas, matricula, usuario_actual or {})
        # Sobrecupo (steering 23, decision 1 modificada): Matriculador y Docente_Jefe no matriculan en un curso sin
        # vacantes (matriculados + en proceso contra capacidad_autorizada); lo hace el Director/a. Si el alumno ya
        # esta contado en ese mismo curso (reasignacion), no suma.
        from services import oferta_service  # import diferido (evita ciclo)
        _curso_dest = normalizar_texto_curso(matricula.curso or "")
        _ya_cuenta = any(
            mp[6] == matricula.id_establecimiento and mp[4] == matricula.anio_escolar
            and mp[5] in ('Activa', 'Pendiente Retiro', 'Pendiente Firma')
            and normalizar_texto_curso(mp[1] or "") == _curso_dest
            for mp in matriculas_previas)
        oferta_service.exigir_vacante_curso(
            cursor, usuario_actual or {}, matricula.id_establecimiento, matricula.anio_escolar,
            matricula.curso, ya_cuenta=_ya_cuenta,
            codigo=(getattr(matricula, "cod_tipo_ensenanza", None), getattr(matricula, "cod_grado", None),
                    getattr(matricula, "letra_curso", None)))

        rank_solicitado = obtener_rango_curso(
            matricula.curso, 
            getattr(matricula, 'nivel_ensenanza', None), 
            getattr(matricula, 'cod_grado', None)
        )

        for mp in historial_academico(matriculas_previas):
            rank_prev = obtener_rango_curso(mp[1], mp[2], mp[3])
            # Si el curso solicitado es de un grado/nivel estrictamente inferior al ya cursado
            if reglas_plan_curso.es_regresion(rank_solicitado, rank_prev):
                raise HTTPException(
                    status_code=400,
                    detail=f"No está permitido matricular al estudiante en un curso inferior al ya cursado. "
                           f"El estudiante ya tiene registro en '{mp[1]}' (Año {mp[4]}), por lo que no puede descender a '{matricula.curso}'."
                )

        # Reingreso tras anios fuera del SLEP y salto de curso (reglas_reingreso). El salto no bloquea: exige motivo.
        nota_reingreso = _evaluar_reingreso(matricula, matriculas_previas, rank_solicitado, ev_sae)

        if usa_correlativo_ede(matricula.anio_escolar):
            nuevo_correlativo = siguiente_correlativo_ede(
                cursor, matricula.id_establecimiento, matricula.anio_escolar, matricula.cod_tipo_ensenanza)
        else:
            cursor.execute("""
                SELECT COALESCE(MAX(numero_correlativo), 0) 
                FROM matricula 
                WHERE id_establecimiento = %s AND anio_escolar = %s AND curso = %s
            """, (matricula.id_establecimiento, matricula.anio_escolar, matricula.curso))
            max_correlativo = cursor.fetchone()[0]
            nuevo_correlativo = max_correlativo + 1

        # Acumulador de observaciones para la nueva matrícula
        obs_acumuladas_nueva = []
        if getattr(matricula, 'observaciones', None):
            obs_acumuladas_nueva.append(matricula.observaciones.strip())
        if obs_documento_pendiente:
            obs_acumuladas_nueva.append(obs_documento_pendiente)
        if nota_reingreso:
            obs_acumuladas_nueva.append(nota_reingreso)
        if linea_declaracion:
            obs_acumuladas_nueva.append(linea_declaracion)

        # 2. Procesamiento de matrículas previas:
        # A) Mismo año escolar (Intra-anual)
        for mp in matriculas_previas:
            mp_id = mp[0]
            mp_curso = mp[1]
            mp_anio = mp[4]
            mp_estado = mp[5]
            mp_id_est = mp[6]
            mp_nombre_est = mp[7] or f"Establecimiento #{mp_id_est}"
            mp_rbd = mp[8] or "Sin RBD"

            if mp_anio == matricula.anio_escolar and mp_estado in ('Activa', 'Pendiente Retiro', 'Pendiente Firma'):
                if mp_id_est != matricula.id_establecimiento:
                    # TRASPASO INTERCOLEGIO en el mismo año: el colegio de origen queda Retirado por Traslado
                    obs_origen = f"Retirado por traslado hacia {nombre_est_dest} (RBD: {rbd_est_dest})."
                    cursor.execute("""
                        UPDATE matricula 
                        SET estado = 'Retirado',
                            motivo_retiro = 'Traslado a otro establecimiento',
                            fecha_retiro = COALESCE(fecha_retiro, %s),
                            observaciones = CASE 
                                WHEN observaciones IS NULL OR observaciones = '' THEN %s
                                ELSE CONCAT(observaciones, ' | ', %s)
                            END
                        WHERE id_matricula = %s
                    """, (matricula.fecha_matricula, obs_origen, obs_origen, mp_id))

                    obs_nueva = f"Incorporado por traslado desde {mp_nombre_est} (RBD: {mp_rbd}) en fecha {matricula.fecha_matricula}."
                    obs_acumuladas_nueva.append(obs_nueva)
                else:
                    # Reasignación dentro del mismo colegio: Anulada
                    obs_origen = "Anulada automáticamente por reasignación de curso en el mismo establecimiento."
                    cursor.execute("""
                        UPDATE matricula 
                        SET estado = 'Anulada', 
                            observaciones = CASE 
                                WHEN observaciones IS NULL OR observaciones = '' THEN %s
                                ELSE CONCAT(observaciones, ' | ', %s)
                            END
                        WHERE id_matricula = %s
                    """, (obs_origen, obs_origen, mp_id))

            # B) Si el estudiante se matricula en un año posterior:
            elif mp_estado in ('Activa', 'Promovido', 'Repitente') and matricula.anio_escolar > mp_anio:
                rank_prev = obtener_rango_curso(mp_curso, mp[2], mp[3])
                es_mismo_colegio = (mp_id_est == matricula.id_establecimiento)
                destino_txt = f"{nombre_est_dest} (RBD: {rbd_est_dest})" if not es_mismo_colegio else "el mismo establecimiento"

                if rank_solicitado == rank_prev:
                    # Alumno repitió el curso
                    obs_repitente_orig = f"Alumno repitente: matriculado en {destino_txt} para el año {matricula.anio_escolar}."
                    cursor.execute("""
                        UPDATE matricula
                        SET estado = 'Repitente',
                            observaciones = CASE
                                WHEN observaciones IS NULL OR observaciones = '' THEN %s
                                ELSE CONCAT(observaciones, ' | ', %s)
                            END
                        WHERE id_matricula = %s
                    """, (obs_repitente_orig, obs_repitente_orig, mp_id))
                    if not es_mismo_colegio:
                        obs_acumuladas_nueva.append(f"Matrícula de continuidad académica (Repitente) proveniente de {mp_nombre_est} (RBD: {mp_rbd}).")
                elif rank_solicitado > rank_prev:
                    # Alumno promovido al nivel superior
                    obs_promovido_orig = f"Promovido al curso superior en {destino_txt} para el año {matricula.anio_escolar}."
                    cursor.execute("""
                        UPDATE matricula
                        SET estado = 'Promovido',
                            observaciones = CASE
                                WHEN observaciones IS NULL OR observaciones = '' THEN %s
                                ELSE CONCAT(observaciones, ' | ', %s)
                            END
                        WHERE id_matricula = %s AND estado = 'Activa'
                    """, (obs_promovido_orig, obs_promovido_orig, mp_id))
                    if not es_mismo_colegio:
                        obs_acumuladas_nueva.append(f"Matrícula proveniente de {mp_nombre_est} (RBD: {mp_rbd}).")
                break

        es_practica = getattr(matricula, 'es_alumno_practica', False)
        es_excedente = getattr(matricula, 'es_excedente', False)
        num_resolucion = getattr(matricula, 'numero_resolucion_excedente', None)
        fecha_res = getattr(matricula, 'fecha_resolucion_excedente', None)
        if fecha_res == "":
            fecha_res = None
        ruta_traslado = getattr(matricula, 'ruta_documento_traslado', None)
        obs_final = " | ".join(obs_acumuladas_nueva) if obs_acumuladas_nueva else None

        query = """
            INSERT INTO matricula (
                numero_correlativo, anio_escolar, id_estudiante, id_establecimiento, 
                fecha_matricula, fecha_ingreso_curso, nivel_ensenanza, curso, estado, 
                cod_tipo_ensenanza, cod_grado, letra_curso, id_usuario_ejecutor,
                es_excedente, numero_resolucion_excedente, fecha_resolucion_excedente,
                es_alumno_practica,
                opcion_religion, acepta_compromiso, autoriza_entrevista, autoriza_imagen, metodo_firma, estado_firma,
                observaciones, ruta_documento_traslado
            ) 
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pendiente', %s, %s) 
            RETURNING id_matricula;
        """
        valores = (
            nuevo_correlativo, matricula.anio_escolar, matricula.id_estudiante, 
            matricula.id_establecimiento, matricula.fecha_matricula, matricula.fecha_matricula, matricula.nivel_ensenanza, 
            matricula.curso, estado_inicial_matricula(matricula.metodo_firma), 
            getattr(matricula, 'cod_tipo_ensenanza', None), getattr(matricula, 'cod_grado', None), 
            getattr(matricula, 'letra_curso', None), matricula.id_usuario_ejecutor,
            es_excedente, num_resolucion, fecha_res, es_practica, matricula.opcion_religion, matricula.acepta_compromiso, 
            matricula.autoriza_entrevista, matricula.autoriza_imagen, 
            matricula.metodo_firma,
            obs_final,
            ruta_traslado
        )
        cursor.execute(query, valores)
        nuevo_id = cursor.fetchone()[0]
        sae_service.cerrar_tras_matricula(cursor, ev_sae, matricula.anio_escolar, matricula.id_establecimiento, nuevo_id)
        cursor.execute("UPDATE matricula SET tipo_matricula = %s WHERE id_matricula = %s",
                       (getattr(matricula, 'tipo_matricula', None) or 'Definitiva', nuevo_id))
        
        # Alerta al colegio de origen (steering 26): solo registra; no anula ni cambia el traspaso de arriba.
        from services import alerta_otro_colegio_service  # import diferido (evita ciclo)
        alertas_origen = alerta_otro_colegio_service.registrar_alertas(
            cursor, matriculas_previas, matricula.anio_escolar, matricula.id_establecimiento, matricula.id_estudiante,
            nuevo_id, matricula.curso, nombre_est_dest, matricula.id_usuario_ejecutor)

        # Colegios de adultos sin apoderado: el alumno queda como su propio apoderado titular (firma en SIMPLE).
        if adultos.es_establecimiento_sin_apoderado(cursor, matricula.id_establecimiento):
            adultos.asegurar_apoderado_propio(cursor, matricula.id_estudiante)
        invitacion = None
        # MatriculaCreate no trae 'estado': se usa el estado con que realmente se guardo (antes era None y la
        # invitacion a firmar nunca salia para matriculas nuevas con firma digital).
        if reglas_correo_estado.puede_invitar(None, estado_inicial_matricula(matricula.metodo_firma), matricula.metodo_firma):
            from services import correo_estado_service  # import diferido (evita ciclo)
            invitacion = correo_estado_service.preparar_invitacion(cursor, nuevo_id)
        conn.commit()
        return {"mensaje": f"Matrícula creada. Se asignó automáticamente el folio #{nuevo_correlativo}.", "id_matricula": nuevo_id, "correlativo_asignado": nuevo_correlativo, "alertas_origen": alertas_origen, "invitacion_firma": invitacion}
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        cursor.close()
        conn.close()

def enviar_confirmacion_matricula_bg(id_matricula: int):
    """Tarea en segundo plano: avisa al apoderado titular que su matrícula quedó registrada.
    Nunca lanza: un fallo de correo o de BD no puede afectar la matrícula ya creada."""
    try:
        from services.email_service import enviar_correo_confirmacion_matricula  # import diferido
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT a.correo_electronico, e.nombres, e.apellido_paterno, e.apellido_materno,
                       est.nombre, m.curso, m.anio_escolar
                FROM matricula m
                INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante
                INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
                LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
                WHERE m.id_matricula = %s
            """, (id_matricula,))
            fila = cur.fetchone()
            cur.close()
        finally:
            conn.close()
        if not fila or not (fila[0] or "").strip():
            return False, "El apoderado titular no tiene correo registrado."
        nombre = " ".join(p for p in (fila[1], fila[2], fila[3]) if p)
        return enviar_correo_confirmacion_matricula(fila[0].strip(), nombre, fila[4], fila[5], fila[6])
    except Exception as e:
        print(f"[EMAIL] No se pudo enviar la confirmación de la matrícula {id_matricula}: {e}")
        return False, str(e)


def actualizar_estado_matricula_db(id_matricula: int, matricula, usuario_actual: dict = None, background_tasks = None):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id_establecimiento, anio_escolar, curso FROM matricula WHERE id_matricula = %s", (id_matricula,))
        mat_row = cursor.fetchone()
        if not mat_row:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada")

        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or mat_row[0] != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para modificar matrículas de otro establecimiento.")
            exigir_curso_en_alcance(usuario_actual, mat_row[1], mat_row[2])

        mensaje_alerta = ""
        estado_a_guardar = matricula.estado

        # Si se solicita retiro, NO se oficializa de inmediato: queda en 'Pendiente Retiro'
        # hasta que el apoderado complete obligatoriamente la encuesta.
        if matricula.estado == "Retirado":
            estado_a_guardar = "Pendiente Retiro"
            matricula.observaciones = f"Solicitud de retiro iniciada ({matricula.fecha_retiro or datetime.now().strftime('%Y-%m-%d')}). En espera de formalización mediante encuesta obligatoria del apoderado."
            matricula.motivo_retiro = "Pendiente de respuesta mediante cuestionario autoaplicado."

        cursor.execute("""
            UPDATE matricula SET estado = %s, fecha_retiro = %s, motivo_retiro = %s, observaciones = %s, id_usuario_ejecutor = %s WHERE id_matricula = %s RETURNING id_matricula;
        """, (estado_a_guardar, matricula.fecha_retiro, matricula.motivo_retiro, matricula.observaciones, matricula.id_usuario_ejecutor, id_matricula))
        
        if not cursor.fetchone(): 
            raise HTTPException(status_code=404, detail="Matrícula no encontrada")

        if matricula.estado == "Retirado":
            cursor.execute("""
                SELECT m.numero_correlativo, m.anio_escolar, m.nivel_ensenanza, m.curso, m.fecha_matricula,
                       e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno, e.sexo,
                       m.estado, m.fecha_retiro, m.motivo_cambio_curso, est.nombre, est.rbd,
                       a.rut_pasaporte, a.nombres, a.apellido_paterno, a.apellido_materno, e.domicilio,
                       a.correo_electronico
                FROM matricula m 
                INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante 
                INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
                LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
                WHERE m.id_matricula = %s
            """, (id_matricula,))
            datos = cursor.fetchone()
            correo_ingresado = getattr(matricula, 'correo_destino', None)
            correo_apoderado = correo_ingresado if correo_ingresado else (datos[20] if datos else None)
            
            if datos and correo_apoderado:
                f_ret = str(matricula.fecha_retiro) if matricula.fecha_retiro else ""
                if background_tasks:
                    background_tasks.add_task(enviar_correo_solicitud_retiro, correo_apoderado, id_matricula, datos[6], f_ret)
                else:
                    exito, msg_error = enviar_correo_solicitud_retiro(correo_apoderado, id_matricula, datos[6], f_ret)
                    if not exito: mensaje_alerta = f"⚠️ Solicitud registrada, pero falló el envío de Gmail: {msg_error}"
            else:
                mensaje_alerta = "⚠️ Solicitud registrada, pero el estudiante NO TIENE apoderado con correo electrónico registrado."

        conn.commit()
        msg_exito = "Solicitud de retiro registrada exitosamente. Se ha enviado el cuestionario obligatorio al apoderado. El retiro se oficializará de forma automática cuando el apoderado complete y envíe la encuesta."
        return {"mensaje": mensaje_alerta if mensaje_alerta else msg_exito}
    except HTTPException:
        # Conserva 403/404 (permisos, alcance por curso) en lugar de convertirlos en 400.
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        cursor.close()
        conn.close()

def guardar_respuesta_cuestionario_db(id_matricula: int, payload):
    """
    Recibe la encuesta de retiro completada por el apoderado:
    1. Valida el RUT del estudiante.
    2. Oficializa el estado a 'Retirado' en la base de datos.
    3. Genera el Certificado Oficial de Retiro.
    4. Envía el Certificado Oficial al correo del apoderado.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT e.run_ipe, m.numero_correlativo, m.anio_escolar, m.nivel_ensenanza, m.curso, m.fecha_matricula,
                   e.nombres, e.apellido_paterno, e.apellido_materno, e.sexo,
                   m.fecha_retiro, m.motivo_cambio_curso, est.nombre, est.rbd,
                   a.rut_pasaporte, a.nombres, a.apellido_paterno, a.apellido_materno, e.domicilio,
                   a.correo_electronico, m.observaciones, m.id_estudiante, m.id_establecimiento, m.estado
            FROM matricula m 
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante 
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
            WHERE m.id_matricula = %s
        """, (id_matricula,))
        datos = cur.fetchone()
        if not datos:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        # El enlace es publico por id: solo formaliza una solicitud de retiro VIGENTE.
        if datos[23] != "Pendiente Retiro":
            raise HTTPException(status_code=409, detail="Esta solicitud de retiro ya no esta vigente.")

        run_bd = str(datos[0]).strip().replace(".", "").upper()
        run_ingresado = str(payload.rut_estudiante).strip().replace(".", "").upper()
        if run_bd != run_ingresado:
            raise HTTPException(status_code=401, detail="El RUT ingresado no coincide con el estudiante registrado.")

        # 1. Almacenar la respuesta confidencial en la tabla segura de encuestas
        cur.execute("""
            CREATE TABLE IF NOT EXISTS encuesta_retiro (
                id_encuesta SERIAL PRIMARY KEY,
                id_matricula INT NOT NULL REFERENCES matricula(id_matricula) ON DELETE CASCADE,
                id_estudiante INT,
                id_establecimiento INT,
                fecha_respuesta TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                respuestas_confidenciales TEXT
            );
        """)
        cur.execute("""
            INSERT INTO encuesta_retiro (id_matricula, id_estudiante, id_establecimiento, respuestas_confidenciales)
            VALUES (%s, %s, %s, %s)
        """, (id_matricula, datos[21], datos[22], payload.motivo_real))

        # 2. Componer la observación pública formal sin filtrar las razones privadas del apoderado
        obs_previa = datos[20] or ""
        obs_limpia = re.sub(r'Solicitud de retiro iniciada.*?\.\s*', '', obs_previa).strip()
        nota_retiro = "Retiro formalizado mediante cuestionario confidencial de apoderado."
        obs_final = f"{obs_limpia} | {nota_retiro}".strip(" |") if obs_limpia else nota_retiro

        # 3. Formalizar el retiro en la base de datos
        cur.execute("""
            UPDATE matricula 
            SET estado = 'Retirado', 
                motivo_retiro = 'Respuesta Apoderado (Confidencial)', 
                observaciones = %s,
                fecha_retiro = COALESCE(fecha_retiro, CURRENT_DATE)
            WHERE id_matricula = %s
        """, (obs_final, id_matricula))

        conn.commit()
    finally:
        cur.close()
        conn.close()

    # Generar Certificado Oficial de Retiro y enviar correo FUERA de la transacción de base de datos
    nom_apod = f"{datos[15] or ''} {datos[16] or ''} {datos[17] or ''}".strip() or "Sin registro"
    domicilio = datos[18] if datos[18] else "los registros del establecimiento"
    f_retiro = datos[10] if datos[10] else datetime.now().strftime('%Y-%m-%d')
    
    datos_alumno = {
        "folio": datos[1], "anio": datos[2], "nivel": datos[3], "curso": datos[4],
        "fecha_matricula": datos[5], "rut": str(datos[0]).strip(),
        "nombre_completo": f"{datos[6]} {datos[7]} {datos[8]}".strip(),
        "sexo": datos[9], "estado": "Retirado", "fecha_retiro": f_retiro,
        "motivo_cambio": datos[11], "nombre_colegio": datos[12], "rbd_colegio": datos[13],
        "rut_apoderado": datos[14] if datos[14] else "Sin registro", 
        "nombre_apoderado": nom_apod, "domicilio": domicilio
    }

    # Codigo RGM-... del registro publico (cae al historico VLP- si la migracion no esta aplicada)
    codigo_verificacion = registrar_certificado("RETIRO", id_matricula, datos_alumno)

    pdf_buffer, _ = generar_certificado_pdf(datos_alumno, "RETIRO", codigo_verificacion)
    pdf_bytes = pdf_buffer.getvalue() if hasattr(pdf_buffer, 'getvalue') else pdf_buffer.read()

    correo_apoderado = datos[19]
    if correo_apoderado:
        try:
            enviar_correo_confirmacion_retiro(correo_apoderado, id_matricula, datos_alumno['nombre_completo'], pdf_bytes)
        except Exception as mail_err:
            print(f"Advertencia al enviar correo de confirmación de retiro: {mail_err}")

    return {"mensaje": "Cuestionario procesado exitosamente. El retiro del estudiante ha sido formalizado y se ha emitido el Certificado Oficial."}

def guardar_respuesta_cuestionario_curso_db(id_matricula: int, payload):
    """
    Recibe la justificación de cambio de curso completada por el apoderado:
    1. Valida el RUT del estudiante.
    2. Lee la solicitud pendiente (PENDIENTE_TRASLADO|cod_plan|nuevo_curso).
    3. Asigna atómicamente el nuevo correlativo en la sala de destino y cambia el curso.
    4. Genera el Comprobante Oficial de Traslado.
    5. Envía el comprobante al correo del apoderado.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT e.run_ipe, m.curso, m.id_establecimiento, m.anio_escolar, m.numero_correlativo,
                   m.motivo_cambio_curso, m.observaciones, e.nombres, e.apellido_paterno, e.apellido_materno,
                   e.sexo, m.estado, m.fecha_matricula, m.fecha_retiro, est.nombre, est.rbd,
                   a.rut_pasaporte, a.nombres, a.apellido_paterno, a.apellido_materno, e.domicilio,
                   a.correo_electronico, m.nivel_ensenanza
            FROM matricula m 
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante 
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
            WHERE m.id_matricula = %s
        """, (id_matricula,))
        datos = cur.fetchone()
        if not datos:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")

        run_bd = str(datos[0]).strip().replace(".", "").upper()
        run_ingresado = str(payload.rut_estudiante).strip().replace(".", "").upper()
        if run_bd != run_ingresado:
            raise HTTPException(status_code=401, detail="El RUT ingresado no coincide con el estudiante registrado.")

        curso_anterior = datos[1]
        id_establecimiento = datos[2]
        anio_escolar = datos[3]
        folio_antiguo = datos[4]
        motivo_actual = datos[5] or ""
        obs_actual = datos[6] or ""

        # Verificar si hay una solicitud pendiente con formato PENDIENTE_TRASLADO|cod_plan|nuevo_curso
        if motivo_actual.startswith("PENDIENTE_TRASLADO|"):
            partes = motivo_actual.split("|")
            nuevo_cod = int(partes[1])
            nuevo_curso = normalizar_texto_curso(partes[2])
        else:
            # Si ya fue trasladado previamente o formato legacy, solo guardar motivo
            cur.execute("UPDATE matricula SET motivo_cambio_curso = %s WHERE id_matricula = %s", (payload.motivo_real, id_matricula))
            conn.commit()
            return {"mensaje": "Motivo de traslado guardado con éxito."}

        # Bloqueo atómico a nivel de curso/colegio/año
        clave_bloqueo = f"{id_establecimiento}-{anio_escolar}-{nuevo_curso}"
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (clave_bloqueo,))

        # Validar capacidad de sala antes de aplicar el traslado definitivo
        cur.execute("""
            SELECT COUNT(*) 
            FROM matricula 
            WHERE id_establecimiento = %s AND anio_escolar = %s AND curso = %s AND estado = 'Activa'
        """, (id_establecimiento, anio_escolar, nuevo_curso))
        matriculados_activos = cur.fetchone()[0]

        rbd_colegio = datos[15]
        nivel_str = formatear_nivel_curso(nuevo_curso)
        capacidad_maxima = obtener_capacidad_curso(rbd_colegio, anio_escolar, nivel_str, cur=cur)

        if matriculados_activos >= capacidad_maxima:
            raise HTTPException(
                status_code=400,
                detail=f"El curso '{nuevo_curso}' ha alcanzado su capacidad máxima permitida ({matriculados_activos}/{capacidad_maxima} cupos). No es posible concretar el traslado."
            )

        if usa_correlativo_ede(anio_escolar):
            nuevo_correlativo = correlativo_tras_cambio_curso(
                cur, id_establecimiento, anio_escolar, _cod_actual_matricula(cur, id_matricula), nuevo_cod, folio_antiguo)
        else:
            cur.execute("""
                SELECT COALESCE(MAX(numero_correlativo), 0) 
                FROM matricula 
                WHERE id_establecimiento = %s AND anio_escolar = %s AND curso = %s
            """, (id_establecimiento, anio_escolar, nuevo_curso))
            nuevo_correlativo = cur.fetchone()[0] + 1

        obs_actualizada = f"{obs_actual}\n[{datetime.now().strftime('%Y-%m-%d')}] Traslado formalizado tras justificación del apoderado. De '{curso_anterior}' (Folio #{folio_antiguo}) a '{nuevo_curso}' (Folio #{nuevo_correlativo})."

        # Aplicar el cambio de curso oficial
        cur.execute("""
            UPDATE matricula 
            SET cod_tipo_ensenanza = %s, curso = %s, numero_correlativo = %s, motivo_cambio_curso = %s, observaciones = %s, fecha_ingreso_curso = CURRENT_DATE 
            WHERE id_matricula = %s
        """, (nuevo_cod, nuevo_curso, nuevo_correlativo, payload.motivo_real, obs_actualizada.strip(), id_matricula))

        conn.commit()
    finally:
        cur.close()
        conn.close()

    # Generar comprobante oficial de traslado y enviar correo FUERA de la transacción de base de datos
    nombre_completo = f"{datos[7]} {datos[8]} {datos[9]}".strip()
    nom_apod = f"{datos[17] or ''} {datos[18] or ''} {datos[19] or ''}".strip() or "Sin registro"
    domicilio = datos[20] if datos[20] else "los registros del establecimiento"

    datos_alumno = {
        "folio": nuevo_correlativo, "anio": anio_escolar, "nivel": datos[22], "curso": nuevo_curso,
        "fecha_matricula": datos[12], "rut": str(datos[0]).strip(),
        "nombre_completo": nombre_completo,
        "sexo": datos[10], "estado": datos[11], "fecha_retiro": datos[13],
        "motivo_cambio": payload.motivo_real, "nombre_colegio": datos[14], "rbd_colegio": datos[15],
        "rut_apoderado": datos[16] if datos[16] else "Sin registro", 
        "nombre_apoderado": nom_apod, "domicilio": domicilio
    }

    codigo_verificacion = registrar_certificado("CAMBIO_CURSO", id_matricula, datos_alumno)

    pdf_buffer, _ = generar_certificado_pdf(datos_alumno, "CAMBIO_CURSO", codigo_verificacion)
    pdf_bytes = pdf_buffer.getvalue() if hasattr(pdf_buffer, 'getvalue') else pdf_buffer.read()

    correo_apoderado = datos[21]
    if correo_apoderado:
        try:
            enviar_correo_confirmacion_cambio_curso(correo_apoderado, id_matricula, nombre_completo, nuevo_curso, pdf_bytes)
        except Exception as mail_err:
            print(f"Advertencia al enviar correo de confirmación de cambio de curso: {mail_err}")

    return {"mensaje": "Justificación recibida exitosamente. El cambio de curso ha sido aplicado y la constancia oficial fue emitida."}

def _grado_letra_destino(cur, id_establecimiento, anio, cod_tipo, curso_texto):
    """(cod_grado, letra) del curso destino de un cambio de curso: primero la tabla `curso` (por clave del texto, en la etiqueta o en
    curso_textos); si no esta, el texto (parseo_cursos). Mantiene cod_grado y letra_curso coherentes con el curso."""
    clave = clave_curso(curso_texto)
    try:
        cur.execute("SAVEPOINT cambio_curso_dest")
        cur.execute("SELECT cod_grado, letra, curso_etiqueta, curso_textos FROM matriculas.curso "
                    "WHERE anio = %s AND id_establecimiento = %s AND cod_tipo_ensenanza = %s", (anio, id_establecimiento, cod_tipo))
        filas = cur.fetchall()
        cur.execute("RELEASE SAVEPOINT cambio_curso_dest")
        for g, letra, etiqueta, textos in filas:
            if clave in {clave_curso(x) for x in [etiqueta, *(textos or [])] if x}:
                return g, (letra or "").strip().upper()[:5]
    except Exception:
        cur.execute("ROLLBACK TO SAVEPOINT cambio_curso_dest")
    from parseo_cursos import parsear_curso
    p = parsear_curso(curso_texto)
    return (p["grado"], p["letra"]) if p else (None, None)
def registrar_cambio_curso_db(id_matricula: int, req, usuario_actual: dict = None, background_tasks = None):
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT m.anio_escolar, m.estado, m.curso, m.observaciones, e.nombres, a.correo_electronico,
                   m.numero_correlativo, m.nivel_ensenanza, m.fecha_matricula, e.run_ipe, e.apellido_paterno,
                   e.apellido_materno, e.sexo, m.fecha_retiro, est.nombre, est.rbd, a.rut_pasaporte,
                   a.nombres, a.apellido_paterno, a.apellido_materno, e.domicilio, m.id_establecimiento
            FROM matricula m
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
            WHERE m.id_matricula = %s
        """, (id_matricula,))
        datos = cur.fetchone()
        
        if not datos: raise HTTPException(status_code=404, detail="Matrícula no encontrada")
        if datos[0] not in anios_matricula_permitidos(): raise HTTPException(status_code=400, detail="Solo se puede cambiar curso en el año vigente o en el año de admisión abierto.")
        if datos[1] not in ('Activa', 'Pendiente Firma'): raise HTTPException(status_code=400, detail="El alumno debe estar activo o con la firma pendiente.")
            
        id_establecimiento = datos[21]
        curso_actual = datos[2] or ""

        if req.nuevo_curso and req.nuevo_curso.strip().lower() == curso_actual.strip().lower():
            raise HTTPException(
                status_code=400, 
                detail=f"El estudiante ya se encuentra matriculado en el curso '{curso_actual}'. Seleccione un curso distinto para el traslado."
            )

        rank_actual = obtener_rango_curso(curso_actual, datos[7])
        rank_nuevo = obtener_rango_curso(req.nuevo_curso)
        corregir_nivel = bool(getattr(req, "corregir_nivel", False))
        motivo_req = (getattr(req, "motivo_cambio_curso", None) or "").strip()
        if corregir_nivel and rank_nuevo != rank_actual and not (10 <= len(motivo_req) <= 500):
            raise HTTPException(status_code=422, detail="Para corregir el nivel (error de registro) indique el motivo, de 10 a 500 caracteres.")
        if not corregir_nivel and rank_nuevo > 0 and rank_actual > 0 and rank_nuevo < rank_actual:
            raise HTTPException(
                status_code=400,
                detail=f"No está permitido cambiar al estudiante a un curso inferior al actual. "
                       f"Curso actual: '{curso_actual}', curso solicitado: '{req.nuevo_curso}'."
            )

        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or id_establecimiento != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para cambiar curso a estudiantes de otro establecimiento.")
            # Alcance por curso: tanto el curso de origen como el de destino deben estar asignados.
            exigir_curso_en_alcance(usuario_actual, datos[0], curso_actual)
            exigir_curso_en_alcance(usuario_actual, datos[0], req.nuevo_curso)

        # VALIDAR CAPACIDAD DE SALA ANTES DE REGISTRAR SOLICITUD
        cur.execute("""
            SELECT COUNT(*) 
            FROM matricula 
            WHERE id_establecimiento = %s 
              AND anio_escolar = %s 
              AND TRIM(curso) = TRIM(%s) 
              AND estado IN ('Activa', 'Pendiente Firma')
        """, (id_establecimiento, datos[0], req.nuevo_curso))
        matriculados_activos = cur.fetchone()[0]

        rbd_colegio = datos[15]
        nivel_str = formatear_nivel_curso(req.nuevo_curso)
        capacidad_maxima = obtener_capacidad_curso(rbd_colegio, datos[0], nivel_str, cur=cur)

        if matriculados_activos >= capacidad_maxima:
            raise HTTPException(
                status_code=400, 
                detail=f"El curso '{req.nuevo_curso}' ha alcanzado su capacidad máxima ({matriculados_activos}/{capacidad_maxima} cupos). No es posible solicitar el traslado hacia un curso lleno."
            )

        # Sobrecupo segun la oferta educativa (steering 23): solo el Director/a o TI cambian hacia un curso sin vacantes.
        from services import oferta_service  # import diferido (evita ciclo)
        oferta_service.exigir_vacante_curso(cur, usuario_actual or {}, id_establecimiento, datos[0], req.nuevo_curso)

        # CAMBIO DE CURSO DIRECTO (el establecimiento es testigo de fe; no requiere
        # justificación del apoderado ni correo). Se aplica al instante:
        # mueve el curso, asigna el folio nuevo de forma atómica, y registra el
        # motivo opcional que indique el funcionario. Las validaciones de arriba
        # (activo, año vigente, no regresión, capacidad) ya pasaron.
        anio_escolar = datos[0]
        folio_antiguo = datos[6]
        nuevo_cod = req.cod_tipo_ensenanza
        # Texto canonico (services.utils), el de curso.curso_textos; NO el normalizador de comparacion local (minusculas, sin tildes).
        nuevo_curso = normalizar_texto_curso_canonico(req.nuevo_curso)
        grado_dest, letra_dest = _grado_letra_destino(cur, id_establecimiento, anio_escolar, nuevo_cod, req.nuevo_curso)
        motivo = (getattr(req, "motivo_cambio_curso", None) or "").strip() or None

        # Bloqueo atómico por curso/colegio/año para que el folio no colisione aunque
        # dos funcionarios muevan alumnos al mismo curso a la vez.
        clave_bloqueo = f"{id_establecimiento}-{anio_escolar}-{nuevo_curso}"
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (clave_bloqueo,))

        if usa_correlativo_ede(anio_escolar):
            nuevo_correlativo = correlativo_tras_cambio_curso(
                cur, id_establecimiento, anio_escolar, _cod_actual_matricula(cur, id_matricula), nuevo_cod, folio_antiguo)
        else:
            cur.execute("""
                SELECT COALESCE(MAX(numero_correlativo), 0)
                FROM matricula
                WHERE id_establecimiento = %s AND anio_escolar = %s AND curso = %s
            """, (id_establecimiento, anio_escolar, nuevo_curso))
            nuevo_correlativo = cur.fetchone()[0] + 1

        etiqueta_traza = "Corrección de nivel (error de registro)" if (corregir_nivel and rank_nuevo != rank_actual) else "Cambio de curso aplicado por el establecimiento"
        traza = (f"[{datetime.now().strftime('%Y-%m-%d')}] {etiqueta_traza}: de '{curso_actual}' (Folio #{folio_antiguo}) a "
                 f"'{nuevo_curso}' (Folio #{nuevo_correlativo})."
                 + (f" Motivo: {motivo}" if motivo else ""))
        nueva_observacion = f"{datos[3] or ''}\n{traza}".strip()

        cur.execute("""
            UPDATE matricula
            SET cod_tipo_ensenanza = %s, curso = %s, numero_correlativo = %s,
                cod_grado = COALESCE(%s, cod_grado), letra_curso = COALESCE(%s, letra_curso), nivel_ensenanza = %s,
                motivo_cambio_curso = %s, observaciones = %s, fecha_ingreso_curso = CURRENT_DATE
            WHERE id_matricula = %s
        """, (nuevo_cod, nuevo_curso, nuevo_correlativo, grado_dest, letra_dest, determinar_nivel_backend(nuevo_curso, nuevo_cod),
              motivo, nueva_observacion, id_matricula))

        conn.commit()
        return {
            "status": "success",
            "mensaje": f"Cambio de curso aplicado: el estudiante ahora está en '{nuevo_curso}' (Folio #{nuevo_correlativo}).",
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close()
        conn.close()


def generar_pdf_certificado_db(id_matricula: int, tipo: str, usuario_actual: dict = None):
    pdf_buffer, rut, _codigo = generar_pdf_certificado_con_codigo_db(id_matricula, tipo, usuario_actual)
    return pdf_buffer, rut
def generar_pdf_certificado_con_codigo_db(id_matricula: int, tipo: str, usuario_actual: dict = None):
    """Igual que generar_pdf_certificado_db pero devuelve tambien el codigo de verificacion: (pdf, rut, codigo)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT m.numero_correlativo, m.anio_escolar, m.nivel_ensenanza, m.curso, m.fecha_matricula,
                   e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno, e.sexo,
                   m.estado, m.fecha_retiro, m.motivo_cambio_curso, est.nombre, est.rbd,
                   a.rut_pasaporte, a.nombres, a.apellido_paterno, a.apellido_materno, e.domicilio,
                   m.id_establecimiento, m.estado_renovacion
            FROM matricula m 
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante 
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
            WHERE m.id_matricula = %s
        """, (id_matricula,))
        datos = cur.fetchone()
        
        if not datos: raise HTTPException(status_code=404, detail="Matrícula no encontrada")
        
        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or datos[20] != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para descargar certificados de otro establecimiento.")
            exigir_curso_en_alcance(usuario_actual, datos[1], datos[3])

        # Candado: no se puede emitir el documento de una matrícula en renovación
        # que aún no ha sido firmada por el apoderado en SIMPLE.
        estado_renov = datos[21]
        if estado_renov in ("Por renovar", "Pendiente firma"):
            raise HTTPException(
                status_code=409,
                detail="No se puede emitir el documento: la matrícula aún no ha sido firmada por el apoderado.",
            )
        
        rut_apod = datos[15] if datos[15] else "Sin registro"
        nom_apod = f"{datos[16] or ''} {datos[17] or ''} {datos[18] or ''}".strip()
        if not nom_apod: nom_apod = "Sin registro"
        domicilio = datos[19] if datos[19] else "los registros del establecimiento"

        datos_alumno = {
            "folio": datos[0], "anio": datos[1], "nivel": datos[2], "curso": datos[3],
            "fecha_matricula": datos[4], "rut": str(datos[5]).strip(),
            "nombre_completo": f"{datos[6]} {datos[7]} {datos[8]}".strip(),
            "sexo": datos[9], "estado": datos[10], "fecha_retiro": datos[11],
            "motivo_cambio": datos[12], "nombre_colegio": datos[13], "rbd_colegio": datos[14],
            "rut_apoderado": rut_apod, "nombre_apoderado": nom_apod, "domicilio": domicilio,
            "id_establecimiento": datos[20], "id_matricula": id_matricula
        }

        # Regla de alumno regular: antes del inicio de clases se emite certificado de matricula (o 409 si se bloquea)
        certificado_regular_service.aplicar_regla(datos_alumno, tipo)
        codigo_verificacion = registrar_certificado(tipo, id_matricula, datos_alumno)

        pdf_buffer, _ = generar_certificado_pdf(datos_alumno, tipo, codigo_verificacion)
        return pdf_buffer, datos_alumno['rut'], codigo_verificacion
    finally:
        cur.close()
        conn.close()

async def procesar_carga_masiva_db(archivos, usuario_actual):
    """
    Carga masiva adaptada para archivos SIGE (.xls / HTML):
    - Detecta traslados/cambios de curso y asigna un nuevo correlativo en el curso de destino.
    - Respeta correlativos de alumnos que continúan en el mismo curso.
    - Procesa en orden cronológico para asegurar que la matrícula activa quede vigente.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        total_alumnos_nuevos = 0
        total_alumnos_actualizados = 0
        total_alumnos_trasladados = 0
        id_ejecutor = usuario_actual.get('id_usuario', 1)
        correlativos_actuales = {}

        for archivo in archivos:
            contenido = await archivo.read()
            tablas = None
            try:
                tablas = pd.read_html(io.BytesIO(contenido), encoding='latin1')
            except Exception:
                try:
                    tablas = pd.read_html(io.BytesIO(contenido), encoding='utf-8')
                except Exception:
                    continue
            
            if not tablas: continue
            df = tablas[0].where(pd.notnull(tablas[0]), None)

            # Ordenar para que si un alumno tiene 2 filas (retirado de un curso y activo en otro),
            # se procese primero el retiro y al final su curso activo definitivo.
            def es_retirado(val):
                s = str(val).strip()
                if not s or s == 'None' or s.startswith('1900'):
                    return 1  # Activo -> procesar al final
                return 0      # Retirado -> procesar primero

            df['orden_activo'] = df['Fecha Retiro'].apply(es_retirado)
            df['f_incorp_dt'] = pd.to_datetime(df['Fecha Incorporación Curso'], errors='coerce')
            df = df.sort_values(by=['orden_activo', 'f_incorp_dt'], ascending=[True, True]).reset_index(drop=True)
            
            for index, row in df.iterrows():
                rbd_excel = str(row.get('RBD', '')).strip()
                id_colegio = usuario_actual.get('id_establecimiento', 1)
                
                if rbd_excel and rbd_excel != 'None':
                    cur.execute("SELECT id_establecimiento FROM establecimiento WHERE rbd = %s", (rbd_excel,))
                    resultado_colegio = cur.fetchone()
                    if resultado_colegio:
                        id_colegio = resultado_colegio[0]
                    else:
                        cur.execute(
                            "INSERT INTO establecimiento (rbd, nombre, tipo_local) VALUES (%s, %s, 'Generado por SIGE') RETURNING id_establecimiento;", 
                            (rbd_excel, f"Colegio RBD {rbd_excel}")
                        )
                        id_colegio = cur.fetchone()[0]

                rut_alumno = str(row.get('Run', '')).strip()
                dv_alumno = str(row.get('Dígito Ver.', '')).strip()
                if rut_alumno == 'None' or not rut_alumno: continue
                run_completo = f"{rut_alumno}-{dv_alumno}"
                
                nombres = str(row.get('Nombres', '')).strip() or "Sin Nombre"
                ap_paterno = str(row.get('Apellido Paterno', '')).strip() or "Sin Apellido"
                ap_materno = str(row.get('Apellido Materno', '')).strip()
                if ap_materno == 'None': ap_materno = ''

                genero_excel = str(row.get('Genero', '')).strip().upper()
                if genero_excel == 'F': sexo_db = "Femenino"
                elif genero_excel == 'M': sexo_db = "Masculino"
                else: sexo_db = "No Informado"
                
                fecha_nac = str(row.get('Fecha Nacimiento', '')).strip()
                # Sin fecha en SIGE: fecha PROVISORIA 1900-01-01 (pendiente de completar), no una fecha que parezca real.
                fecha_nac_str = str(FECHA_NACIMIENTO_PENDIENTE) if not fecha_nac or fecha_nac == 'None' else fecha_nac.split(' ')[0]
                    
                direccion_excel = str(row.get('Dirección', '')).strip()
                comuna_excel = str(row.get('Comuna Residencia', '')).strip()
                dir_limpia = "" if direccion_excel == 'None' else direccion_excel
                comuna_limpia = "" if comuna_excel == 'None' else comuna_excel
                domicilio_final = f"{dir_limpia} {comuna_limpia}".strip() or "Sin registro"

                try: anio_escolar = int(float(row.get('Año', 2026)))
                except: anio_escolar = 2026

                fecha_incorp = str(row.get('Fecha Incorporación Curso', '')).strip()
                fecha_matricula_str = pd.Timestamp.now().strftime('%Y-%m-%d') if not fecha_incorp or fecha_incorp == 'None' else fecha_incorp.split(' ')[0]
                # SIGE entrega la fecha de ingreso al CURSO; se guarda aparte de la fecha de matrícula en el colegio.
                fecha_ingreso_curso_db = None if not fecha_incorp or fecha_incorp == 'None' else fecha_incorp.split(' ')[0]

                fecha_retiro_excel = str(row.get('Fecha Retiro', row.get('Fec. Retiro', ''))).strip()
                estado_matricula = 'Activa'
                fecha_retiro_db = None
                if fecha_retiro_excel and fecha_retiro_excel != 'None':
                    fecha_retiro_limpia = fecha_retiro_excel.split(' ')[0]
                    if not fecha_retiro_limpia.startswith('1900'):
                        estado_matricula = 'Inactiva'
                        fecha_retiro_db = fecha_retiro_limpia

                try: cod_ensenanza = int(float(row.get('Cod Tipo Enseñanza')))
                except: cod_ensenanza = None
                try: cod_grado = int(float(row.get('Cod Grado')))
                except: cod_grado = None

                desc_grado = str(row.get('Desc Grado', '')).strip()
                if desc_grado == 'None': desc_grado = ''
                letra_curso = str(row.get('Letra Curso', '')).strip()
                if letra_curso == 'None': letra_curso = ''

                if cod_ensenanza is not None:
                    # Nombre real del código (catalogo_ensenanza.py). Si el código ya existía con el
                    # texto antiguo 'Importado desde SIGE', se corrige; un nombre válido no se pisa.
                    cur.execute(
                        "INSERT INTO catalogo_tipo_ensenanza (codigo, descripcion) VALUES (%s, %s) "
                        "ON CONFLICT (codigo) DO UPDATE SET descripcion = EXCLUDED.descripcion "
                        "WHERE catalogo_tipo_ensenanza.descripcion = %s;",
                        (cod_ensenanza, nombre_tipo_ensenanza(cod_ensenanza), PLACEHOLDER_SIGE))
                if cod_grado is not None:
                    cur.execute("INSERT INTO catalogo_grado (codigo, descripcion) VALUES (%s, %s) ON CONFLICT (codigo) DO NOTHING;", (cod_grado, desc_grado))

                # Registrar o actualizar estudiante
                cur.execute("""
                    INSERT INTO estudiante (run_ipe, nombres, apellido_paterno, apellido_materno, sexo, fecha_nacimiento, domicilio)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (run_ipe) 
                    DO UPDATE SET nombres = EXCLUDED.nombres, apellido_paterno = EXCLUDED.apellido_paterno, apellido_materno = EXCLUDED.apellido_materno, sexo = EXCLUDED.sexo, fecha_nacimiento = CASE WHEN EXCLUDED.fecha_nacimiento <= DATE '1900-01-01' THEN estudiante.fecha_nacimiento ELSE EXCLUDED.fecha_nacimiento END, domicilio = COALESCE(EXCLUDED.domicilio, estudiante.domicilio)
                    RETURNING id_estudiante;
                """, (run_completo, nombres, ap_paterno, ap_materno, sexo_db, fecha_nac_str, domicilio_final))
                
                resultado_estudiante = cur.fetchone()
                if resultado_estudiante: 
                    id_estudiante = resultado_estudiante[0]
                else:
                    cur.execute("SELECT id_estudiante FROM estudiante WHERE run_ipe = %s", (run_completo,))
                    id_estudiante = cur.fetchone()[0]

                curso_texto = f"{desc_grado} {letra_curso}".strip() if desc_grado else "Sin Asignar"
                curso_texto = normalizar_texto_curso(curso_texto)
                nivel_calculado = determinar_nivel_backend(curso_texto, cod_ensenanza)
                
                # Verificar si el alumno ya tiene matrícula previa en este establecimiento y año
                cur.execute("""
                    SELECT id_matricula, curso, cod_tipo_ensenanza, numero_correlativo 
                    FROM matricula 
                    WHERE id_estudiante = %s AND id_establecimiento = %s AND anio_escolar = %s
                """, (id_estudiante, id_colegio, anio_escolar))
                matricula_existente = cur.fetchone()
                
                if matricula_existente:
                    id_mat_antigua, curso_antiguo, cod_ens_antiguo, folio_antiguo = matricula_existente
                    
                    # ¿El alumno cambió de curso o plan de enseñanza?
                    if curso_antiguo != curso_texto or cod_ens_antiguo != cod_ensenanza:
                        # TRASLADO: Asignar nuevo correlativo en el curso nuevo
                        llave_correlativo = (id_colegio, anio_escolar, cod_ensenanza, curso_texto)
                        if llave_correlativo not in correlativos_actuales:
                            cur.execute("""
                                SELECT COALESCE(MAX(numero_correlativo), 0) FROM matricula 
                                WHERE id_establecimiento = %s AND anio_escolar = %s 
                                  AND cod_tipo_ensenanza IS NOT DISTINCT FROM %s 
                                  AND curso IS NOT DISTINCT FROM %s
                            """, (id_colegio, anio_escolar, cod_ensenanza, curso_texto))
                            correlativos_actuales[llave_correlativo] = cur.fetchone()[0]

                        correlativos_actuales[llave_correlativo] += 1
                        nuevo_correlativo = correlativos_actuales[llave_correlativo]
                        if usa_correlativo_ede(anio_escolar):
                            nuevo_correlativo = correlativo_tras_cambio_curso(
                                cur, id_colegio, anio_escolar, cod_ens_antiguo, cod_ensenanza, folio_antiguo)

                        obs_traslado = f"Trasladado desde '{curso_antiguo}' (Folio anterior: #{folio_antiguo})"
                        cur.execute("""
                            UPDATE matricula SET 
                                cod_tipo_ensenanza = %s, 
                                cod_grado = %s, 
                                letra_curso = %s, 
                                curso = %s, 
                                numero_correlativo = %s, 
                                nivel_ensenanza = %s,
                                fecha_ingreso_curso = COALESCE(%s, fecha_ingreso_curso),
                                fecha_retiro = %s, 
                                estado = %s,
                                motivo_cambio_curso = COALESCE(motivo_cambio_curso, %s),
                                observaciones = CASE 
                                    WHEN observaciones IS NULL OR observaciones = '' THEN %s
                                    WHEN observaciones LIKE %s THEN observaciones
                                    ELSE CONCAT(observaciones, ' | ', %s)
                                END
                            WHERE id_matricula = %s
                        """, (
                            cod_ensenanza, cod_grado, letra_curso, curso_texto, 
                            nuevo_correlativo, nivel_calculado, fecha_ingreso_curso_db, fecha_retiro_db, 
                            estado_matricula, obs_traslado, obs_traslado, f"%{obs_traslado}%", obs_traslado, 
                            id_mat_antigua
                        ))
                        total_alumnos_trasladados += 1
                    else:
                        # MISMO CURSO: Mantiene su correlativo original
                        cur.execute("""
                            UPDATE matricula SET 
                                cod_grado = %s, 
                                letra_curso = %s, 
                                fecha_retiro = %s, 
                                estado = %s,
                                nivel_ensenanza = %s
                            WHERE id_matricula = %s
                        """, (cod_grado, letra_curso, fecha_retiro_db, estado_matricula, nivel_calculado, id_mat_antigua))
                        total_alumnos_actualizados += 1
                else:
                    # MATRÍCULA NUEVA
                    llave_correlativo = (id_colegio, anio_escolar, cod_ensenanza, curso_texto)
                    if llave_correlativo not in correlativos_actuales:
                        cur.execute("""
                            SELECT COALESCE(MAX(numero_correlativo), 0) FROM matricula 
                            WHERE id_establecimiento = %s AND anio_escolar = %s 
                              AND cod_tipo_ensenanza IS NOT DISTINCT FROM %s 
                              AND curso IS NOT DISTINCT FROM %s
                        """, (id_colegio, anio_escolar, cod_ensenanza, curso_texto))
                        correlativos_actuales[llave_correlativo] = cur.fetchone()[0]

                    correlativos_actuales[llave_correlativo] += 1
                    nuevo_correlativo = correlativos_actuales[llave_correlativo]
                    if usa_correlativo_ede(anio_escolar):
                        nuevo_correlativo = siguiente_correlativo_ede(cur, id_colegio, anio_escolar, cod_ensenanza)
                    
                    cur.execute("""
                        INSERT INTO matricula (
                            id_estudiante, id_establecimiento, numero_correlativo, estado, 
                            cod_tipo_ensenanza, cod_grado, letra_curso, curso, nivel_ensenanza, 
                            anio_escolar, fecha_matricula, fecha_ingreso_curso, id_usuario_ejecutor, fecha_retiro
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (
                        id_estudiante, id_colegio, nuevo_correlativo, estado_matricula, 
                        cod_ensenanza, cod_grado, letra_curso, curso_texto, nivel_calculado, 
                        anio_escolar, fecha_matricula_str, fecha_ingreso_curso_db, id_ejecutor, fecha_retiro_db
                    ))
                    total_alumnos_nuevos += 1
            
        conn.commit()
        return {
            "mensaje": f"✅ Éxito: {total_alumnos_nuevos} alumnos nuevos matriculados, {total_alumnos_trasladados} cambios de curso reasignados con nuevo folio y {total_alumnos_actualizados} actualizados."
        }
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error en la carga masiva: {str(e)}")
    finally:
        cur.close()
        conn.close()

def obtener_colegio_procedencia_db(rut_estudiante: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT est.nombre, est.rbd, m.estado, m.anio_escolar, m.curso, m.id_establecimiento
            FROM matricula m
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            WHERE (REPLACE(REPLACE(REPLACE(UPPER(e.run_ipe), '.', ''), '-', ''), ' ', '') = REPLACE(REPLACE(REPLACE(UPPER(%s), '.', ''), '-', ''), ' ', '')
               OR e.run_ipe = %s)
              AND m.estado <> 'Anulada'
            ORDER BY m.anio_escolar DESC, m.fecha_matricula DESC, m.id_matricula DESC
            LIMIT 1
        """, (rut_estudiante.strip(), rut_estudiante.strip()))
        
        resultado = cursor.fetchone()
        if not resultado:
            return {"encontrado": False, "colegio_procedencia": "Estudiante Nuevo (Sin registros previos en el sistema)", "id_establecimiento_previo": None}
            
        return {
            "encontrado": True, "colegio_procedencia": resultado[0], "rbd_procedencia": resultado[1],
            "estado_previo": resultado[2], "anio_previo": resultado[3], "curso_previo": resultado[4], "id_establecimiento_previo": resultado[5]
        }
    finally:
        cursor.close()
        conn.close()
        
def filas_estructura_oferta(cur, id_establecimiento, alcance=None):
    """Cursos de la estructura confirmada (oferta_educativa) como filas (anio, cod_tipo_ensenanza, curso_etiqueta).
    Incluye cursos aun sin matriculas (p. ej. un 1° Medio E recien agregado), para poder elegirlos como destino y filtrar.
    Sin tabla o con error devuelve [] (nunca rompe las opciones de filtro). `alcance` acota por curso."""
    if not id_establecimiento:
        return []
    try:
        from services.modulo_academico import existe_tabla
        cur.execute("SAVEPOINT oferta_opciones")
        if not existe_tabla(cur, "oferta_educativa"):
            cur.execute("RELEASE SAVEPOINT oferta_opciones")
            return []
        cur.execute("SELECT anio, cod_tipo_ensenanza, curso_etiqueta FROM matriculas.oferta_educativa "
                    "WHERE id_establecimiento = %s AND curso_etiqueta IS NOT NULL AND btrim(curso_etiqueta) <> ''",
                    (id_establecimiento,))
        filas = cur.fetchall()
        cur.execute("RELEASE SAVEPOINT oferta_opciones")
    except Exception:
        try:
            cur.execute("ROLLBACK TO SAVEPOINT oferta_opciones")
        except Exception:
            pass
        return []
    return [(a, c, e) for a, c, e in filas if filtrar_cursos_permitidos(alcance, a, [e])]
def agregar_estructura_oferta(cur, id_establecimiento, alcance, anios, planes, filas_curso):
    """Suma a anios (set), planes (dict cod->descripcion) y filas_curso los cursos de la oferta, tengan o no matriculas."""
    extra = filas_estructura_oferta(cur, id_establecimiento, alcance)
    if not extra:
        return
    cods = {c for _, c, _ in extra if c is not None and c not in planes}
    if cods:
        try:
            cur.execute("SELECT codigo, descripcion FROM catalogo_tipo_ensenanza WHERE codigo = ANY(%s)", (list(cods),))
            desc = {r[0]: r[1] for r in cur.fetchall()}
        except Exception:
            desc = {}
        for c in cods:
            planes[c] = desc.get(c) or "Sin descripción"
    for anio, cod, etiqueta in extra:
        if anio:
            anios.add(anio)
        filas_curso.append((anio, cod, etiqueta))
def _opciones_filtro_con_alcance(cur, id_establecimiento, alcance) -> dict:
    """Variante de obtener_opciones_filtro_excel para usuarios con alcance por curso: solo
    años/cursos/planes/niveles de los cursos asignados."""
    sql = ("SELECT DISTINCT m.anio_escolar, m.curso, m.cod_tipo_ensenanza, m.nivel_ensenanza, "
           "COALESCE(c.descripcion, 'Sin descripción') FROM matricula m "
           "LEFT JOIN catalogo_tipo_ensenanza c ON m.cod_tipo_ensenanza = c.codigo WHERE m.curso IS NOT NULL")
    params = []
    if id_establecimiento:
        sql += " AND m.id_establecimiento = %s"
        params.append(id_establecimiento)
    cur.execute(sql, tuple(params))
    anios, niveles, planes, filas_curso = set(), set(), {}, []
    for anio, curso, cod, nivel, desc in cur.fetchall():
        if not filtrar_cursos_permitidos(alcance, anio, [curso]):
            continue
        if anio:
            anios.add(anio)
        filas_curso.append((anio, cod, curso))
        if nivel:
            niveles.add(nivel)
        if cod is not None:
            planes[cod] = desc
    agregar_estructura_oferta(cur, id_establecimiento, alcance, anios, planes, filas_curso)
    return {
        "anios": sorted(anios, reverse=True),
        "planes": [{"codigo": k, "descripcion": v} for k, v in sorted(planes.items())],
        "niveles": sorted(niveles),
        **cursos_por_anio_y_plan(filas_curso),
    }


def obtener_opciones_filtro_excel(id_establecimiento: int = None, alcance=None):
    """
    Devuelve los años escolares, cursos, planes de estudio y el mapa
    cursos_por_plan (dict: codigo_plan -> [cursos]) disponibles en la BD.
    Respeta el filtro de establecimiento si se provee.
    Usado para poblar los selects del modal de descarga Excel.
    `alcance` (alcance por curso del usuario; None = sin restricción) acota las opciones.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if alcance is not None:
            return _opciones_filtro_con_alcance(cur, id_establecimiento, alcance)
        filtro_est = "WHERE id_establecimiento = %s" if id_establecimiento else ""
        params = (id_establecimiento,) if id_establecimiento else ()

        # Años disponibles
        cur.execute(
            f"SELECT DISTINCT anio_escolar FROM matricula {filtro_est} ORDER BY anio_escolar DESC",
            params
        )
        anios = [r[0] for r in cur.fetchall() if r[0]]



        # Planes de estudio
        cur.execute(f"""
            SELECT DISTINCT m.cod_tipo_ensenanza, COALESCE(c.descripcion, 'Sin descripción')
            FROM matricula m
            LEFT JOIN catalogo_tipo_ensenanza c ON m.cod_tipo_ensenanza = c.codigo
            {"WHERE m.id_establecimiento = %s" if id_establecimiento else ""}
            ORDER BY m.cod_tipo_ensenanza ASC
        """, params)
        planes = [{"codigo": r[0], "descripcion": r[1]} for r in cur.fetchall() if r[0]]

        # Cursos por anio y plan en una sola consulta; las variantes de un mismo curso (mayusculas, tildes,
        # espacios) se unen por clave en una sola etiqueta canonica (filtros_curso).
        cur.execute(f"""
            SELECT DISTINCT anio_escolar, cod_tipo_ensenanza, curso
            FROM matricula
            {filtro_est}
        """, params)
        filas_curso = list(cur.fetchall())
        anios_set, planes_map = set(anios), {p['codigo']: p['descripcion'] for p in planes}
        agregar_estructura_oferta(cur, id_establecimiento, None, anios_set, planes_map, filas_curso)
        anios = sorted(anios_set, reverse=True)
        planes = [{'codigo': k, 'descripcion': v} for k, v in sorted(planes_map.items())]
        listas_cursos = cursos_por_anio_y_plan(filas_curso)

        # Niveles de enseñanza (para el Libro de Matrícula). Campo aditivo: los
        # consumidores antiguos lo ignoran.
        cur.execute(
            f"SELECT DISTINCT nivel_ensenanza FROM matricula {filtro_est} ORDER BY nivel_ensenanza ASC",
            params
        )
        niveles = [r[0] for r in cur.fetchall() if r[0]]

        return {
            "anios": anios,
            "planes": planes,
            "niveles": niveles,
            **listas_cursos,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error al obtener opciones de filtro: " + str(e))
    finally:
        cur.close()
        conn.close()


def obtener_conteo_alumnos_por_curso_db(id_establecimiento: int, anio: int = None, alcance=None) -> dict:
    """
    Devuelve la cantidad de estudiantes activos por curso en un establecimiento y año escolar,
    así como el RBD institucional.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT rbd FROM establecimiento WHERE id_establecimiento = %s", (id_establecimiento,))
        row_est = cur.fetchone()
        rbd = row_est[0] if row_est else None

        if anio is None:
            cur.execute("SELECT MAX(anio_escolar) FROM matricula WHERE id_establecimiento = %s", (id_establecimiento,))
            row_max = cur.fetchone()
            anio = row_max[0] if (row_max and row_max[0]) else datetime.now().year

        cur.execute("""
            SELECT curso, COUNT(*)
            FROM matricula
            WHERE id_establecimiento = %s 
              AND anio_escolar = %s 
              AND estado = 'Activa'
            GROUP BY curso
            ORDER BY curso ASC
        """, (id_establecimiento, anio))
        filas = cur.fetchall()
        conteo = {}
        # Se suman las variantes de un mismo curso (mayusculas/espacios) bajo su etiqueta canonica.
        for texto_curso, cantidad in filas:
            if texto_curso:
                etiqueta = etiqueta_curso(texto_curso)
                conteo[etiqueta] = conteo.get(etiqueta, 0) + cantidad
        if alcance is not None:
            permitidos = set(filtrar_cursos_permitidos(alcance, anio, list(conteo)))
            conteo = {k: v for k, v in conteo.items() if k in permitidos}

        return {
            "rbd": rbd,
            "anio": anio,
            "conteo": conteo
        }
    finally:
        cur.close()
        conn.close()


def obtener_estudiantes_curso_db(id_establecimiento: int, anio: int, curso: str, alcance=None) -> list:
    """
    Devuelve la nómina de estudiantes activos inscritos en un curso específico.
    Con alcance por curso, un curso fuera de los asignados devuelve la lista vacía.
    """
    if alcance is not None and not filtrar_cursos_permitidos(alcance, anio, [(curso or "").strip()]):
        return []
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT m.id_matricula, m.numero_correlativo, e.nombres, e.apellido_paterno, e.apellido_materno, e.run_ipe
            FROM matricula m
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante
            WHERE m.id_establecimiento = %s 
              AND m.anio_escolar = %s 
              AND """ + sql_clave("m.curso") + """ = %s
              AND m.estado = 'Activa'
            ORDER BY m.numero_correlativo ASC, e.apellido_paterno ASC
        """, (id_establecimiento, anio, clave_curso(curso)))
        filas = cur.fetchall()
        return [
            {
                "id_matricula": r[0],
                "numero_correlativo": r[1],
                "nombre_completo": f"{r[2]} {r[3]} {r[4] or ''}".strip(),
                "run": r[5]
            }
            for r in filas
        ]
    finally:
        cur.close()
        conn.close()


def exportar_matriculas_excel_service(id_establecimiento: int = None, anio: str = None, codigo_plan: str = None, curso: str = None, contador: list = None):
    """
    Extrae las matrículas con TODA la información disponible del alumno, apoderados
    y ficha de salud, y genera un libro Excel (.xlsx) con 4 pestañas organizadas.
    Si id_establecimiento es None, exporta todos los establecimientos (uso SLEP global).
    """
    conn = get_db_connection()
    cur = conn.cursor()

    try:
        # ---------------------------------------------------------------
        # 1. Consulta principal: matrícula + estudiante completo + est.
        # ---------------------------------------------------------------
        query = """
            SELECT
                -- Matrícula
                m.id_matricula,
                est.nombre              AS establecimiento,
                m.numero_correlativo,
                m.anio_escolar,
                m.estado,
                m.fecha_matricula,
                m.fecha_retiro,
                m.motivo_retiro,
                m.nivel_ensenanza,
                m.curso,
                m.letra_curso,
                m.cod_tipo_ensenanza,
                m.es_excedente,
                m.numero_resolucion_excedente,
                m.es_alumno_practica,
                m.opcion_religion,
                -- Estudiante
                e.run_ipe,
                e.nombres,
                e.apellido_paterno,
                e.apellido_materno,
                e.sexo,
                e.fecha_nacimiento,
                e.domicilio,
                -- Apoderado Principal
                ap.rut_pasaporte        AS ap_rut,
                ap.nombres              AS ap_nombres,
                ap.apellido_paterno     AS ap_ap_pat,
                ap.apellido_materno     AS ap_ap_mat,
                ap.telefono             AS ap_telefono,
                ap.correo_electronico   AS ap_correo,
                ap.domicilio            AS ap_domicilio,
                ap.relacion_estudiante  AS ap_relacion,
                -- Apoderado Suplente
                asup.rut_pasaporte      AS as_rut,
                asup.nombres            AS as_nombres,
                asup.apellido_paterno   AS as_ap_pat,
                asup.apellido_materno   AS as_ap_mat,
                asup.telefono           AS as_telefono,
                asup.correo_electronico AS as_correo,
                asup.domicilio          AS as_domicilio,
                asup.relacion_estudiante AS as_relacion,
                -- Ficha de Salud
                fs.sistema_salud,
                fs.letra_fonasa,
                fs.cesfam,
                fs.centro_emergencia,
                fs.alergias,
                fs.diagnostico_medico,
                fs.medico_tratante,
                fs.medicamento,
                fs.nee,
                fs.nee_tipo
            FROM matricula m
            INNER JOIN estudiante e        ON m.id_estudiante      = e.id_estudiante
            LEFT JOIN apoderado ap         ON e.id_apoderado_principal = ap.id_apoderado
            LEFT JOIN apoderado asup       ON e.id_apoderado_suplente  = asup.id_apoderado
            LEFT JOIN ficha_salud fs       ON e.id_estudiante      = fs.id_estudiante
            LEFT JOIN establecimiento est  ON m.id_establecimiento  = est.id_establecimiento
            WHERE 1=1
        """
        params = []

        if id_establecimiento:
            query += " AND m.id_establecimiento = %s"
            params.append(id_establecimiento)
        if anio:
            query += " AND m.anio_escolar = %s"
            params.append(int(anio))
        if codigo_plan:
            query += " AND m.cod_tipo_ensenanza = %s"
            params.append(int(codigo_plan))
        if curso and curso.strip():
            sql_curso, params_curso = condicion_curso("m.curso", curso)
            if sql_curso:
                query += f" AND {sql_curso}"
                params.extend(params_curso)

        query += " ORDER BY est.nombre ASC, m.anio_escolar DESC, m.curso ASC, e.apellido_paterno ASC"

        cur.execute(query, tuple(params))
        filas = cur.fetchall()
        if contador is not None:
            contador.append(len(filas))

        # ---------------------------------------------------------------
        # 2. Crear libro Excel con estilo de cabeceras
        # ---------------------------------------------------------------
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter

        wb = openpyxl.Workbook()

        COLOR_MATRICULA  = "1F3864"   # azul oscuro
        COLOR_ESTUDIANTE = "1F6464"   # verde azulado
        COLOR_APOD_PRINC = "6A4C93"   # violeta
        COLOR_APOD_SUPL  = "C25B00"   # naranja oscuro
        COLOR_SALUD      = "8B0000"   # rojo oscuro

        def estilizar_hoja(ws, encabezados, color_hex):
            """Aplica formato a la fila de encabezados."""
            fill = PatternFill("solid", fgColor=color_hex)
            font = Font(bold=True, color="FFFFFF", size=10)
            border_side = Side(style="thin", color="CCCCCC")
            borde = Border(left=border_side, right=border_side,
                           top=border_side, bottom=border_side)
            ws.append(encabezados)
            for col_idx, _ in enumerate(encabezados, start=1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = fill
                cell.font = font
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = borde
                ws.column_dimensions[get_column_letter(col_idx)].width = max(14, len(str(encabezados[col_idx - 1])) + 4)
            ws.row_dimensions[1].height = 32
            ws.freeze_panes = "A2"

        # ---------------------------------------------------------------
        # HOJA 1 — Matrícula (datos académicos + identificación estudiante)
        # ---------------------------------------------------------------
        ws1 = wb.active
        ws1.title = "Matrícula"
        enc1 = [
            "ID Matrícula", "Establecimiento", "N° Correlativo", "Año Escolar",
            "Estado", "Fecha Matrícula", "Fecha Retiro", "Motivo Retiro",
            "Nivel", "Curso", "Letra Curso", "Cód. Enseñanza",
            "Excedente", "N° Resolución Excedente", "Alumno Práctica", "Opción Religión",
            # Estudiante — identificación
            "RUT/IPE Estudiante", "Nombres", "Ap. Paterno", "Ap. Materno",
            "Sexo", "Fecha Nacimiento", "Domicilio Estudiante",
        ]
        estilizar_hoja(ws1, enc1, COLOR_MATRICULA)
        for f in filas:
            fila_ws1 = (
                f[0],   # id_matricula
                f[1],   # establecimiento
                f[2],   # correlativo
                f[3],   # anio
                f[4],   # estado
                str(f[5]) if f[5] else "",   # fecha_matricula
                str(f[6]) if f[6] else "",   # fecha_retiro
                f[7] or "",                  # motivo_retiro
                f[8],   # nivel
                f[9],   # curso
                f[10],  # letra_curso
                f[11],  # cod_tipo_ensenanza
                "Sí" if f[12] else "No",    # es_excedente
                f[13] or "",                 # num_resolucion
                "Sí" if f[14] else "No",    # es_alumno_practica
                f[15] or "",                 # opcion_religion
                f[16],  # run_ipe
                f[17],  # nombres
                f[18],  # ap_paterno
                f[19],  # ap_materno
                f[20],  # sexo
                str(f[21]) if f[21] else "",  # fecha_nacimiento
                f[22] or "",                  # domicilio
            )
            ws1.append(fila_ws1)

        # ---------------------------------------------------------------
        # HOJA 2 — Apoderado Principal
        # ---------------------------------------------------------------
        ws2 = wb.create_sheet("Apoderado Principal")
        enc2 = [
            "ID Matrícula", "RUT/IPE Estudiante", "Nombres Estudiante", "Ap. Paterno", "Ap. Materno",
            "RUT Apoderado", "Nombres Apoderado", "Ap. Paterno Apod.", "Ap. Materno Apod.",
            "Teléfono", "Correo Electrónico", "Domicilio Apoderado", "Relación con Estudiante",
        ]
        estilizar_hoja(ws2, enc2, COLOR_APOD_PRINC)
        for f in filas:
            ws2.append((
                f[0], f[16], f[17], f[18], f[19],
                f[23] or "", f[24] or "", f[25] or "", f[26] or "",
                f[27] or "", f[28] or "", f[29] or "", f[30] or "",
            ))

        # ---------------------------------------------------------------
        # HOJA 3 — Apoderado Suplente
        # ---------------------------------------------------------------
        ws3 = wb.create_sheet("Apoderado Suplente")
        enc3 = [
            "ID Matrícula", "RUT/IPE Estudiante", "Nombres Estudiante", "Ap. Paterno", "Ap. Materno",
            "RUT Apoderado Suplente", "Nombres", "Ap. Paterno Supl.", "Ap. Materno Supl.",
            "Teléfono", "Correo Electrónico", "Domicilio", "Relación con Estudiante",
        ]
        estilizar_hoja(ws3, enc3, COLOR_APOD_SUPL)
        for f in filas:
            # Solo agregar fila si el suplente tiene RUT registrado
            tiene_suplente = bool(f[31])
            ws3.append((
                f[0], f[16], f[17], f[18], f[19],
                f[31] or "Sin suplente registrado",
                f[32] or "", f[33] or "", f[34] or "",
                f[35] or "", f[36] or "", f[37] or "", f[38] or "",
            ) if tiene_suplente else (
                f[0], f[16], f[17], f[18], f[19],
                "Sin apoderado suplente", "", "", "", "", "", "", "",
            ))

        # ---------------------------------------------------------------
        # HOJA 4 — Ficha de Salud
        # ---------------------------------------------------------------
        ws4 = wb.create_sheet("Ficha de Salud")
        enc4 = [
            "ID Matrícula", "RUT/IPE Estudiante", "Nombres Estudiante", "Ap. Paterno", "Ap. Materno",
            "Sistema de Salud", "Letra FONASA", "CESFAM", "Centro de Emergencia",
            "Alergias", "Diagnóstico Médico", "Médico Tratante", "Medicamentos",
            "Necesidad Ed. Especial (NEE)", "Tipo NEE",
        ]
        estilizar_hoja(ws4, enc4, COLOR_SALUD)
        for f in filas:
            ws4.append((
                f[0], f[16], f[17], f[18], f[19],
                f[39] or "No informado",
                f[40] or "",
                f[41] or "No informado",
                f[42] or "No informado",
                f[43] or "",
                f[44] or "No",
                f[45] or "No informado",
                f[46] or "",
                f[47] or "No",
                f[48] or "No aplica",
            ))

        # ---------------------------------------------------------------
        # 3. Guardar en buffer de memoria
        # ---------------------------------------------------------------
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer

    except Exception as e:
        print(f"Error generando Excel: {e}")
        raise HTTPException(status_code=500, detail="Error interno al generar el archivo Excel: " + str(e))
    finally:
        cur.close()
        conn.close()

def parsear_texto_motivo(texto: str):
    if not texto:
        return [], ""
    
    motivos = []
    detalle = ""
    
    # Si contiene [Motivos ...]: o [Detalles ...]:
    if "[Motivos" in texto or "[Detalles" in texto:
        m_motivos = re.search(r"\[Motivos[^\]]*\]:\s*(.*?)(?=\n\s*\[Detalles|\Z)", texto, re.DOTALL | re.IGNORECASE)
        if m_motivos:
            bloque = m_motivos.group(1).strip()
            for linea in bloque.splitlines():
                l = re.sub(r'^[•\-\*\s]+', '', linea).strip()
                if l:
                    motivos.append(l)
        
        m_detalles = re.search(r"\[Detalles[^\]]*\]:\s*(.*)", texto, re.DOTALL | re.IGNORECASE)
        if m_detalles:
            detalle = m_detalles.group(1).strip()
    else:
        detalle = texto.strip()
        
    return motivos, detalle

def parsear_traslado_info(motivo_cambio: str, observaciones: str):
    curso_origen = None
    folio_origen = None
    
    if motivo_cambio:
        m1 = re.search(r"(?:desde|De)\s*['\"]([^'\"]+)['\"]", motivo_cambio, re.IGNORECASE)
        if m1:
            curso_origen = m1.group(1).strip()
        m2 = re.search(r"Folio(?:\s+anterior)?:\s*#?(\d+)", motivo_cambio, re.IGNORECASE)
        if m2:
            try:
                folio_origen = int(m2.group(1))
            except Exception:
                pass
            
    if not curso_origen and observaciones:
        m3 = re.search(r"(?:desde|De)\s*['\"]([^'\"]+)['\"]", observaciones, re.IGNORECASE)
        if m3:
            curso_origen = m3.group(1).strip()
    if not folio_origen and observaciones:
        m4 = re.search(r"De\s*['\"][^'\"]+['\"]\s*\(Folio\s*#?(\d+)\)", observaciones, re.IGNORECASE)
        if m4:
            try:
                folio_origen = int(m4.group(1))
            except Exception:
                pass
        else:
            m5 = re.search(r"Folio(?:\s+anterior)?:\s*#?(\d+)", observaciones, re.IGNORECASE)
            if m5:
                try:
                    folio_origen = int(m5.group(1))
                except Exception:
                    pass
            
    return curso_origen, folio_origen

def obtener_detalle_motivo_matricula_db(id_matricula: int, usuario_actual: dict = None):
    """
    Obtiene los motivos detallados de retiro (incluyendo respuestas confidenciales de la encuesta)
    o de cambio de curso (traslado de sala con justificación), garantizando control de acceso por colegio.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT m.id_matricula, m.numero_correlativo, m.anio_escolar, m.nivel_ensenanza, m.curso,
                   m.fecha_matricula, m.estado, m.fecha_retiro, m.motivo_retiro, m.motivo_cambio_curso,
                   m.observaciones, m.id_establecimiento,
                   e.id_estudiante, e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno,
                   est.nombre, est.rbd,
                   a.rut_pasaporte, a.nombres, a.apellido_paterno, a.apellido_materno,
                   a.correo_electronico, a.telefono
            FROM matricula m
            INNER JOIN estudiante e ON m.id_estudiante = e.id_estudiante
            INNER JOIN establecimiento est ON m.id_establecimiento = est.id_establecimiento
            LEFT JOIN apoderado a ON e.id_apoderado_principal = a.id_apoderado
            WHERE m.id_matricula = %s
        """, (id_matricula,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")

        id_establecimiento = row[11]
        if _es_usuario_acotado(usuario_actual):
            id_est_user = usuario_actual.get("id_establecimiento")
            if not id_est_user or id_establecimiento != id_est_user:
                raise HTTPException(status_code=403, detail="No tiene permisos para ver detalles de matrículas de otro establecimiento.")
            exigir_curso_en_alcance(usuario_actual, row[2], row[4])

        # Consultar encuesta de retiro si existe
        encuesta_row = None
        try:
            cur.execute("""
                SELECT fecha_respuesta, respuestas_confidenciales
                FROM encuesta_retiro
                WHERE id_matricula = %s
                ORDER BY id_encuesta DESC
                LIMIT 1
            """, (id_matricula,))
            encuesta_row = cur.fetchone()
        except Exception:
            # En caso de que la tabla aún no exista en algún ambiente aislado
            conn.rollback()

        estado = row[6] or ""
        fecha_retiro = row[7]
        motivo_retiro = row[8]
        motivo_cambio = row[9]
        observaciones = row[10] or ""

        # Retiro
        aplica_retiro = (
            estado.lower() in ["retirado", "retirada", "inactiva", "inactivo", "pendiente retiro"] 
            or fecha_retiro is not None 
            or bool(motivo_retiro)
            or bool(encuesta_row)
        )
        
        tiene_encuesta = False
        fecha_encuesta = None
        motivos_retiro = []
        detalle_retiro = ""

        if encuesta_row:
            tiene_encuesta = True
            fecha_encuesta = str(encuesta_row[0]) if encuesta_row[0] else None
            motivos_retiro, detalle_retiro = parsear_texto_motivo(encuesta_row[1])
        elif motivo_retiro:
            motivos_retiro, detalle_retiro = parsear_texto_motivo(motivo_retiro)
            if not detalle_retiro and motivo_retiro:
                detalle_retiro = motivo_retiro

        # Cambio de curso
        curso_origen, folio_origen = parsear_traslado_info(motivo_cambio, observaciones)
        aplica_cambio = (
            (bool(motivo_cambio) and not motivo_cambio.startswith("PENDIENTE_TRASLADO"))
            or bool(curso_origen)
            or "traslado formalizado" in observaciones.lower()
        )

        motivos_cambio = []
        detalle_cambio = ""
        if motivo_cambio and not motivo_cambio.startswith("PENDIENTE_TRASLADO"):
            motivos_cambio, detalle_cambio = parsear_texto_motivo(motivo_cambio)
            if not detalle_cambio and not motivos_cambio:
                detalle_cambio = motivo_cambio

        nombre_est = f"{row[14] or ''} {row[15] or ''} {row[16] or ''}".strip()
        nombre_apod = f"{row[20] or ''} {row[21] or ''} {row[22] or ''}".strip() or "Sin registro"

        return {
            "id_matricula": row[0],
            "numero_correlativo": row[1],
            "anio_escolar": row[2],
            "nivel_ensenanza": row[3],
            "curso": row[4],
            "fecha_matricula": str(row[5]) if row[5] else None,
            "estado": estado,
            "estudiante": {
                "id_estudiante": row[12],
                "rut": row[13],
                "nombre_completo": nombre_est,
                "curso": row[4],
                "nivel_ensenanza": row[3],
                "establecimiento": row[17],
                "rbd": row[18],
                "id_establecimiento": id_establecimiento
            },
            "apoderado": {
                "rut": row[19] or "Sin registro",
                "nombre_completo": nombre_apod,
                "correo": row[23] or "Sin registro",
                "telefono": row[24] or "Sin registro"
            },
            "retiro": {
                "aplica": aplica_retiro,
                "fecha_retiro": str(fecha_retiro) if fecha_retiro else None,
                "motivo_oficial": motivo_retiro or ("Respuesta Apoderado (Confidencial)" if tiene_encuesta else "Sin motivo registrado"),
                "tiene_encuesta": tiene_encuesta,
                "fecha_encuesta": fecha_encuesta,
                "motivos_seleccionados": motivos_retiro,
                "detalle_adicional": detalle_retiro,
                "observaciones": observaciones
            },
            "cambio_curso": {
                "aplica": aplica_cambio,
                "curso_actual": row[4],
                "curso_anterior": curso_origen,
                "folio_actual": row[1],
                "folio_anterior": folio_origen,
                "motivo_crudo": motivo_cambio,
                "motivos_seleccionados": motivos_cambio,
                "detalle_adicional": detalle_cambio,
                "observaciones": observaciones
            }
        }
    finally:
        cur.close()
        conn.close()


# --- «Marcar repitente» sobre una matricula ya renovada (Pendiente firma / Firmada) ---
ESTADOS_REPITENTE = ("Activa", "Pendiente Firma")
RENOV_NO_REPITENTE = ("no renueva", "egresado")


def _origen_repitente_matricula(cur, id_est: int, id_alumno: int, anio: int):
    """Matricula del anio anterior en el mismo colegio (no anulada): (tipo, grado, letra, curso, nivel)."""
    cur.execute("SELECT cod_tipo_ensenanza, cod_grado, UPPER(COALESCE(letra_curso, '')), curso, nivel_ensenanza FROM matricula "
                "WHERE id_estudiante = %s AND id_establecimiento = %s AND anio_escolar = %s AND estado <> 'Anulada' "
                "ORDER BY id_matricula DESC LIMIT 1", (id_alumno, id_est, anio - 1))
    return cur.fetchone()


def opciones_repitente_matricula(cur, id_matricula: int) -> dict:
    """Cursos del mismo grado que el alumno curso el anio anterior, para «Marcar repitente» en la grilla."""
    cur.execute("SELECT id_establecimiento, id_estudiante, anio_escolar, estado, estado_renovacion, cod_grado, curso, nivel_ensenanza "
                "FROM matricula WHERE id_matricula = %s", (id_matricula,))
    f = cur.fetchone()
    if not f:
        raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
    id_est, id_alumno, anio, estado, renov, grado, curso, nivel = f
    if estado not in ESTADOS_REPITENTE or (renov or "").strip().lower() in RENOV_NO_REPITENTE:
        return {"disponible": False, "cursos": [], "mensaje": "Solo se puede marcar repitente una matrícula vigente (Activa o Pendiente de firma)."}
    o = _origen_repitente_matricula(cur, id_est, id_alumno, anio)
    if not o:
        return {"disponible": False, "cursos": [], "mensaje": f"El estudiante no tiene matrícula {anio - 1} en este establecimiento."}
    tipo_o, grado_o, letra_o, curso_o, nivel_o = o
    if obtener_rango_curso(curso, nivel, grado) <= obtener_rango_curso(curso_o, nivel_o, grado_o):
        return {"disponible": False, "cursos": [], "origen": curso_o,
                "mensaje": f"La matrícula ya está en el mismo grado que cursó en {anio - 1} ({curso_o})."}
    from services import proceso_anual_service  # import diferido (evita ciclo)
    cursos = proceso_anual_service.cursos_mismo_grado(cur, id_est, anio, tipo_o, grado_o)
    if not cursos:
        return {"disponible": False, "cursos": [], "origen": curso_o,
                "mensaje": f"No hay cursos de {curso_o} para {anio}. El Director/a debe agregarlo en Proceso de matrícula > Cursos y cupos."}
    return {"disponible": True, "mensaje": None, "origen": curso_o, "letra_origen": letra_o, "curso_actual": curso,
            "cursos": [{"letra": c["letra"], "curso_etiqueta": c["curso_etiqueta"], "cod_tipo_ensenanza": c.get("cod_tipo_ensenanza")}
                       for c in cursos]}


def opciones_repitente_matricula_db(id_matricula: int, usuario_actual: dict) -> dict:
    verificar_acceso_matricula_db(id_matricula, usuario_actual)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return opciones_repitente_matricula(cur, id_matricula)
    finally:
        cur.close()
        conn.close()


def marcar_repitente_matricula_db(id_matricula: int, usuario_actual: dict, letra: Optional[str] = None) -> dict:
    """Deja como repitente una matricula vigente del anio (ya renovada o firmada): pasa al MISMO tipo y grado que el alumno
    curso el anio anterior en este colegio, con la letra elegida (por defecto la de origen). Conserva estado y firma (lo que el
    apoderado firmo no depende del curso). Respeta alcance por curso y vacantes (Matriculador y Docente_Jefe no pasan a un
    curso lleno). Queda nota en observaciones y en la auditoria de la tabla."""
    verificar_acceso_matricula_db(id_matricula, usuario_actual)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_establecimiento, id_estudiante, anio_escolar, estado, estado_renovacion, cod_tipo_ensenanza, cod_grado, "
                    "curso, nivel_ensenanza, numero_correlativo FROM matricula WHERE id_matricula = %s FOR UPDATE", (id_matricula,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        id_est, id_alumno, anio, estado, renov, tipo, grado, curso, nivel, correl = f
        ops = opciones_repitente_matricula(cur, id_matricula)
        if not ops["disponible"]:
            raise HTTPException(status_code=409, detail=ops["mensaje"])
        tipo_o, grado_o, letra_o, curso_o, nivel_o = _origen_repitente_matricula(cur, id_est, id_alumno, anio)
        letra_d = (letra or letra_o or "").strip().upper()
        destino = next((c for c in ops["cursos"] if (c["letra"] or "").strip().upper() == letra_d), None)
        if not destino:
            letras = ", ".join(c["letra"] for c in ops["cursos"])
            raise HTTPException(status_code=422, detail=f"El curso elegido no existe para {anio}. Letras disponibles: {letras}.")
        curso_d = normalizar_texto_curso(destino["curso_etiqueta"])
        if _es_usuario_acotado(usuario_actual):
            exigir_curso_en_alcance(usuario_actual, anio, curso_d)
        from services import oferta_service  # import diferido (evita ciclo)
        tipo_d = int(destino.get("cod_tipo_ensenanza") or tipo_o)
        oferta_service.exigir_vacante_curso(cur, usuario_actual or {}, id_est, anio, curso_d, ya_cuenta=False,
                                            codigo=(tipo_d, grado_o, letra_d))
        nuevo_correl = correl
        if correl is not None and usa_correlativo_ede(anio):
            nuevo_correl = correlativo_tras_cambio_curso(cur, id_est, anio, tipo, tipo_d, correl)
        nota = (f"[Repitente] Repite {destino['curso_etiqueta']} (estaba en {curso}); marcado por "
                f"{(usuario_actual or {}).get('sub') or (usuario_actual or {}).get('id_usuario')}")
        cur.execute("UPDATE matricula SET cod_tipo_ensenanza = %s, cod_grado = %s, letra_curso = %s, curso = %s, nivel_ensenanza = %s, "
                    "numero_correlativo = %s, observaciones = CONCAT(COALESCE(observaciones, ''), "
                    "CASE WHEN COALESCE(observaciones, '') = '' THEN '' ELSE ' | ' END, %s) WHERE id_matricula = %s",
                    (tipo_d, grado_o, letra_d, curso_d, nivel_o or nivel, nuevo_correl, nota, id_matricula))
        conn.commit()
        return {"ok": True, "curso": destino["curso_etiqueta"],
                "mensaje": f"Quedó como repitente en {destino['curso_etiqueta']}. La firma se mantiene."}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def exigir_matricula_emitible_db(id_matricula: int) -> None:
    """Certificado de matricula: 409 si la fila es una pre-matricula que no se concreto ('No renueva') o la fila de egreso."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT estado_renovacion FROM matricula WHERE id_matricula = %s", (id_matricula,))
        f = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    renov = ((f or [None])[0] or "").strip().lower()
    if renov in ("no renueva", "egresado"):
        raise HTTPException(status_code=409, detail="Esta matrícula no está vigente (No renueva o egreso): no se puede emitir certificado de matrícula.")


def formalizar_retiro_sin_encuesta_db(id_matricula: int, usuario_actual: dict, motivo: str) -> dict:
    """Formaliza un retiro 'Pendiente Retiro' cuando el apoderado no responde la encuesta confidencial (decision del dueño):
    solo Director/a (su colegio), TI y Admision SLEP; motivo obligatorio (10 a 500 caracteres) que queda en motivo_retiro y en las
    observaciones con el usuario y la fecha. Pasa a 'Retirado' (libera cupo y habilita el certificado de retiro). No crea encuesta."""
    import roles
    if not roles.puede_anular_matricula((usuario_actual or {}).get("rol")):
        raise HTTPException(status_code=403, detail="Solo el/la Director/a puede formalizar un retiro sin la encuesta del apoderado.")
    motivo = re.sub(r"\s+", " ", str(motivo or "")).strip()
    if not (10 <= len(motivo) <= 500):
        raise HTTPException(status_code=422, detail="Indique el motivo (de 10 a 500 caracteres).")
    verificar_acceso_matricula_db(id_matricula, usuario_actual)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT estado, fecha_retiro, observaciones FROM matricula WHERE id_matricula = %s FOR UPDATE", (id_matricula,))
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="Matrícula no encontrada.")
        if f[0] != "Pendiente Retiro":
            raise HTTPException(status_code=409, detail="Solo se puede formalizar un retiro que esté en «Pendiente de retiro».")
        quien = (usuario_actual or {}).get("sub") or (usuario_actual or {}).get("id_usuario")
        nota = f"[Retiro formalizado sin encuesta del apoderado] {motivo} (por {quien}, {datetime.now().strftime('%Y-%m-%d')})"
        cur.execute("UPDATE matricula SET estado = 'Retirado', fecha_retiro = COALESCE(fecha_retiro, CURRENT_DATE), motivo_retiro = %s, "
                    "observaciones = CONCAT(COALESCE(observaciones, ''), CASE WHEN COALESCE(observaciones, '') = '' THEN '' ELSE ' | ' END, %s), "
                    "id_usuario_ejecutor = COALESCE(%s, id_usuario_ejecutor) WHERE id_matricula = %s",
                    (motivo, nota, (usuario_actual or {}).get("id_usuario"), id_matricula))
        conn.commit()
        return {"ok": True, "mensaje": "Retiro formalizado. La matrícula quedó «Retirado»."}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
