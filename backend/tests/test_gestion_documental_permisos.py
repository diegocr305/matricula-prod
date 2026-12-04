"""Permisos del modulo documental: aislamiento por colegio, documento sensible, nivel central solo con acceso compartido,
bitacora de accesos y matriz de roles sobre el router (TestClient). Sin BD ni red."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import roles
import security
from fake_documental import mundo, usuario  # noqa: F401  (fixture)
from services import documento_gestion_service as svc

DIRECTOR = usuario(1, "Colegio")
JEFE = usuario(2, "Docente_Jefe")
MATRICULADOR = usuario(3, "Matriculador")
VISUALIZADOR = usuario(4, "Visualizador_Colegio")
OTRO_COLEGIO = usuario(60, "Colegio", colegio=99)
UATP = usuario(50, "UATP", colegio=None)


def http(fn, *a, **k):
    with pytest.raises(HTTPException) as e:
        fn(*a, **k)
    return e.value.status_code


def firmado(mundo, u=JEFE, **kw):
    d = mundo.crear_y_enviar(u, **kw)
    mundo.firmar_todos(d["id"])
    return d["id"]


# --------------------------------------------------------------------------- aislamiento por colegio
def test_colegio_ajeno_recibe_404_uniforme(mundo):
    id_doc = firmado(mundo)
    inexistente = http(svc.obtener, OTRO_COLEGIO, 9999)
    ajeno = http(svc.obtener, OTRO_COLEGIO, id_doc)
    assert ajeno == inexistente == 404
    for accion in (lambda: svc.descargar_pdf(OTRO_COLEGIO, id_doc), lambda: svc.eventos(OTRO_COLEGIO, id_doc),
                   lambda: svc.compartir(OTRO_COLEGIO, id_doc, None, "UATP", None), lambda: svc.anular(OTRO_COLEGIO, id_doc, "x"),
                   lambda: svc.distribuir_memorandum(OTRO_COLEGIO, id_doc)):
        assert http(accion) == 404


def test_mismo_mensaje_para_inexistente_y_ajeno(mundo):
    id_doc = firmado(mundo)
    with pytest.raises(HTTPException) as a:
        svc.obtener(OTRO_COLEGIO, id_doc)
    with pytest.raises(HTTPException) as b:
        svc.obtener(OTRO_COLEGIO, 9999)
    assert a.value.detail == b.value.detail


def test_listado_solo_trae_el_propio_colegio(mundo):
    firmado(mundo)
    assert len(svc.listar(DIRECTOR, {})) == 1
    assert svc.listar(OTRO_COLEGIO, {}) == []


def test_no_sensible_lo_ve_todo_el_colegio(mundo):
    id_doc = firmado(mundo)
    for u in (DIRECTOR, JEFE, MATRICULADOR, VISUALIZADOR):
        assert svc.obtener(u, id_doc)["id"] == id_doc


def test_borrador_solo_para_su_redactor_ni_el_director(mundo):
    b = svc.crear_borrador(JEFE, "acta_compromiso", mundo.acta_valida(), anio=2027)
    assert svc.obtener(JEFE, b["id"])["id"] == b["id"]
    assert http(svc.obtener, DIRECTOR, b["id"]) == 404
    assert svc.listar(DIRECTOR, {}) == []


# --------------------------------------------------------------------------- documento sensible
def sensible(mundo):
    d = mundo.crear_y_enviar(JEFE, "memorandum", sensible=True,
                             destinatarios=[{"id_usuario": 3, "tipo": "para"}])  # destinatario interno: Matriculador 3
    mundo.firmar_todos(d["id"])
    return d["id"]


def test_sensible_lo_ven_redactor_firmantes_destinatarios_y_director(mundo):
    id_doc = sensible(mundo)
    assert svc.obtener(JEFE, id_doc)["sensible"] is True  # redactor y firmante
    assert svc.obtener(DIRECTOR, id_doc)["id"] == id_doc  # Director/a (firmante)
    assert svc.obtener(MATRICULADOR, id_doc)["id"] == id_doc  # destinatario interno


def test_sensible_oculto_a_los_demas_con_404(mundo):
    id_doc = sensible(mundo)
    assert http(svc.obtener, VISUALIZADOR, id_doc) == 404
    assert http(svc.descargar_pdf, VISUALIZADOR, id_doc) == 404
    assert svc.listar(VISUALIZADOR, {}) == []
    otro = usuario(9, "Docente_Jefe")
    mundo.agregar_usuario(9, "Docente_Jefe")
    assert http(svc.obtener, otro, id_doc) == 404


def test_sensible_con_acceso_explicito_a_un_usuario_del_colegio(mundo):
    id_doc = sensible(mundo)
    mundo.agregar_usuario(9, "Visualizador_Colegio")
    nuevo = usuario(9, "Visualizador_Colegio")
    assert http(svc.obtener, nuevo, id_doc) == 404
    svc.compartir(DIRECTOR, id_doc, 9, None, "Consulta del comite")
    assert svc.obtener(nuevo, id_doc)["id"] == id_doc


# --------------------------------------------------------------------------- nivel central
def test_nivel_central_no_ve_nada_por_defecto(mundo):
    id_doc = firmado(mundo)
    for rol in ("UATP", "Planificacion_SLEP", "Visualizador_SLEP", "admin_slep"):
        u = usuario(50, rol, colegio=None)
        assert svc.listar(u, {}) == []
        assert http(svc.obtener, u, id_doc) == 404
        assert http(svc.descargar_pdf, u, id_doc) == 404


def test_nivel_central_ve_lo_compartido_por_usuario_y_por_rol(mundo):
    id_doc = firmado(mundo)
    svc.compartir(DIRECTOR, id_doc, 50, None, "Revision UATP")
    assert svc.obtener(UATP, id_doc)["id"] == id_doc
    assert [d["id"] for d in svc.listar(UATP, {})] == [id_doc]
    plan = usuario(51, "Planificacion_SLEP", colegio=None)
    assert http(svc.obtener, plan, id_doc) == 404
    svc.compartir(DIRECTOR, id_doc, None, "Planificacion_SLEP", "Planificacion")
    assert svc.obtener(plan, id_doc)["id"] == id_doc
    # ve el contenido pero no puede compartirlo ni anularlo
    assert svc.obtener(plan, id_doc)["permisos"]["compartir"] is False
    assert http(svc.anular, plan, id_doc, "x") == 403
    assert http(svc.compartir, plan, id_doc, 3, None, None) == 403


def test_revocar_acceso_corta_la_visibilidad(mundo):
    id_doc = firmado(mundo)
    r = svc.compartir(DIRECTOR, id_doc, 50, None, None)
    svc.revocar_acceso(DIRECTOR, id_doc, r["id"])
    assert http(svc.obtener, UATP, id_doc) == 404
    assert http(svc.revocar_acceso, DIRECTOR, id_doc, r["id"]) == 404  # ya revocado


def test_compartir_valida_destino(mundo):
    id_doc = firmado(mundo)
    assert http(svc.compartir, DIRECTOR, id_doc, None, "Matriculador", None) == 422  # no es un rol central
    assert http(svc.compartir, DIRECTOR, id_doc, None, None, None) == 422
    assert http(svc.compartir, DIRECTOR, id_doc, 50, "UATP", None) == 422  # usuario y rol a la vez
    assert http(svc.compartir, DIRECTOR, id_doc, 60, None, None) == 422  # persona de otro colegio
    assert http(svc.compartir, DIRECTOR, id_doc, 12345, None, None) == 422
    assert http(svc.compartir, JEFE, id_doc, 50, None, None) == 403  # redactor no destinatario ni Director/a


def test_destinatario_interno_puede_compartir(mundo):
    d = mundo.crear_y_enviar(JEFE, "memorandum", destinatarios=[{"id_usuario": 3, "tipo": "para"}])
    mundo.firmar_todos(d["id"])
    assert svc.compartir(MATRICULADOR, d["id"], None, "UATP", "Corresponde a UATP")["ok"]
    assert svc.obtener(UATP, d["id"])["id"] == d["id"]


# --------------------------------------------------------------------------- auditoria de accesos
def test_ver_descargar_compartir_y_revocar_quedan_en_la_bitacora(mundo):
    id_doc = firmado(mundo)
    svc.obtener(MATRICULADOR, id_doc)
    svc.descargar_pdf(MATRICULADOR, id_doc)
    r = svc.compartir(DIRECTOR, id_doc, 50, None, "Revision")
    svc.obtener(UATP, id_doc)
    svc.revocar_acceso(DIRECTOR, id_doc, r["id"])
    ver = mundo.eventos_de(id_doc, "ver")
    assert [e["id_usuario"] for e in ver] == [3, 50]
    assert [e["id_usuario"] for e in mundo.eventos_de(id_doc, "descargar")] == [3]
    assert [e["id_usuario"] for e in mundo.eventos_de(id_doc, "compartir")] == [1]
    assert [e["id_usuario"] for e in mundo.eventos_de(id_doc, "revocar_acceso")] == [1]
    assert {e["evento"] for e in mundo.evs} >= {"crear", "enviar_a_firma", "firmar", "cerrar"}


def test_un_acceso_denegado_no_deja_evento_de_ver(mundo):
    id_doc = firmado(mundo)
    http(svc.obtener, OTRO_COLEGIO, id_doc)
    assert mundo.eventos_de(id_doc, "ver") == []


def test_bitacora_solo_para_redactor_y_director(mundo):
    id_doc = firmado(mundo)
    assert svc.eventos(JEFE, id_doc) and svc.eventos(DIRECTOR, id_doc)
    assert http(svc.eventos, MATRICULADOR, id_doc) == 403
    assert http(svc.eventos, VISUALIZADOR, id_doc) == 403


def test_id_usuario_del_jwt_nunca_del_cliente(mundo):
    d = svc.crear_borrador(JEFE, "acta_compromiso", {**mundo.acta_valida(), "id_redactor": 1, "id_usuario": 1}, anio=2027)
    assert d["id_redactor"] == 2


# --------------------------------------------------------------------------- matriz de roles sobre el router
@pytest.fixture
def cliente(mundo):
    from main import app
    c = TestClient(app)

    def como(rol, id_usuario=2, colegio=17, alcance=None):
        u = {"sub": f"u{id_usuario}@slepvalparaiso.cl", "rol": rol, "id_usuario": id_usuario, "id_establecimiento": colegio,
             "alcance_cursos": alcance}
        app.dependency_overrides[security.obtener_usuario_actual] = lambda: u
        return c
    c.como = como
    yield c
    app.dependency_overrides.clear()


ROLES_CON_PESTANA = ["Colegio", "Matriculador", "Docente_Jefe", "Visualizador_Colegio", "UATP", "Visualizador_SLEP",
                     "Planificacion_SLEP", "admin_slep"]


@pytest.mark.parametrize("rol", ROLES_CON_PESTANA)
def test_todos_los_perfiles_tienen_la_pestana_documentos(rol):
    assert roles.puede_ver_pestana(rol, roles.TAB_DOCUMENTOS)
    assert roles.TAB_DOCUMENTOS in roles.TODAS_LAS_PESTANAS


@pytest.mark.parametrize("rol", ROLES_CON_PESTANA)
def test_listar_y_tipos_para_cada_rol(cliente, rol):
    colegio = None if roles.es_slep(rol) else 17
    c = cliente.como(rol, colegio=colegio)
    assert c.get("/gestion-documental/tipos").status_code == 200
    assert c.get("/gestion-documental").status_code == 200


def test_rol_desconocido_recibe_403(cliente):
    assert cliente.como("Alumno").get("/gestion-documental/tipos").status_code == 403


@pytest.mark.parametrize("rol,esperado", [("Colegio", 200), ("Matriculador", 200), ("Docente_Jefe", 200),
                                          ("Visualizador_Colegio", 403), ("UATP", 403), ("Visualizador_SLEP", 403),
                                          ("Planificacion_SLEP", 403), ("admin_slep", 403)])
def test_quien_crea_documentos(cliente, mundo, rol, esperado):
    colegio = None if roles.es_slep(rol) else 17
    r = cliente.como(rol, colegio=colegio).post("/gestion-documental", json={"tipo": "acta_compromiso", "contenido": mundo.acta_valida(), "anio": 2027})
    assert r.status_code == esperado


def test_docente_jefe_acotado_por_curso_usa_el_modulo(cliente, mundo):
    c = cliente.como("Docente_Jefe", alcance=frozenset({(2027, "1 medio a")}))
    r = c.post("/gestion-documental", json={"tipo": "acta_compromiso", "contenido": mundo.acta_valida(), "anio": 2027})
    assert r.status_code == 200 and r.json()["estado"] == "borrador"  # los documentos son por colegio (decision 10)


def test_endpoints_del_router_por_http_firma_y_flujo(cliente, mundo):
    c = cliente.como("Docente_Jefe", id_usuario=2)
    d = c.post("/gestion-documental", json={"tipo": "memorandum", "contenido": mundo.memo_valido(), "anio": 2027,
                                           "destinatarios": [{"id_usuario": 3}]}).json()
    r = c.post(f"/gestion-documental/{d['id']}/enviar-a-firma", json={})
    assert r.status_code == 200 and r.json()["estado"] == "en_firma"
    mal = c.post(f"/gestion-documental/{d['id']}/firmar", json={"via": "mineduc", "codigo": "000000"})
    assert mal.status_code == 422  # un codigo incorrecto jamas es 401
    ok = c.post(f"/gestion-documental/{d['id']}/firmar", json={"via": "mineduc", "codigo": "123456"})
    assert ok.status_code == 200 and ok.json()["estado"] == "en_firma"
    c1 = cliente.como("Colegio", id_usuario=1)
    ok = c1.post(f"/gestion-documental/{d['id']}/firmar", json={"via": "mineduc", "codigo": "123456"})
    assert ok.status_code == 200 and ok.json()["estado"] == "firmado"
    pdf = c1.get(f"/gestion-documental/{d['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["cache-control"] == "no-store"
    assert c1.get(f"/gestion-documental/{d['id']}/eventos").status_code == 200
    assert cliente.como("Matriculador", id_usuario=3).get(f"/gestion-documental/{d['id']}/eventos").status_code == 403
    assert cliente.como("Colegio", id_usuario=60, colegio=99).get(f"/gestion-documental/{d['id']}").status_code == 404
    c1 = cliente.como("Colegio", id_usuario=1)  # el cliente es compartido: la ultima identidad manda
    assert c1.post(f"/gestion-documental/{d['id']}/anular", json={"motivo": "Error"}).json()["estado"] == "anulado"
    assert cliente.como("Docente_Jefe", id_usuario=2).post(f"/gestion-documental/{d['id']}/anular", json={"motivo": "x"}).status_code == 403


def test_listas_auxiliares(cliente, mundo):
    c = cliente.como("Docente_Jefe", id_usuario=2)
    firmantes = c.get("/gestion-documental/firmantes-posibles").json()
    assert {f["id_usuario"] for f in firmantes} == {1, 2, 3}  # el Visualizador (4) no firma
    internos = c.get("/gestion-documental/destinatarios-internos").json()
    assert {f["id_usuario"] for f in internos} == {1, 2, 3, 4}
    assert c.get("/gestion-documental/acuerdos").json() == []
    assert cliente.como("UATP", colegio=None).get("/gestion-documental/firmantes-posibles").status_code == 403
