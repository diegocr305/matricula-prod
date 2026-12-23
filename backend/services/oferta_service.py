# services/oferta_service.py
"""Oferta educativa por curso y ano: reconocimiento oficial, capacidad autorizada y cupos ofrecidos (steering 23).
Los registra el Director/a (o TI). El sistema calcula matriculados, en proceso y vacantes (reglas_oferta).
Tablas: oferta_educativa (migracion apply_oferta_educativa_migration.py) y curso (estructura academica)."""
import io
from typing import Optional
from fastapi import HTTPException
import config
import reglas_oferta as reglas
import roles
from alcance_cursos import clave_curso, curso_en_alcance
from filtros_curso import sql_clave
from database import get_db_connection
from services.modulo_academico import exigir_tablas, existe_tabla

T_OFERTA = "oferta_educativa"
T_CURSO = "curso"

_CAMPOS_OFERTA = (
    "cod_tipo_ensenanza", "cod_grado", "letra", "curso_etiqueta", "reconocimiento_oficial",
    "rex_reconocimiento_numero", "rex_reconocimiento_fecha", "capacidad_autorizada", "cupos_ofrecidos", "observaciones",
)

# Cursos con matriculados y en proceso en UNA consulta agrupada (m.curso = ANY(c.curso_textos), steering 21).
_SQL_CURSOS = f"""
SELECT c.id_establecimiento, c.cod_tipo_ensenanza, c.cod_grado, c.letra, c.curso_etiqueta,
       COUNT(m.id_matricula) FILTER (WHERE {reglas.SQL_ES_MATRICULADO}) AS matriculados,
       COUNT(m.id_matricula) FILTER (WHERE {reglas.SQL_ES_EN_PROCESO}) AS en_proceso
FROM matriculas.curso c
LEFT JOIN matriculas.matricula m
       ON m.id_establecimiento = c.id_establecimiento AND m.anio_escolar = c.anio AND (m.curso = ANY(c.curso_textos) OR {sql_clave('m.curso')} = {sql_clave('c.curso_clave')})
WHERE c.anio = %s AND (%s::int IS NULL OR c.id_establecimiento = %s)
GROUP BY c.id_curso, c.id_establecimiento, c.cod_tipo_ensenanza, c.cod_grado, c.letra, c.curso_etiqueta"""

_SQL_OFERTAS = """
SELECT id_establecimiento, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta, reconocimiento_oficial,
       rex_reconocimiento_numero, rex_reconocimiento_fecha, capacidad_autorizada, cupos_ofrecidos, observaciones
FROM matriculas.oferta_educativa
WHERE anio = %s AND (%s::int IS NULL OR id_establecimiento = %s)"""


def _dict_curso(f) -> dict:
    return {"id_establecimiento": f[0], "cod_tipo_ensenanza": f[1], "cod_grado": f[2], "letra": f[3] or "",
            "curso_etiqueta": f[4], "matriculados": f[5], "en_proceso": f[6]}


def _dict_oferta(f) -> dict:
    return {"id_establecimiento": f[0], "cod_tipo_ensenanza": f[1], "cod_grado": f[2], "letra": f[3] or "",
            "curso_etiqueta": f[4], "reconocimiento_oficial": f[5], "rex_reconocimiento_numero": f[6],
            "rex_reconocimiento_fecha": str(f[7]) if f[7] else None, "capacidad_autorizada": f[8],
            "cupos_ofrecidos": f[9], "observaciones": f[10]}


def _leer(cur, anio: int, id_establecimiento: Optional[int]) -> tuple:
    cur.execute(_SQL_CURSOS, (anio, id_establecimiento, id_establecimiento))
    cursos = [_dict_curso(f) for f in cur.fetchall()]
    cur.execute(_SQL_OFERTAS, (anio, id_establecimiento, id_establecimiento))
    ofertas = [_dict_oferta(f) for f in cur.fetchall()]
    return cursos, ofertas


def _por_colegio(items: list) -> dict:
    grupos = {}
    for i in items:
        grupos.setdefault(i["id_establecimiento"], []).append(i)
    return grupos


# ------------------------------------------------------------------ colegio
def nuevos_sae_por_grado_seguro(cur, id_establecimiento: int, anio: int) -> dict:
    """{(tipo, grado): nuevos SAE sin matricula del anio}. Sin tabla SAE, sin lista o ante cualquier fallo: {} (no rompe la pantalla)."""
    try:
        if not existe_tabla(cur, "sae_resultado"):
            return {}
        from services import proyeccion_service
        cur.execute("SAVEPOINT nuevos_sae")
        try:
            return proyeccion_service._nuevos_sae_por_grado(cur, id_establecimiento, anio)
        except Exception:
            cur.execute("ROLLBACK TO SAVEPOINT nuevos_sae")
            return {}
    except Exception:
        return {}
def listar_oferta(id_establecimiento: int, anio: int) -> list:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_OFERTA, T_CURSO)
        cursos, ofertas = _leer(cur, anio, id_establecimiento)
        filas = reglas.combinar_cursos_y_oferta(cursos, ofertas)
        return reglas.anexar_vacantes(filas, nuevos_sae_por_grado_seguro(cur, id_establecimiento, anio))
    finally:
        cur.close()
        conn.close()


def ocupacion_cursos(id_establecimiento: int, anio: int, usuario: Optional[dict] = None) -> dict:
    """Tabla Â«Ocupacion por cursoÂ»: una fila por curso del colegio y ano con cupos, matriculados, por confirmar y
    vacantes (steering 23). Solo conteos, sin datos personales. Un perfil acotado por curso ve solo sus cursos.
    Sin migracion responde no_disponible (no 503: es una vista informativa)."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if not (existe_tabla(cur, T_OFERTA) and existe_tabla(cur, T_CURSO)):
            return {"anio": anio, "id_establecimiento": id_establecimiento, "no_disponible": True, "cursos": []}
        cursos, ofertas = _leer(cur, anio, id_establecimiento)
        filas = reglas.combinar_cursos_y_oferta(cursos, ofertas)
    finally:
        cur.close()
        conn.close()
    alcance = (usuario or {}).get("alcance_cursos")
    if alcance is not None:
        filas = [f for f in filas if curso_en_alcance(alcance, anio, f["curso_etiqueta"])]
    salida = [{k: f[k] for k in ("cod_tipo_ensenanza", "cod_grado", "letra", "curso_etiqueta", "cupos", "matriculados",
                                  "por_confirmar", "vacantes_hoy", "vacantes_si_confirman", "ocupacion")} for f in filas]
    return {"anio": anio, "id_establecimiento": id_establecimiento, "no_disponible": False, "cursos": salida}


def guardar_oferta(id_establecimiento: int, anio: int, filas: list, id_usuario) -> dict:
    """UPSERT por llave natural. Valida todas las filas antes de escribir ninguna."""
    try:
        validas = [reglas.validar_fila_oferta(f) for f in filas]
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    llaves = [reglas.llave_curso(v) for v in validas]
    if len(set(llaves)) != len(llaves):
        raise HTTPException(status_code=422, detail="Hay cursos repetidos en la solicitud.")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_OFERTA, T_CURSO)
        cur.execute("SELECT 1 FROM matriculas.establecimiento WHERE id_establecimiento = %s", (id_establecimiento,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="El establecimiento no existe.")
        for v in validas:
            cur.execute(
                """INSERT INTO matriculas.oferta_educativa
                       (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta,
                        reconocimiento_oficial, rex_reconocimiento_numero, rex_reconocimiento_fecha,
                        capacidad_autorizada, cupos_ofrecidos, observaciones, actualizado_por, actualizado_en)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                   ON CONFLICT (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra) DO UPDATE SET
                       curso_etiqueta = EXCLUDED.curso_etiqueta,
                       reconocimiento_oficial = EXCLUDED.reconocimiento_oficial,
                       rex_reconocimiento_numero = EXCLUDED.rex_reconocimiento_numero,
                       rex_reconocimiento_fecha = EXCLUDED.rex_reconocimiento_fecha,
                       capacidad_autorizada = EXCLUDED.capacidad_autorizada,
                       cupos_ofrecidos = EXCLUDED.cupos_ofrecidos,
                       observaciones = EXCLUDED.observaciones,
                       actualizado_por = EXCLUDED.actualizado_por, actualizado_en = now()""",
                (id_establecimiento, anio, v["cod_tipo_ensenanza"], v["cod_grado"], v["letra"], v["curso_etiqueta"],
                 v["reconocimiento_oficial"], v["rex_reconocimiento_numero"], v["rex_reconocimiento_fecha"],
                 v["capacidad_autorizada"], v["cupos_ofrecidos"], v["observaciones"], id_usuario),
            )
        conn.commit()
        return {"guardadas": len(validas)}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def copiar_anio_anterior(id_establecimiento: int, anio: int, id_usuario) -> dict:
    """Accion EXPLICITA del Director/a: inserta solo las filas que faltan en `anio` copiando reconocimiento,
    capacidad y cupos de `anio - 1`. No sobrescribe nada y no hay copia automatica."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_OFERTA, T_CURSO)
        cur.execute(
            """INSERT INTO matriculas.oferta_educativa
                   (id_establecimiento, anio, cod_tipo_ensenanza, cod_grado, letra, curso_etiqueta,
                    reconocimiento_oficial, rex_reconocimiento_numero, rex_reconocimiento_fecha,
                    capacidad_autorizada, cupos_ofrecidos, actualizado_por, actualizado_en)
               SELECT o.id_establecimiento, %s, o.cod_tipo_ensenanza, o.cod_grado, o.letra, o.curso_etiqueta,
                      o.reconocimiento_oficial, o.rex_reconocimiento_numero, o.rex_reconocimiento_fecha,
                      o.capacidad_autorizada, o.cupos_ofrecidos, %s, now()
               FROM matriculas.oferta_educativa o
               WHERE o.id_establecimiento = %s AND o.anio = %s
                 AND NOT EXISTS (
                     SELECT 1 FROM matriculas.oferta_educativa n
                     WHERE n.id_establecimiento = o.id_establecimiento AND n.anio = %s
                       AND n.cod_tipo_ensenanza = o.cod_tipo_ensenanza AND n.cod_grado = o.cod_grado
                       AND n.letra = o.letra)""",
            (anio, id_usuario, id_establecimiento, anio - 1, anio),
        )
        copiadas = cur.rowcount
        conn.commit()
        return {"copiadas": copiadas, "anio_origen": anio - 1}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


# ------------------------------------------------------------------ monitoreo SLEP
def monitoreo(anio: int, id_establecimiento: Optional[int] = None, semaforo: Optional[str] = None,
              cod_tipo_ensenanza: Optional[int] = None) -> dict:
    """Una fila por colegio y curso, resumen por colegio y conteos por semaforo. Sin datos personales."""
    if semaforo is not None and semaforo not in reglas.SEMAFOROS:
        raise HTTPException(status_code=422, detail="Semaforo invalido: " + ", ".join(reglas.SEMAFOROS) + ".")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        exigir_tablas(cur, T_OFERTA, T_CURSO)
        cursos, ofertas = _leer(cur, anio, id_establecimiento)
        cur.execute("SELECT id_establecimiento, rbd, nombre FROM matriculas.establecimiento")
        colegios = {r[0]: {"rbd": r[1], "nombre": r[2]} for r in cur.fetchall()}
    finally:
        cur.close()
        conn.close()
    cursos_por, ofertas_por = _por_colegio(cursos), _por_colegio(ofertas)
    filas = []
    for id_est in sorted(set(cursos_por) | set(ofertas_por)):
        for f in reglas.combinar_cursos_y_oferta(cursos_por.get(id_est, []), ofertas_por.get(id_est, [])):
            if cod_tipo_ensenanza is not None and f["cod_tipo_ensenanza"] != cod_tipo_ensenanza:
                continue
            filas.append({**f, "id_establecimiento": id_est, **colegios.get(id_est, {"rbd": None, "nombre": None})})
    conteos = {s: 0 for s in reglas.SEMAFOROS}
    for f in filas:
        conteos[f["semaforo"]] += 1
    resumen = reglas.resumen_por_colegio(filas)
    if semaforo:
        filas = [f for f in filas if f["semaforo"] == semaforo]
    return {"anio": anio, "filas": filas, "colegios": resumen, "conteos": conteos}


def generar_excel_monitoreo(datos: dict, meta: dict):
    """Excel sin datos personales. meta: usuario, emitido. Devuelve (buffer, cantidad de filas)."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    columnas = ["RBD", "Colegio", "Curso", "Reconocimiento oficial", "Resolucion", "Capacidad autorizada",
                "Cupos ofrecidos", "Matriculados", "En proceso", "Vacantes", "Semaforo"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Oferta educativa"
    ws.append([f"Monitoreo de oferta educativa {datos['anio']}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([f"Emitido: {meta.get('emitido', '')} por {meta.get('usuario', '')}"])
    ws.append([])
    fila_enc = ws.max_row + 1
    ws.append(columnas)
    relleno = PatternFill("solid", fgColor="25306B")
    for col in range(1, len(columnas) + 1):
        celda = ws.cell(row=fila_enc, column=col)
        celda.font = Font(bold=True, color="FFFFFF", size=10)
        celda.fill = relleno
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(col)].width = 20
    ws.freeze_panes = ws.cell(row=fila_enc + 1, column=1)
    for f in datos["filas"]:
        rec = {True: "Si", False: "No", None: "Sin registrar"}[f["reconocimiento_oficial"]]
        resolucion = f["rex_reconocimiento_numero"] or ""
        if resolucion and f["rex_reconocimiento_fecha"]:
            resolucion += f" ({f['rex_reconocimiento_fecha']})"
        ws.append([f["rbd"], f["nombre"], f["curso_etiqueta"], rec, resolucion, f["capacidad_autorizada"],
                   f["cupos_ofrecidos"], f["matriculados"], f["en_proceso"], f["vacantes"],
                   reglas.ETIQUETA_SEMAFORO[f["semaforo"]]])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer, len(datos["filas"])


# ------------------------------------------------------------------ wizard
def _sin_datos(no_disponible: bool) -> dict:
    return {"estado": "sin_datos", "no_disponible": no_disponible, "matriculados": 0, "en_proceso": 0,
            "capacidad": None, "vacantes": None, "reconocimiento_oficial": None, "avisos": [],
            "capacidad_registrada": False, "curso_encontrado": False,
            "por_confirmar": 0, "cupos": None, "vacantes_hoy": None, "vacantes_si_confirman": None, "ocupacion": "sin_datos"}


def estado_curso_destino(id_establecimiento: int, anio: int, curso_texto: str, codigo: Optional[tuple] = None) -> dict:
    """Estado del curso destino para el aviso del wizard. Solo conteos y estado, sin datos personales.
    `codigo` = (cod_tipo_ensenanza, cod_grado, letra) identifica el curso sin depender del texto libre.
    Nunca lanza: sin migracion o ante cualquier fallo responde 'sin_datos' con no_disponible (el aviso es accesorio)."""
    try:
        return _estado_curso_destino(id_establecimiento, anio, curso_texto, codigo)
    except Exception as e:  # el wizard no debe romperse por un aviso
        print(f"[OFERTA] No se pudo calcular el estado del curso destino: {e}")
        return _sin_datos(True)


def _estado_curso_destino(id_establecimiento: int, anio: int, curso_texto: str, codigo: Optional[tuple] = None) -> dict:
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        return _estado_curso_destino_cur(cur, id_establecimiento, anio, curso_texto, codigo)
    finally:
        cur.close()
        conn.close()
def _estado_curso_destino_cur(cur, id_establecimiento: int, anio: int, curso_texto: str, codigo: Optional[tuple] = None) -> dict:
    clave = clave_curso(curso_texto)
    if not clave and not codigo:
        return _sin_datos(False)
    if not (existe_tabla(cur, T_OFERTA) and existe_tabla(cur, T_CURSO)):
        return _sin_datos(True)
    cursos, ofertas = _leer(cur, anio, id_establecimiento)
    llave = None
    if codigo and codigo[0] is not None and codigo[1] is not None:
        # Por codigos (tipo, grado, letra): el texto libre puede ser otro nombre del mismo curso (Â«Kinder AÂ»).
        pedida = (int(codigo[0]), int(codigo[1]), (codigo[2] or "").strip().upper())
        llave = next((reglas.llave_curso(x) for x in reglas.combinar_cursos_y_oferta(cursos, ofertas)
                      if (x["cod_tipo_ensenanza"], x["cod_grado"], str(x.get("letra") or "").upper()) == pedida), None)
    if llave is None:
        cur.execute(
            f"""SELECT cod_tipo_ensenanza, cod_grado, letra FROM matriculas.curso
               WHERE id_establecimiento = %s AND anio = %s AND ({sql_clave('curso_clave')} = %s OR %s = ANY(curso_textos))
               LIMIT 1""",
            (id_establecimiento, anio, clave, curso_texto),
        )
        f = cur.fetchone()
        if not f:
            return _sin_datos(False)
        llave = (f[0], f[1], f[2] or "")
    fila = next((x for x in reglas.combinar_cursos_y_oferta(cursos, ofertas) if reglas.llave_curso(x) == llave), None)
    if not fila:
        return _sin_datos(False)
    oferta = None if fila["semaforo"] == "sin_datos" else {
        "reconocimiento_oficial": fila["reconocimiento_oficial"], "capacidad_autorizada": fila["capacidad_autorizada"],
        "cupos_ofrecidos": fila["cupos_ofrecidos"],
    }
    return {
        "estado": fila["semaforo"], "no_disponible": False, "matriculados": fila["matriculados"],
        "en_proceso": fila["en_proceso"], "capacidad": fila["capacidad_autorizada"], "vacantes": fila["vacantes"],
        "reconocimiento_oficial": fila["reconocimiento_oficial"],
        "capacidad_registrada": fila["capacidad_autorizada"] is not None, "curso_encontrado": True,
        "por_confirmar": fila["por_confirmar"], "cupos": fila["cupos"], "vacantes_hoy": fila["vacantes_hoy"],
        "vacantes_si_confirman": fila["vacantes_si_confirman"], "ocupacion": fila["ocupacion"],
        "avisos": reglas.avisos_wizard(oferta, fila["matriculados"], fila["en_proceso"]),
    }
def exigir_vacante_curso(cur, usuario, id_establecimiento: int, anio: int, curso_texto: str,
                         ya_cuenta: bool = False, codigo: Optional[tuple] = None) -> None:
    """Bloqueo de sobrecupo en el servidor (steering 23). Llamar dentro de la transaccion de matricular o cambiar de
    curso. 409 si el rol no puede matricular sobre capacidad y los MATRICULADOS reales del curso destino ya llegaron a
    sus cupos (capacidad registrada). Las pre-matriculas por confirmar NO bloquean (solo avisan en pantalla).
    Sin cupos registrados, sin tablas o ante cualquier fallo de lectura: no bloquea."""
    if usuario is None or roles.puede_matricular_sobre_capacidad(usuario.get("rol")):
        return
    cur.execute("SAVEPOINT oferta_vacante")
    try:
        estado = _estado_curso_destino_cur(cur, id_establecimiento, anio, curso_texto, codigo)
        cur.execute("RELEASE SAVEPOINT oferta_vacante")
    except Exception as e:  # el chequeo no debe romper la matricula si la lectura falla
        print(f"[OFERTA] No se pudo evaluar la vacante del curso destino: {e}")
        cur.execute("ROLLBACK TO SAVEPOINT oferta_vacante")
        return
    limite = estado.get("cupos", estado.get("capacidad"))
    tolerancia = getattr(config, "SOBRECUPO_TOLERANCIA", 0)
    if reglas.bloquea_matricula_por_cupos(limite, estado.get("matriculados", 0), ya_cuenta, tolerancia):
        raise HTTPException(status_code=409, detail=reglas.mensaje_sin_vacantes(
            curso_texto, estado["matriculados"], limite, tolerancia))
