# services/sige_ws/servicio.py
"""Casos de uso de la integración SIGE (solo TI). El cliente SOAP vive en cliente.py; aquí se arma el envío,
se llama y se deja la bitácora `sige_envio`. Sin credenciales ni semillas en BD, logs ni respuestas."""
import logging
from datetime import date
from typing import Optional

from fastapi import HTTPException

from database import get_db_connection
from services import asistencia_diaria_service as ads
from services import estructura_service
from services.modulo_academico import exigir_tablas
from services.sige_ws import asistencia_envio, cliente as cliente_mod, codigos
from services.sige_ws.errores import SigeError
from services.sige_ws.xml_builders import partir_run

logger = logging.getLogger(__name__)

TABLA_BITACORA = "sige_envio"
_COLUMNAS_BITACORA = (
    "s.id, s.operacion, s.rbd, s.id_establecimiento, e.nombre, s.id_curso, s.cod_tipo_ensenanza, s.cod_grado, s.fecha, "
    "s.codigo_respuesta, s.glosa_respuesta, s.codigo_envio, s.estado_reporte, s.glosa_reporte, s.mensaje, "
    "s.id_usuario, s.creado_en, s.actualizado_en"
)


def _fila_bitacora(f) -> dict:
    return {
        "id": f[0], "operacion": f[1], "rbd": f[2], "id_establecimiento": f[3], "establecimiento": f[4],
        "id_curso": f[5], "cod_tipo_ensenanza": f[6], "cod_grado": f[7], "fecha": f[8].isoformat() if f[8] else None,
        "codigo_respuesta": f[9], "glosa_respuesta": f[10], "codigo_envio": f[11], "estado_reporte": f[12],
        "glosa_reporte": f[13], "mensaje": f[14], "id_usuario": f[15],
        "creado_en": f[16].isoformat() if f[16] else None, "actualizado_en": f[17].isoformat() if f[17] else None,
    }


def _registrar(cur, **c) -> int:
    cur.execute(
        "INSERT INTO matriculas.sige_envio (operacion, rbd, id_establecimiento, id_curso, cod_tipo_ensenanza, cod_grado, "
        "fecha, codigo_respuesta, glosa_respuesta, codigo_envio, mensaje, id_usuario) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (c["operacion"], c["rbd"], c["id_establecimiento"], c.get("id_curso"), c.get("cod_tipo_ensenanza"),
         c.get("cod_grado"), c.get("fecha"), c.get("codigo_respuesta"), c.get("glosa_respuesta"),
         c.get("codigo_envio"), (c.get("mensaje") or "")[:4000] or None, c.get("id_usuario")),
    )
    return cur.fetchone()[0]


# ---------------------------------------------------------------- estado y pruebas
def estado() -> dict:
    """Estado de la configuración SIN secretos: solo si cada variable está definida y las URLs activas."""
    cfg = cliente_mod.cargar_config()
    faltan = cfg.faltantes()
    tabla = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT to_regclass(%s) IS NOT NULL", (f"matriculas.{TABLA_BITACORA}",))
            tabla = bool(cur.fetchone()[0])
        finally:
            cur.close()
            conn.close()
    except Exception:
        logger.warning("SIGE estado: no se pudo consultar la tabla de bitácora")
    return {
        "configurado": not faltan,
        "ambiente": cfg.ambiente,
        "variables": {
            "SIGE_WS_CLIENTE_ID": bool(cfg.cliente_id), "SIGE_WS_CONVENIO_ID": bool(cfg.convenio_id),
            "SIGE_WS_CONVENIO_TOKEN": bool(cfg.convenio_token.strip()),
        },
        "faltantes": faltan,
        "urls": {s: cfg.url(s) for s in cliente_mod.SERVICIOS},
        "namespaces": {"fs": cfg.ns_fs, "dido": cfg.ns_dido},
        "bitacora_disponible": tabla,
        "migracion_pendiente": None if tabla else "apply_sige_envio_migration.py",
    }


def probar_semilla(cliente=None) -> dict:
    cliente = cliente or cliente_mod.obtener_cliente()
    cliente.probar_semilla()
    return {"ok": True, "ambiente": cliente.config.ambiente}


def _buscar_estudiante(run_norm: str) -> Optional[tuple]:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT nombres, apellido_paterno, apellido_materno FROM matriculas.estudiante "
            "WHERE run_ipe IN (%s, %s) LIMIT 1", (run_norm, run_norm.replace("-", "")),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def validar_alumno(run: str, nombres: Optional[str], apellido_paterno: Optional[str], apellido_materno: Optional[str],
                   cliente=None) -> dict:
    partes = partir_run(run)
    if partes is None:
        raise HTTPException(status_code=422, detail="El RUN no es válido o es un IPE (SIGE valida solo RUN con dígito verificador).")
    if not (nombres and apellido_paterno and apellido_materno):
        from services.utils import normalizar_rut
        f = _buscar_estudiante(normalizar_rut(run))
        if not f:
            raise HTTPException(status_code=404, detail="Indique nombres y apellidos: el RUN no está en el sistema.")
        nombres, apellido_paterno, apellido_materno = nombres or f[0], apellido_paterno or f[1], apellido_materno or f[2]
    cliente = cliente or cliente_mod.obtener_cliente()
    r = cliente.valida_alumno(partes, nombres, apellido_paterno, apellido_materno)
    return {"codigo": r.codigo, "glosa": r.glosa, "valido": r.codigo == codigos.ExisteFichaAlumno.OK}


# ---------------------------------------------------------------- asistencia
def _cursos_del_colegio(cur, id_establecimiento: int, anio: int) -> list:
    cur.execute(
        f"SELECT {estructura_service._COLUMNAS_CURSO} FROM matriculas.curso "
        "WHERE id_establecimiento = %s AND anio = %s ORDER BY cod_tipo_ensenanza, cod_grado, letra",
        (id_establecimiento, anio),
    )
    return [estructura_service._curso_a_dict(f) for f in cur.fetchall()]


def _texto_log(resumen: dict, mensajes: list) -> str:
    base = (f"cursos {','.join(resumen['letras'])}; presentes {resumen['presentes']}; ausentes {resumen['ausentes']}; "
            f"omitidos sin RUN {resumen['omitidos_sin_run']}; sin registro {resumen['sin_registro']}")
    return base + ("; mensajes SIGE: " + " | ".join(mensajes) if mensajes else "")


def enviar_asistencia(usuario: dict, fecha: date, id_curso: Optional[int] = None,
                      id_establecimiento: Optional[int] = None, hoy: Optional[date] = None, cliente=None) -> dict:
    """Envía la asistencia de un curso o de todos los cursos de un colegio para un día. El cliente se obtiene antes
    de tocar la BD: sin credenciales no se hace nada. Cada envío (grado) deja una fila en la bitácora."""
    if (id_curso is None) == (id_establecimiento is None):
        raise HTTPException(status_code=422, detail="Indique id_curso o establecimiento_id (uno de los dos).")
    cliente = cliente or cliente_mod.obtener_cliente()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, TABLA_BITACORA)
        if id_curso is not None:
            cur.execute(
                f"SELECT {estructura_service._COLUMNAS_CURSO} FROM matriculas.curso WHERE id_curso = %s", (id_curso,)
            )
            f = cur.fetchone()
            if not f:
                raise HTTPException(status_code=404, detail="El curso no existe.")
            cursos = [estructura_service._curso_a_dict(f)]
        else:
            cursos = _cursos_del_colegio(cur, id_establecimiento, fecha.year)
            if not cursos:
                raise HTTPException(status_code=404, detail=f"El establecimiento no tiene cursos en {fecha.year}.")
        items, rechazados = asistencia_envio.preparar_cursos(cur, cursos, fecha, hoy)
        if id_curso is not None and rechazados:
            raise asistencia_envio.EnvioNoPermitido(rechazados[0]["motivo"])
        grupos = asistencia_envio.agrupar_por_grado(items)
        envios = []
        for g in grupos:
            resumen = asistencia_envio.resumen_grupo(g)
            base = {
                "operacion": "asistencia", "rbd": g["rbd"], "id_establecimiento": g["id_establecimiento"],
                "id_curso": g["id_cursos"][0] if len(g["id_cursos"]) == 1 else None,
                "cod_tipo_ensenanza": g["cod_tipo_ensenanza"], "cod_grado": g["cod_grado"], "fecha": fecha,
                "id_usuario": usuario.get("id_usuario"),
            }
            try:
                r = cliente.add_asistencia(g["anio"], g["rbd"], g["cod_tipo_ensenanza"], g["cod_grado"], fecha, g["cursos"])
            except SigeError as e:
                _registrar(cur, **base, mensaje=f"Fallo de comunicación: {e}. " + _texto_log(resumen, []))
                conn.commit()
                raise
            id_envio = _registrar(
                cur, **base, codigo_respuesta=r.codigo, glosa_respuesta=r.glosa, codigo_envio=r.codigo_envio,
                mensaje=_texto_log(resumen, r.mensajes),
            )
            conn.commit()
            envios.append({
                "id_envio": id_envio, **resumen, "codigo_respuesta": r.codigo, "glosa": r.glosa,
                "codigo_envio": r.codigo_envio, "mensajes": r.mensajes, "exito": r.codigo == codigos.RespuestaOperacion.OK,
                "omitidos_detalle": g["omitidos_sin_run"],
            })
        return {"fecha": fecha.isoformat(), "envios": envios, "rechazados": rechazados}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def consultar_reporte(id_envio: int, cliente=None) -> dict:
    cliente = cliente or cliente_mod.obtener_cliente()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, TABLA_BITACORA)
        cur.execute(
            "SELECT operacion, rbd, codigo_envio FROM matriculas.sige_envio WHERE id = %s", (id_envio,)
        )
        f = cur.fetchone()
        if not f:
            raise HTTPException(status_code=404, detail="El envío no existe en la bitácora.")
        if f[0] != "asistencia" or not f[2]:
            raise HTTPException(status_code=422, detail="Este envío no tiene código de envío de asistencia para consultar.")
        r = cliente.reporte_asistencia(f[1], f[2])
        cur.execute(
            "UPDATE matriculas.sige_envio SET estado_reporte = %s, glosa_reporte = %s, actualizado_en = now() WHERE id = %s",
            (r.codigo, r.glosa, id_envio),
        )
        conn.commit()
        return {"id_envio": id_envio, "codigo_envio": f[2], "estado_reporte": r.codigo, "glosa": r.glosa, "mensajes": r.mensajes,
                "procesada": r.codigo in (1, 2, 3)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def listar_bitacora(id_establecimiento: Optional[int], desde: Optional[date], hasta: Optional[date], limit: int) -> list:
    limit = max(1, min(int(limit), 200))
    filtros, params = [], []
    if id_establecimiento is not None:
        filtros.append("s.id_establecimiento = %s")
        params.append(id_establecimiento)
    if desde:
        filtros.append("COALESCE(s.fecha, s.creado_en::date) >= %s")
        params.append(desde)
    if hasta:
        filtros.append("COALESCE(s.fecha, s.creado_en::date) <= %s")
        params.append(hasta)
    donde = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, TABLA_BITACORA)
        cur.execute(
            f"SELECT {_COLUMNAS_BITACORA} FROM matriculas.sige_envio s "
            f"JOIN matriculas.establecimiento e ON e.id_establecimiento = s.id_establecimiento {donde} "
            "ORDER BY s.id DESC LIMIT %s", (*params, limit),
        )
        return [_fila_bitacora(f) for f in cur.fetchall()]
    finally:
        cur.close()
        conn.close()


# ---------------------------------------------------------------- tipos de enseñanza y cursos (disponibles; dry_run por defecto)
def enviar_tipo_ensenanza(usuario: dict, datos: dict, dry_run: bool = True, cliente=None) -> dict:
    """datos: id_establecimiento, anio, cod_tipo_ensenanza, numero_autorizacion, fecha_autorizacion (date) y opcionales.
    El sistema no guarda la resolución de autorización: la indica TI en cada llamada."""
    resumen = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in datos.items()}
    if dry_run:
        return {"dry_run": True, "plan": resumen}
    cliente = cliente or cliente_mod.obtener_cliente()
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, TABLA_BITACORA)
        rbd = asistencia_envio._rbd(cur, datos["id_establecimiento"])
        r = cliente.add_tipo_ensenanza({**datos, "rbd": rbd})
        id_envio = _registrar(
            cur, operacion="tipo_ensenanza", rbd=rbd, id_establecimiento=datos["id_establecimiento"],
            cod_tipo_ensenanza=datos["cod_tipo_ensenanza"], codigo_respuesta=r.codigo, glosa_respuesta=r.glosa,
            mensaje=" | ".join(r.mensajes), id_usuario=usuario.get("id_usuario"),
        )
        conn.commit()
        return {"dry_run": False, "id_envio": id_envio, "codigo_respuesta": r.codigo, "glosa": r.glosa,
                "mensajes": r.mensajes, "exito": r.codigo == codigos.RespuestaOperacion.OK}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def preparar_datos_curso(curso: dict, rbd: str) -> tuple:
    """(datos para addCurso, motivo de omisión). Nunca inventa jornada ni profesor jefe (steering 21)."""
    etiqueta = curso.get("curso_etiqueta") or str(curso["id_curso"])
    if not curso.get("jornada"):
        return None, f"{etiqueta}: sin jornada registrada."
    run = partir_run(curso.get("run_profesor_jefe"))
    if run is None:
        return None, f"{etiqueta}: sin RUN válido del profesor jefe."
    if not (curso.get("letra") or "").strip():
        return None, f"{etiqueta}: sin letra."
    return {
        "anio": curso["anio"], "rbd": rbd, "cod_tipo_ensenanza": curso["cod_tipo_ensenanza"],
        "cod_grado": curso["cod_grado"], "letra": curso["letra"].strip().upper(), "run_profesor_jefe": run,
        "curso_combinado": False, "numero_curso_combinado": 0, "cod_tipo_jornada": curso["jornada"],
    }, None


def enviar_cursos(usuario: dict, id_establecimiento: int, anio: int, id_curso: Optional[int] = None,
                  dry_run: bool = True, cliente=None) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, "curso", TABLA_BITACORA)
        rbd = asistencia_envio._rbd(cur, id_establecimiento)
        cursos = _cursos_del_colegio(cur, id_establecimiento, anio)
        if id_curso is not None:
            cursos = [c for c in cursos if c["id_curso"] == id_curso]
        listos, omitidos = [], []
        for c in cursos:
            datos, motivo = preparar_datos_curso(c, rbd)
            (omitidos.append({"id_curso": c["id_curso"], "motivo": motivo}) if motivo else listos.append((c, datos)))
        plan = [{"id_curso": c["id_curso"], "curso": c["curso_etiqueta"]} for c, _ in listos]
        if dry_run:
            return {"dry_run": True, "rbd": rbd, "a_enviar": plan, "omitidos": omitidos}
        cliente = cliente or cliente_mod.obtener_cliente()
        resultados = []
        for c, datos in listos:
            r = cliente.add_curso(datos)
            id_envio = _registrar(
                cur, operacion="curso", rbd=rbd, id_establecimiento=id_establecimiento, id_curso=c["id_curso"],
                cod_tipo_ensenanza=c["cod_tipo_ensenanza"], cod_grado=c["cod_grado"], codigo_respuesta=r.codigo,
                glosa_respuesta=r.glosa, mensaje=" | ".join(r.mensajes), id_usuario=usuario.get("id_usuario"),
            )
            conn.commit()
            resultados.append({"id_envio": id_envio, "id_curso": c["id_curso"], "codigo_respuesta": r.codigo,
                               "glosa": r.glosa, "exito": r.codigo == codigos.RespuestaOperacion.OK})
        return {"dry_run": False, "rbd": rbd, "resultados": resultados, "omitidos": omitidos}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
