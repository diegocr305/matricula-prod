"""Informes semanales por correo: reglas puras, anti-repeticion semanal, banderas, contenido sin datos personales,
envio por correo_limitador y permisos de los endpoints de TI. Sin BD ni SMTP (todo simulado)."""
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

import config
import reglas_informe as ri
import security
from services import email_service, informe_service, proyeccion_service

LUNES_8 = datetime(2027, 3, 1, 9, 0)   # lunes 1-mar-2027, semana ISO 2027-W09
MARTES = datetime(2027, 3, 2, 9, 0)
LUNES_SIGUIENTE = datetime(2027, 3, 8, 9, 0)

RUN = "12.345.678-5"
NOMBRE_ALUMNO = "Juanita Perez Soto"


def fila(id_est=1, **kw):
    base = {"id_establecimiento": id_est, "rbd": str(1000 + id_est), "nombre": f"Liceo {id_est}", "estado": "en_configuracion",
            "requiere_proceso": True, "estructura_confirmada": False, "cursos_sin_capacidad": 2, "proyectados": 100,
            "matriculados_proyeccion": 40, "pendientes_firma": 6, "nuevos_sae_pendientes": 9, "pct_avance_proyectado": 40.0,
            "semaforo": "rojo", "accion_sugerida": "Confirmar la estructura",
            # campos ajenos con datos personales que NUNCA deben llegar al correo
            "alumnos_detalle": [{"run": RUN, "nombre": NOMBRE_ALUMNO}], "run": RUN, "nombre_alumno": NOMBRE_ALUMNO}
    base.update(kw)
    return base


# ------------------------------------------------------------------ reglas puras
def test_semana_clave_iso():
    assert ri.semana_clave(date(2027, 3, 1)) == "2027-W09"
    assert ri.semana_clave(datetime(2027, 1, 1, 10)) == "2026-W53"   # el anio es el ISO


def test_toca_enviar_dia_hora_y_ya_enviado():
    assert ri.toca_enviar(LUNES_8, 0, 8, False)
    assert ri.toca_enviar(datetime(2027, 3, 1, 15), 0, 8, False)         # un retraso el mismo dia igual envia
    assert not ri.toca_enviar(datetime(2027, 3, 1, 7), 0, 8, False)      # antes de la hora
    assert not ri.toca_enviar(MARTES, 0, 8, False)                       # otro dia
    assert not ri.toca_enviar(LUNES_8, 0, 8, True)                       # ya enviado


def test_colegios_en_rojo_exige_requiere_proceso():
    filas = [fila(1), fila(2, semaforo="verde"), fila(3, requiere_proceso=False)]
    assert [c["id_establecimiento"] for c in ri.colegios_en_rojo(filas)] == [1]


def test_cursos_pocas_vacantes():
    est = [{"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "A", "curso_etiqueta": "1° Medio A", "capacidad_autorizada": 40},
           {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "B", "curso_etiqueta": "1° Medio B", "capacidad_autorizada": 40},
           {"cod_tipo_ensenanza": 310, "cod_grado": 1, "letra": "C", "curso_etiqueta": "1° Medio C", "capacidad_autorizada": None}]
    r = ri.cursos_pocas_vacantes(est, {(310, 1, "A"): (37, 0), (310, 1, "B"): (10, 0)})
    assert [c["curso"] for c in r] == ["1° Medio A"] and r[0]["vacantes"] == 3


def test_resumen_director_solo_claves_permitidas():
    r = ri.construir_resumen_director(fila(), {"pendientes_firma_antiguos": 3, "cursos_pocas_vacantes": []})
    assert set(r) == {"nombre", "rbd", "estado", "estructura_confirmada", "proyectados", "matriculados", "pct_avance",
                      "pendientes_firma", "pendientes_firma_antiguos", "nuevos_sae_sin_matricular", "cursos_sin_capacidad",
                      "cursos_pocas_vacantes", "accion_sugerida", "por_confirmar", "variacion"}
    assert RUN not in str(r) and NOMBRE_ALUMNO not in str(r)


def test_resumen_uatp_sin_personas():
    r = ri.construir_resumen_uatp({"anio": 2027, "colegios": [fila(1), fila(2, estado="activo", estructura_confirmada=True)]})
    assert r["proyectados"] == 200 and r["matriculados"] == 80 and r["colegios_activos"] == 1
    assert RUN not in str(r) and NOMBRE_ALUMNO not in str(r)


# ------------------------------------------------------------------ correos: contenido y canal
def _texto_y_html(msg):
    return msg.get_body(("plain",)).get_content(), msg.get_body(("html",)).get_content()


def test_correo_director_sin_run_ni_nombres():
    datos = ri.construir_resumen_director(fila(), {"pendientes_firma_antiguos": 3,
                                                   "cursos_pocas_vacantes": [{"curso": "1° Medio A", "capacidad": 40, "matriculados": 37, "vacantes": 3}]})
    msg = email_service.armar_informe_director("d@slepvalparaiso.cl", datos, 2027, "https://x/proceso-anual?paso=revision")
    texto, html = _texto_y_html(msg)
    for prohibido in (RUN, NOMBRE_ALUMNO, "Juanita"):
        assert prohibido not in texto and prohibido not in html and prohibido not in msg["Subject"]
    assert "1° Medio A (3)" in texto and "aún no está confirmada" in texto


def test_correo_uatp_adjunta_excel_y_sin_personas():
    resumen = ri.construir_resumen_uatp({"anio": 2027, "colegios": [fila(1)]})
    msg = email_service.armar_informe_uatp("u@slepvalparaiso.cl", resumen, b"PK\x03\x04", 2027, "https://x/vista-ejecutiva")
    texto, html = _texto_y_html(msg)
    assert RUN not in texto + html and NOMBRE_ALUMNO not in texto + html
    adjuntos = [p for p in msg.iter_attachments()]
    assert adjuntos[0].get_filename() == "Proceso_anual_2027.xlsx"
    assert adjuntos[0].get_content_subtype().endswith("spreadsheetml.sheet")


@pytest.fixture
def smtp_y_limitador(monkeypatch):
    enviados = []
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda msg, urgente=False: enviados.append(msg))
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "rgm@slepvalparaiso.cl")
    monkeypatch.setattr(email_service, "PASSWORD_APP", "x")
    return enviados


def test_envios_pasan_por_el_limitador_con_construir_correo(smtp_y_limitador, monkeypatch):
    llamadas = []
    original = email_service.construir_correo
    monkeypatch.setattr(email_service, "construir_correo", lambda *a, **k: (llamadas.append(1), original(*a, **k))[1])
    datos = ri.construir_resumen_director(fila(), {})
    n = email_service.enviar_informe_director(["a@slepvalparaiso.cl", "b@slepvalparaiso.cl"], datos, 2027, "https://x")
    assert n == 2 and len(smtp_y_limitador) == 2 and len(llamadas) == 2   # un correo por destinatario


def test_sin_smtp_no_envia(monkeypatch):
    monkeypatch.setattr(email_service, "EMAIL_REMITENTE", "")
    assert email_service.enviar_informe_director(["a@x.cl"], ri.construir_resumen_director(fila(), {}), 2027, "u") == 0


# ------------------------------------------------------------------ barrido semanal
class Cur:
    """Cursor simulado con el registro semanal en memoria (UNIQUE tipo + colegio + semana)."""
    def __init__(self, reg):
        self.reg, self._fila, self.ultimo_id = reg, None, 0

    def execute(self, sql, params=()):
        s = " ".join(sql.split())
        self._fila = None
        if s.startswith("INSERT INTO matriculas.informe_envio"):
            clave = (params[0], params[1], params[2])
            if clave not in self.reg:
                self.ultimo_id += 1
                self.reg[clave] = self.ultimo_id
                self._fila = (self.ultimo_id,)
        elif s.startswith("SELECT 1 FROM matriculas.informe_envio"):
            self._fila = (1,) if tuple(params) in self.reg else None
        elif s.startswith("DELETE FROM matriculas.informe_envio"):
            for k, v in list(self.reg.items()):
                if v == params[0]:
                    del self.reg[k]
        elif "FROM matriculas.usuario" in s:
            self._filas = [("u@slepvalparaiso.cl",), ("t@slepvalparaiso.cl",)]
        elif "COUNT(*)" in s:
            self._fila = (4,)

    def fetchone(self):
        return self._fila

    def fetchall(self):
        return self._filas


class Conn:
    def __init__(self, reg):
        self.cur = Cur(reg)

    def cursor(self):
        return self.cur

    def commit(self): pass
    def rollback(self): pass
    def close(self): pass


@pytest.fixture
def entorno(monkeypatch, smtp_y_limitador):
    reg = {}
    monkeypatch.setattr(informe_service, "get_db_connection", lambda: Conn(reg))
    monkeypatch.setattr(informe_service, "tabla_disponible", lambda cur: True)
    monkeypatch.setattr(informe_service, "_info_anios", lambda: {})
    monkeypatch.setattr(informe_service, "anio_admision_vigente", lambda info: 2027)
    monkeypatch.setattr(informe_service, "destinatarios_director", lambda cur, id_est: [f"dir{id_est}@slepvalparaiso.cl"])
    monkeypatch.setattr(informe_service, "datos_director",
                        lambda cur, id_est, anio, fila=None: ri.construir_resumen_director(fila, {"pendientes_firma_antiguos": 1}))
    datos = {"anio": 2027, "colegios": [fila(1), fila(2), fila(3, requiere_proceso=False)]}
    monkeypatch.setattr(proyeccion_service, "monitoreo_slep", lambda *a, **k: datos)
    monkeypatch.setattr(proyeccion_service, "generar_excel_monitoreo", lambda d, m: (__import__("io").BytesIO(b"PK"), 2))
    monkeypatch.setattr(config, "INFORME_DIAS_SEMANA", (0,))
    monkeypatch.setattr(config, "INFORME_HORA", 8)
    monkeypatch.setattr(config, "INFORME_UATP_ACTIVO", True)
    monkeypatch.setattr(config, "INFORME_DIRECTOR_ACTIVO", True)
    return reg, smtp_y_limitador


def test_banderas_apagadas_no_envia_nada(entorno, monkeypatch):
    reg, enviados = entorno
    monkeypatch.setattr(config, "INFORME_UATP_ACTIVO", False)
    monkeypatch.setattr(config, "INFORME_DIRECTOR_ACTIVO", False)
    assert informe_service.enviar_semanal(LUNES_8) == {"uatp": 0, "directores": 0, "colegios": 0}
    assert enviados == [] and reg == {}


def test_primer_barrido_envia_uatp_y_directores_solo_de_colegios_que_requieren_proceso(entorno):
    reg, enviados = entorno
    r = informe_service.enviar_semanal(LUNES_8)
    assert r == {"uatp": 2, "directores": 2, "colegios": 2}
    assert len(enviados) == 4
    assert set(reg) == {("uatp", 0, "20270301"), ("director", 1, "20270301"), ("director", 2, "20270301")}


def test_segundo_barrido_misma_semana_no_repite(entorno):
    reg, enviados = entorno
    informe_service.enviar_semanal(LUNES_8)
    antes = len(enviados)
    r = informe_service.enviar_semanal(datetime(2027, 3, 1, 14, 0))
    assert r == {"uatp": 0, "directores": 0, "colegios": 0} and len(enviados) == antes


def test_semana_siguiente_si_envia(entorno):
    reg, enviados = entorno
    informe_service.enviar_semanal(LUNES_8)
    antes = len(enviados)
    r = informe_service.enviar_semanal(LUNES_SIGUIENTE)
    assert r["uatp"] == 2 and len(enviados) == antes + 4


def test_otro_dia_no_envia(entorno):
    reg, enviados = entorno
    assert informe_service.enviar_semanal(MARTES)["uatp"] == 0 and enviados == []


def test_fallo_total_libera_el_claim_para_reintentar(entorno, monkeypatch):
    reg, enviados = entorno
    monkeypatch.setattr(email_service.correo_limitador, "enviar", lambda msg, urgente=False: (_ for _ in ()).throw(RuntimeError("smtp")))
    r = informe_service.enviar_semanal(LUNES_8)
    assert r == {"uatp": 0, "directores": 0, "colegios": 0} and reg == {}


# ------------------------------------------------------------------ permisos de los endpoints de TI
@pytest.fixture
def cliente(monkeypatch):
    from main import app
    import routers.vista_ejecutiva as router
    registros = []
    monkeypatch.setattr(router, "registrar_exportacion", lambda *a, **k: registros.append(a))
    monkeypatch.setattr(informe_service, "enviar_uatp_ahora", lambda anio=None: {"anio": anio, "destinatarios": 2})
    monkeypatch.setattr(informe_service, "vista_previa_director",
                        lambda id_est, anio=None: {"asunto": "a", "html": "<p>x</p>", "texto": "x", "destinatarios_cantidad": 1})
    c = TestClient(app)
    c.registros = registros

    def como(rol):
        usuario = {"sub": "a@slepvalparaiso.cl", "rol": rol, "id_usuario": 9, "id_establecimiento": None, "alcance_cursos": None}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: usuario
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


def test_ti_envia_y_queda_en_auditoria(cliente):
    r = cliente.como("admin_slep").post("/vista-ejecutiva/informe-uatp/enviar?anio=2027")
    assert r.status_code == 200 and r.json()["destinatarios"] == 2
    assert cliente.registros[-1][1] == "informe_uatp_manual"


def test_ti_vista_previa_y_auditoria(cliente):
    r = cliente.como("admin_slep").get("/vista-ejecutiva/informe-director/vista-previa?establecimiento_id=1&anio=2027")
    assert r.status_code == 200 and r.json()["html"] == "<p>x</p>"
    assert cliente.registros[-1][1] == "informe_director_vista_previa"


@pytest.mark.parametrize("rol", ["UATP", "Visualizador_SLEP", "Planificacion_SLEP", "Admision_SLEP", "Colegio", "Matriculador"])
def test_los_demas_roles_reciben_403_nunca_401(cliente, rol):
    c = cliente.como(rol)
    assert c.post("/vista-ejecutiva/informe-uatp/enviar?anio=2027").status_code in (403,)
    assert c.get("/vista-ejecutiva/informe-director/vista-previa?establecimiento_id=1&anio=2027").status_code == 403
    assert cliente.registros == []


def test_sin_smtp_o_tabla_responde_503(cliente, monkeypatch):
    def falla(anio=None):
        raise informe_service.InformeNoDisponible("El correo (SMTP) no esta configurado en el servidor.")
    monkeypatch.setattr(informe_service, "enviar_uatp_ahora", falla)
    assert cliente.como("admin_slep").post("/vista-ejecutiva/informe-uatp/enviar?anio=2027").status_code == 503


def test_resumen_incluye_informes_solo_para_ti(cliente, monkeypatch):
    from services import vista_ejecutiva_service
    monkeypatch.setattr(vista_ejecutiva_service, "resumen", lambda anio: {"anio": anio, "colegios": []})
    assert "informes" in cliente.como("admin_slep").get("/vista-ejecutiva?anio=2027").json()
    assert "informes" not in cliente.como("UATP").get("/vista-ejecutiva?anio=2027").json()


# ------------------------------------------------------------------ rediseño de los correos (cifras, semaforo, CTA, texto plano)
import datetime as _dt

CORTE = _dt.date(2027, 3, 8)
PREVIAS = {1: {"proyectados": 100, "matriculados": 30}, 2: {"proyectados": 100, "matriculados": 36}}


def _filas_uatp():
    return [fila(1, estado="no_iniciado", matriculados_proyeccion=40, por_confirmar=50),
            fila(2, estado="activo", estructura_confirmada=True, cursos_sin_capacidad=0, firmadas=0, semaforo="amarillo",
                 matriculados_proyeccion=44, por_confirmar=30),
            fila(3, estado="activo", estructura_confirmada=True, cursos_sin_capacidad=3, semaforo="rojo", matriculados_proyeccion=10),
            fila(4, estado="activo", estructura_confirmada=True, cursos_sin_capacidad=0, firmadas=5, semaforo="verde",
                 matriculados_proyeccion=90, pct_avance_proyectado=90.0)]


def _correo_uatp(previas=None, excel=b"PK"):
    resumen = ri.construir_resumen_uatp({"anio": 2027, "colegios": _filas_uatp()}, previas)
    msg = email_service.armar_informe_uatp("u@slepvalparaiso.cl", resumen, excel, 2027, "https://x/vista-ejecutiva", corte=CORTE)
    return resumen, msg, *_texto_y_html(msg)


def _datos_director(**extra):
    return ri.construir_resumen_director(fila(estructura_confirmada=False, por_confirmar=21),
                                         {"pendientes_firma_antiguos": 3, "variacion": extra.get("variacion"),
                                          "cursos_pocas_vacantes": [{"curso": "1° Medio A", "capacidad": 40, "matriculados": 37, "vacantes": 3}]})


def test_variacion_usa_el_mismo_conjunto_y_omite_sin_historial():
    filas = _filas_uatp()
    assert ri.variacion(filas, None) is None and ri.variacion(filas, {}) is None
    v = ri.variacion(filas, PREVIAS)   # colegios 1 y 2: ahora 40+44 de 200 (42,0 %), antes 30+36 (33,0 %)
    assert v["delta_matriculados"] == 18 and v["delta_pp"] == 9.0 and v["pct_previo"] == 33.0


def test_top5_atencion_y_avance_solo_rbd_y_nombre():
    filas = _filas_uatp()
    atencion = ri.top_atencion(filas)
    assert [a["motivo"] for a in atencion][:3] == ["No ha iniciado el proceso", "Proceso activo sin firmas", "3 curso(s) sin capacidad"]
    assert all(set(a) == {"rbd", "nombre", "semaforo", "motivo", "pct_avance", "proyectados", "matriculados"} for a in atencion)
    avance = ri.top_avance(filas)
    assert avance[0]["rbd"] == "1004" and len(avance) <= 5


def test_uatp_html_tarjetas_semaforo_cta_y_totales():
    _, msg, texto, html = _correo_uatp(PREVIAS)
    for etiqueta in ("Proyectados", "Matriculados", "Por confirmar", "Pendientes de firma"):
        assert etiqueta in html and etiqueta in texto
    for palabra in ("Rojo", "Amarillo", "Verde"):                 # semaforo siempre con texto, no solo color
        assert f"&#9679; {palabra}" in html and f"[{palabra}]" in texto
    assert html.count("Abrir la vista ejecutiva") == 1 and "background:#006BB9" in html   # un solo CTA azul institucional
    assert "Fecha de corte: 08-03-2027" in html and "Fecha de corte: 08-03-2027" in texto
    assert "Colegios con proceso de matrícula (SAE)" in html and "Total SLEP" in html
    assert "Los 5 establecimientos con más avance" in html and "Los 5 establecimientos que requieren atención" in html
    assert "1001" in html and "Liceo 1" in html                       # RBD y nombre
    assert "max-width:600px" in html and 'role="presentation"' in html and "<script" not in html and "<link" not in html
    assert "Proceso_anual_2027.xlsx" in html and "No contiene datos de estudiantes" in html


def test_uatp_flecha_y_frase_semanal_con_historial_y_omitidas_sin_el():
    _, _, texto, html = _correo_uatp(PREVIAS)
    assert "&#9650;" in html and "▲ +9,0 pp respecto de la semana anterior" in texto
    assert "+18 matriculados desde la semana anterior." in texto and "+18 matriculados" in html
    _, _, texto, html = _correo_uatp(None)
    assert "&#9650;" not in html and "&#9660;" not in html and "semana anterior" not in html + texto
    assert "Fecha de corte" in html                                   # el encabezado sigue sin la flecha


def test_uatp_flecha_baja_y_texto_alternativo():
    previas = {1: {"proyectados": 100, "matriculados": 60}, 2: {"proyectados": 100, "matriculados": 60}}
    _, msg, texto, html = _correo_uatp(previas)
    assert "&#9660;" in html and "▼ -18,0 pp respecto de la semana anterior" in texto
    assert msg.get_body(("plain",)) is not None and "<table" not in texto and "Abrir la vista ejecutiva: https://x/vista-ejecutiva" in texto


def test_uatp_sin_datos_personales_en_html_ni_texto():
    resumen, msg, texto, html = _correo_uatp(PREVIAS)
    for prohibido in (RUN, NOMBRE_ALUMNO, "Juanita"):
        assert prohibido not in texto + html + msg["Subject"] and prohibido not in str(resumen)


def test_director_html_cifras_checklist_enlaces_y_cta():
    msg = email_service.armar_informe_director(
        "d@slepvalparaiso.cl", _datos_director(variacion={"delta_pp": 2.5, "delta_matriculados": 7, "pct_previo": 37.5}), 2027,
        "https://x/proceso-anual?paso=revision&anio=2027",
        {"cursos": "https://x/proceso-anual?paso=cursos&anio=2027", "matriculas": "https://x/matriculas", "oferta": "https://x/oferta"}, corte=CORTE)
    texto, html = _texto_y_html(msg)
    assert "Lleva 40 de 100 matriculados proyectados (40,0 %)" in texto and "Lleva 40 de 100" in html
    for etiqueta in ("Proyectados", "Matriculados", "Por confirmar", "Pendientes de firma"):
        assert etiqueta in html and etiqueta in texto
    assert "✘" in html and "⚠" in html and "Pendiente:" in html and "Revisar:" in html
    assert "https://x/proceso-anual?paso=cursos&amp;anio=2027" in html and "https://x/matriculas" in html and "https://x/oferta" in html
    assert "Descargar pendientes (Excel)" in texto and "«Faltan por renovar»" in texto
    assert "▲ +2,5 pp respecto de la semana anterior" in texto and "+7 matriculados desde la semana anterior." in texto
    assert html.count("Ver el proceso de matrícula") == 1 and "tecnologia@slepvalparaiso.cl" in texto
    assert "Fecha de corte: 08-03-2027" in html and "Liceo 1 · RBD 1001" in html
    for prohibido in (RUN, NOMBRE_ALUMNO, "Juanita"):
        assert prohibido not in texto + html


def test_director_checklist_ok_muestra_listo():
    datos = ri.construir_resumen_director(fila(estado="activo", estructura_confirmada=True, cursos_sin_capacidad=0, pendientes_firma=0,
                                               nuevos_sae_pendientes=0), {"pendientes_firma_antiguos": 0})
    texto, html = _texto_y_html(email_service.armar_informe_director("d@slepvalparaiso.cl", datos, 2027, "https://x/p"))
    assert "✔" in html and "Listo:" in html and "✔ Listo:" in texto


def test_director_sin_historial_omite_flecha():
    msg = email_service.armar_informe_director("d@slepvalparaiso.cl", _datos_director(), 2027, "https://x/p", corte=CORTE)
    texto, html = _texto_y_html(msg)
    assert "&#9650;" not in html and "&#9660;" not in html and "semana anterior" not in html + texto


def test_director_plazo_solo_si_la_variable_esta_definida(monkeypatch):
    monkeypatch.setattr(config, "INFORME_FECHA_LIMITE_RENOVACION", "")
    texto, html = _texto_y_html(email_service.armar_informe_director("d@slepvalparaiso.cl", _datos_director(), 2027, "https://x/p"))
    assert "Plazo de renovación" not in texto + html and "tecnologia@slepvalparaiso.cl" in texto
    monkeypatch.setattr(config, "INFORME_FECHA_LIMITE_RENOVACION", "22 de marzo")
    texto, html = _texto_y_html(email_service.armar_informe_director("d@slepvalparaiso.cl", _datos_director(), 2027, "https://x/p"))
    assert "Plazo de renovación: hasta el 22 de marzo." in texto and "Plazo de renovación: hasta el 22 de marzo." in html


def test_checklist_director_estados():
    d = ri.construir_resumen_director(fila(estado="activo", estructura_confirmada=True, cursos_sin_capacidad=0, pendientes_firma=0,
                                           nuevos_sae_pendientes=0), {"pendientes_firma_antiguos": 0})
    assert {i[0] for i in ri.checklist_director(d, {})} == {"ok"}
    d = ri.construir_resumen_director(fila(), {"pendientes_firma_antiguos": 2})
    estados = [i[0] for i in ri.checklist_director(d, {})]
    assert "mal" in estados and "aviso" in estados


def test_fotos_previas_sin_tabla_o_con_error_devuelve_vacio():
    from services import foto_diaria_service

    class Roto:
        def execute(self, *a, **k):
            raise RuntimeError("sin tabla")
    assert foto_diaria_service.fotos_previas(Roto(), 2027) == {}


def test_texto_html_escapa_valores():
    from services import email_html as eh
    b = eh.tabla(["A"], [["<script>x</script>"]])
    assert "<script>" not in b.html and "&lt;script&gt;" in b.html

# ------------------------------------------------------------------ varios dias de envio (INFORME_DIA_SEMANA="0,4")
VIERNES = datetime(2027, 3, 5, 9, 0)
def test_parsear_dias_semana():
    assert config.parsear_dias_semana("0,4") == (0, 4)
    assert config.parsear_dias_semana(" 4 , 0 ,4") == (0, 4)
    assert config.parsear_dias_semana("0,1,2,3,4") == (0, 1, 2, 3, 4)
    assert config.parsear_dias_semana("0") == (0,)
def test_parsear_dias_semana_invalidos_se_ignoran_con_aviso(caplog):
    with caplog.at_level("WARNING"):
        assert config.parsear_dias_semana("0,9,x,-1,4") == (0, 4)
    assert "invalido" in caplog.text
    assert config.parsear_dias_semana("") == (0,)
    assert config.parsear_dias_semana("x,9") == (0,)
    assert config.parsear_dias_semana(None) == (0,)
def test_toca_enviar_lunes_y_viernes():
    assert ri.toca_enviar(LUNES_8, (0, 4), 8, False)
    assert ri.toca_enviar(VIERNES, (0, 4), 8, False)
    assert not ri.toca_enviar(MARTES, (0, 4), 8, False)
    assert not ri.toca_enviar(datetime(2027, 3, 5, 7), (0, 4), 8, False)   # antes de la hora
    assert ri.toca_enviar(LUNES_8, 0, 8, False) and not ri.toca_enviar(VIERNES, 0, 8, False)   # un solo dia, como antes
def test_clave_por_dia_cabe_en_varchar8_y_no_choca_con_la_semanal():
    assert ri.dia_clave(LUNES_8) == "20270301" and ri.dia_clave(date(2027, 3, 5)) == "20270305"
    assert len(ri.dia_clave(LUNES_8)) <= 8
    assert ri.dia_clave(LUNES_8) != ri.semana_clave(LUNES_8)
def test_lunes_y_viernes_envian_cada_uno_una_vez(entorno, monkeypatch):
    reg, enviados = entorno
    monkeypatch.setattr(config, "INFORME_DIAS_SEMANA", (0, 4))
    assert informe_service.enviar_semanal(LUNES_8)["uatp"] == 2
    antes = len(enviados)
    assert informe_service.enviar_semanal(datetime(2027, 3, 1, 15))["uatp"] == 0       # mismo dia: no repite
    assert informe_service.enviar_semanal(MARTES)["uatp"] == 0                         # dia no configurado
    assert informe_service.enviar_semanal(VIERNES)["uatp"] == 2                        # el viernes sale otro
    assert informe_service.enviar_semanal(datetime(2027, 3, 5, 18))["uatp"] == 0
    assert len(enviados) == antes + 4
    assert all(len(k[2]) <= 8 for k in reg) and {k[2] for k in reg} == {"20270301", "20270305"}
def test_un_solo_dia_envia_una_vez_por_semana(entorno):
    reg, enviados = entorno   # INFORME_DIAS_SEMANA = (0,)
    informe_service.enviar_semanal(LUNES_8)
    assert informe_service.enviar_semanal(VIERNES)["uatp"] == 0
    assert {k[2] for k in reg} == {"20270301"}
