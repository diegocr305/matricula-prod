"""Ficha imprimible del estudiante (PDF) y ficha en blanco del colegio (steering 29b).
Sin datos de salud, sin restricciones de personas y sin respuestas de encuestas de retiro: esas tablas no se consultan.
Cada impresion queda en auditoria_exportacion (quien, cuando, alumno e id de matricula) sin guardar el contenido."""
from datetime import datetime
from typing import Optional

from fastapi import HTTPException

import roles
from alcance_cursos import estudiante_en_alcance
from database import get_db_connection
from security import validar_acceso_colegio
from services import ficha_ede_service
from services.auditoria_exportacion_service import registrar_exportacion
from services.estudiante_service import _tiene_columnas_correo, verificar_acceso_estudiante_db
from services.pdf_ficha_estudiante import generar_ficha_en_blanco_pdf, generar_ficha_estudiante_pdf

NO_ENCONTRADO = "Estudiante no encontrado."
TIPO_FICHA = "ficha_estudiante"
TIPO_FICHA_BLANCO = "ficha_en_blanco"


def _ahora() -> datetime:
    return datetime.now()


def _exigir_permiso(usuario: dict) -> None:
    if not roles.puede_imprimir_ficha((usuario or {}).get("rol")):
        raise HTTPException(status_code=403, detail="Su perfil no puede imprimir fichas de estudiantes.")


def _limpio(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _si_no(v):
    if isinstance(v, bool):
        return v
    t = str(v or "").strip().lower()
    if t in ("si", "sí", "true", "1", "t"):
        return True
    if t in ("no", "false", "0", "f"):
        return False
    return None


def _nombre(nombres, ap_p, ap_m) -> str:
    return " ".join(p for p in (_limpio(nombres), _limpio(ap_p), _limpio(ap_m)) if p)


def _fecha(v) -> str:
    if not v:
        return ""
    return v.strftime("%d-%m-%Y") if hasattr(v, "strftime") else str(v)


def _persona_apoderado(cur, id_apoderado) -> Optional[dict]:
    if not id_apoderado:
        return None
    cur.execute("SELECT rut_pasaporte, nombres, apellido_paterno, apellido_materno, telefono, correo_electronico, domicilio, "
                "relacion_estudiante FROM apoderado WHERE id_apoderado = %s", (id_apoderado,))
    f = cur.fetchone()
    if not f:
        return None
    return {"nombre": _nombre(f[1], f[2], f[3]), "rut": _limpio(f[0]), "parentesco": _limpio(f[7]),
            "telefono": _limpio(f[4]), "correo": _limpio(f[5]), "domicilio": _limpio(f[6])}


def _persona_ede(p) -> Optional[dict]:
    if not p or not (p.get("nombres") or p.get("rut")):
        return None
    return {"nombre": _nombre(p.get("nombres"), p.get("apellido_paterno"), p.get("apellido_materno")),
            "rut": _limpio(p.get("rut")), "telefono": _limpio(p.get("telefono")), "correo": _limpio(p.get("correo")),
            "domicilio": _limpio(p.get("domicilio"))}


def _padre_madre(ede: dict, titular, suplente) -> dict:
    """Padre y madre para imprimir. Dato legado: si ambos apuntan a la misma persona no se duplica la seccion:
    se omite la que contradice su parentesco registrado (por defecto, el padre)."""
    padre, madre = _persona_ede(ede.get("padre")), _persona_ede(ede.get("madre"))
    if ede.get("padre_igual_madre"):
        rut = (padre or madre or {}).get("rut")
        parentesco = next((str(a.get("parentesco") or "").strip().lower() for a in (titular, suplente)
                           if a and rut and a.get("rut") == rut), "")
        if parentesco == "padre":
            madre = None
        else:
            padre = None
    return {"padre": padre, "madre": madre}


def _autorizar(usuario: dict, matriculas: list) -> None:
    """404 uniforme si el alumno no tiene matricula (no anulada) en el colegio del usuario o esta fuera de su alcance por curso.
    TI y Admision SLEP imprimen cualquier ficha."""
    if roles.opera_en_cualquier_colegio(usuario.get("rol")):
        return
    id_est = usuario.get("id_establecimiento")
    if not id_est:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    propias = [(m[0], m[1], m[2]) for m in matriculas if int(m[0]) == int(id_est) and m[3] != "Anulada"]
    if not propias or not estudiante_en_alcance(propias, usuario.get("alcance_cursos"), id_est):
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)


def _cargar(cur, rut: str, anio: int, usuario: dict) -> dict:
    clave = "".join(ch for ch in str(rut or "").upper() if ch.isalnum())
    if not clave:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    cols_correo = "e.correo_personal, e.correo_institucional" if _tiene_columnas_correo(cur) else "NULL, NULL"
    cur.execute(
        f"SELECT e.id_estudiante, e.run_ipe, e.nombres, e.apellido_paterno, e.apellido_materno, e.fecha_nacimiento, e.sexo, "
        f"e.domicilio, e.calle, e.numero, e.sector, e.comuna, e.pais_origen, e.id_apoderado_principal, e.id_apoderado_suplente, "
        f"{cols_correo} FROM estudiante e WHERE REPLACE(REPLACE(REPLACE(UPPER(e.run_ipe), '.', ''), '-', ''), ' ', '') = %s "
        f"ORDER BY e.id_estudiante LIMIT 1", (clave,))
    e = cur.fetchone()
    if not e:
        raise HTTPException(status_code=404, detail=NO_ENCONTRADO)
    cur.execute("SELECT id_establecimiento, anio_escolar, curso, estado FROM matricula WHERE id_estudiante = %s", (e[0],))
    _autorizar(usuario, cur.fetchall())
    verificar_acceso_estudiante_db(rut, usuario, cur)
    cond, params = "", [e[0], anio]
    if not roles.opera_en_cualquier_colegio(usuario.get("rol")):
        cond, params = " AND m.id_establecimiento = %s", [e[0], anio, usuario.get("id_establecimiento")]
    cur.execute(
        "SELECT m.id_matricula, m.curso, m.estado, m.fecha_matricula, m.numero_correlativo, m.estado_firma, m.metodo_firma, "
        "m.opcion_religion, m.acepta_compromiso, m.autoriza_entrevista, m.autoriza_imagen, est.nombre, est.rbd, "
        "m.id_establecimiento FROM matricula m JOIN establecimiento est ON est.id_establecimiento = m.id_establecimiento "
        f"WHERE m.id_estudiante = %s AND m.anio_escolar = %s AND m.estado <> 'Anulada'{cond} "
        "ORDER BY m.fecha_matricula DESC NULLS LAST, m.id_matricula DESC LIMIT 1", params)
    m = cur.fetchone()
    if m is None and usuario.get("id_establecimiento") and not roles.opera_en_cualquier_colegio(usuario.get("rol")):
        cur.execute("SELECT nombre, rbd FROM establecimiento WHERE id_establecimiento = %s", (usuario["id_establecimiento"],))
        c = cur.fetchone() or ("", "")
        colegio, rbd, id_colegio = c[0], c[1], usuario["id_establecimiento"]
    else:
        colegio, rbd, id_colegio = (m[11], m[12], m[13]) if m else ("", "", None)
    try:
        cur.execute("SAVEPOINT ficha_ede")
        ede = ficha_ede_service.leer(cur, e[0]) or {}
        cur.execute("RELEASE SAVEPOINT ficha_ede")
    except Exception:
        cur.execute("ROLLBACK TO SAVEPOINT ficha_ede")
        ede = {}
    titular, suplente = _persona_apoderado(cur, e[13]), _persona_apoderado(cur, e[14])
    nacionalidad = _limpio(ede.get("nacionalidad")) or _limpio(e[12])
    return {
        "anio": anio, "colegio": _limpio(colegio), "rbd": _limpio(rbd), "id_establecimiento": id_colegio,
        "id_estudiante": e[0], "id_matricula": m[0] if m else None,
        "estudiante": {
            "run": _limpio(e[1]), "nombres": _limpio(e[2]), "apellidos": " ".join(p for p in (_limpio(e[3]), _limpio(e[4])) if p),
            "fecha_nacimiento": _fecha(e[5]), "sexo": _limpio(e[6]), "nacionalidad": nacionalidad,
            "calle": _limpio(e[8]), "numero": _limpio(e[9]), "sector": _limpio(e[10]), "comuna": _limpio(e[11]),
            "domicilio": _limpio(e[7]), "correo_personal": _limpio(e[15]), "correo_institucional": _limpio(e[16]),
        },
        "titular": titular, "suplente": suplente,
        **_padre_madre(ede, titular, suplente),
        "matricula": ({
            "curso": _limpio(m[1]), "estado": _limpio(m[2]), "fecha_matricula": _fecha(m[3]),
            "correlativo": "" if m[4] is None else str(m[4]), "estado_firma": _limpio(m[5]), "metodo_firma": _limpio(m[6]),
        } if m else None),
        "autorizaciones": ({
            "religion": _limpio(m[7]).lower(), "acepta_compromiso": _si_no(m[8]),
            "autoriza_entrevista": _si_no(m[9]), "autoriza_imagen": _si_no(m[10]),
        } if m else None),
    }


def _pie(usuario: dict) -> dict:
    return {"emitido": _ahora().strftime("%d/%m/%Y %H:%M"),
            "usuario": usuario.get("nombre") or usuario.get("sub") or ""}


def generar_ficha_estudiante(rut: str, anio: Optional[int], usuario: dict):
    """(buffer PDF, datos). 403 sin permiso; 404 uniforme si el alumno no es del colegio o esta fuera del alcance por curso."""
    _exigir_permiso(usuario)
    anio = int(anio or _ahora().year)
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        datos = _cargar(cur, rut, anio, usuario)
    finally:
        cur.close()
        conn.close()
    datos.update(_pie(usuario))
    buffer = generar_ficha_estudiante_pdf(datos)
    registrar_exportacion(usuario, TIPO_FICHA, "pdf", datos.get("id_establecimiento"),
                          {"id_estudiante": datos["id_estudiante"], "id_matricula": datos["id_matricula"], "anio": anio}, 1)
    return buffer, datos


def generar_ficha_en_blanco(anio: Optional[int], establecimiento_id: Optional[int], usuario: dict):
    """PDF con el mismo formulario vacio del colegio del usuario (TI y Admision SLEP indican el colegio)."""
    _exigir_permiso(usuario)
    anio = int(anio or _ahora().year)
    id_est = validar_acceso_colegio(establecimiento_id, usuario)
    colegio, rbd = "", ""
    if id_est:
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT nombre, rbd FROM establecimiento WHERE id_establecimiento = %s", (id_est,))
            f = cur.fetchone()
            if not f:
                raise HTTPException(status_code=404, detail="Establecimiento no encontrado.")
            colegio, rbd = _limpio(f[0]), _limpio(f[1])
        finally:
            cur.close()
            conn.close()
    datos = {"anio": anio, "colegio": colegio, "rbd": rbd, "id_establecimiento": id_est}
    datos.update(_pie(usuario))
    buffer = generar_ficha_en_blanco_pdf(datos)
    registrar_exportacion(usuario, TIPO_FICHA_BLANCO, "pdf", id_est, {"anio": anio}, 1)
    return buffer, datos
