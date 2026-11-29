# -*- coding: utf-8 -*-
"""Módulo de carga SIGE: permisos, subida de archivos y clasificación por colegio. Datos ficticios, sin base de datos."""
import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config
from etl.rut import dv_rut
from routers import carga_sige
from security import crear_token_acceso
from services import carga_sige_service as svc

TI, OTRO = "diego.cabrera@slepvalparaiso.cl", "otro.admin@slepvalparaiso.cl"
COLS = ["Año", "RBD", "Cod Tipo Enseñanza", "Cod Grado", "Desc Grado", "Letra Curso", "Run", "Dígito Ver.", "Genero", "Nombres",
        "Apellido Paterno", "Apellido Materno", "Dirección", "Comuna Residencia", "Fecha Nacimiento", "Fecha Incorporación Curso", "Fecha Retiro"]


def html_sige(rbd, cuerpos, cod="110"):
    filas = ["<tr>" + "".join(f"<td>{c}</td>" for c in COLS) + "</tr>"]
    for c in cuerpos:
        celdas = ["2026", rbd, cod, "1", "5° básico", "A", c, dv_rut(c), "F", "Ana", "Prueba", "Uno", "Calle 1", "Valparaíso", "2012-05-01", "2026-03-01", "1900-01-01"]
        filas.append("<tr>" + "".join(f"<td>{x}</td>" for x in celdas) + "</tr>")
    return ("<html><body><table>" + "".join(filas) + "</table></body></html>").encode("latin-1")


def xlsx(ruta, cuerpos):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Nombres", "Apellido paterno", "RUT estudiante", "Curso"])
    for c in cuerpos:
        ws.append(["Ana", "Prueba", float(c), "5° Básico A"])
    wb.save(ruta)
    return ruta.read_bytes()


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(svc, "RAIZ", tmp_path / "trabajos")
    monkeypatch.setattr(svc, "colegios_aplicados", lambda: 1)
    monkeypatch.setattr(config, "CARGA_SIGE_USUARIOS", {TI})
    app = FastAPI()
    app.include_router(carga_sige.router)
    return TestClient(app)


def cab(correo, rol="SLEP"):
    return {"Authorization": "Bearer " + crear_token_acceso({"sub": correo, "rol": rol, "id_usuario": 1, "mfa": True})}


def test_sin_sesion_es_401_y_otro_usuario_es_403(api):
    assert api.get("/carga-sige/permiso").status_code == 401
    assert api.post("/carga-sige/trabajos", headers=cab(OTRO)).status_code == 403
    assert api.get("/carga-sige/cargas", headers=cab(OTRO)).status_code == 403
    assert api.post("/carga-sige/trabajos", headers=cab(TI, rol="Colegio")).status_code == 403     # rol de colegio no entra aunque el correo coincida


def test_permiso_informa_sin_lanzar_error(api):
    assert api.get("/carga-sige/permiso", headers=cab(OTRO)).json() == {"permitido": False}
    p = api.get("/carga-sige/permiso", headers=cab(TI)).json()
    assert p["permitido"] and p["colegios_aplicados"] == 1 and p["puede_aplicar_todos"] is False and p["minimo_para_todos"] == 3


def test_subida_valida_extension_tamano_y_contenido(api, monkeypatch):
    id_t = api.post("/carga-sige/trabajos", headers=cab(TI)).json()["id"]
    url = f"/carga-sige/trabajos/{id_t}/archivos"
    assert api.post(url, headers=cab(TI), files={"archivo": ("x.pdf", b"abc")}).status_code == 400
    assert api.post(url, headers=cab(TI), files={"archivo": ("vacio.xls", b"")}).status_code == 400
    monkeypatch.setattr(svc, "LIMITE_BYTES", 10)
    assert api.post(url, headers=cab(TI), files={"archivo": ("grande.xls", b"x" * 11)}).status_code == 413
    monkeypatch.setattr(svc, "LIMITE_BYTES", 10_000_000)
    r = api.post(url, headers=cab(TI), files={"archivo": ("../../peligroso nombre.xls", html_sige("9001", ["10000001"]))})
    assert r.status_code == 200 and "/" not in r.json()["guardado"] and r.json()["tipo"] == "SIGE"
    assert api.get(f"/carga-sige/trabajos/{id_t}", headers=cab(TI)).json()["archivos"][0]["estado"] == "SUBIDO"


def test_identificador_de_trabajo_invalido_no_permite_salir_de_la_carpeta(api):
    assert api.get("/carga-sige/trabajos/..%2F..%2Fetc", headers=cab(TI)).status_code in (404, 422)
    assert api.get("/carga-sige/trabajos/" + "a" * 32, headers=cab(TI)).status_code == 404
    assert api.get("/carga-sige/trabajos/xyz", headers=cab(TI)).status_code == 404


def test_clasifica_por_rbd_asigna_planillas_por_rut_y_reporta_lo_que_no_sirve(api, tmp_path):
    est = svc.crear_trabajo({"sub": TI})
    id_t = est["id"]
    a = ["10000001", "10000008", "10000015", "10000022", "10000029"]
    b = ["20000003", "20000010", "20000017", "20000024", "20000031"]
    svc.guardar_archivo(id_t, "nomina A basica.xls", html_sige("9001", a, "110"))
    svc.guardar_archivo(id_t, "nomina A media.xls", html_sige("9001", ["10000036"], "310"))
    svc.guardar_archivo(id_t, "nomina B.xls", html_sige("9002", b))
    svc.guardar_archivo(id_t, "planilla A.xlsx", xlsx(tmp_path / "pa.xlsx", a))
    svc.guardar_archivo(id_t, "planilla B.xlsx", xlsx(tmp_path / "pb.xlsx", b))
    svc.guardar_archivo(id_t, "planilla huerfana.xlsx", xlsx(tmp_path / "ph.xlsx", ["30000005", "30000012", "30000019", "30000026", "30000033"]))
    svc.guardar_archivo(id_t, "basura.xls", b"<html><body>no es SIGE</body></html>")
    svc._clasificar(id_t)
    e = svc.leer_estado(id_t)
    assert e["anio"] == 2026 and sorted(e["colegios"]) == ["9001", "9002"]
    assert e["colegios"]["9001"]["archivos_sige"] == ["nomina A basica.xls", "nomina A media.xls"] and e["colegios"]["9001"]["planilla"] == "planilla A.xlsx"
    assert e["colegios"]["9002"]["planilla"] == "planilla B.xlsx"
    por_nombre = {x["nombre"]: x for x in e["archivos"]}
    assert por_nombre["planilla huerfana.xlsx"]["estado"] == "SIN_COLEGIO" and "RUT" in por_nombre["planilla huerfana.xlsx"]["motivo"]
    assert por_nombre["basura.xls"]["estado"] == "NO_VALIDO"
    carpeta = svc.RAIZ / id_t / "colegios"
    assert len(list((carpeta / "9001").glob("*.xls"))) == 2 and len(list((carpeta / "9001").glob("*.xlsx"))) == 1


def test_sin_ninguna_nomina_valida_falla_con_mensaje_claro(api):
    id_t = svc.crear_trabajo({"sub": TI})["id"]
    svc.guardar_archivo(id_t, "basura.xls", b"<html><body>nada</body></html>")
    with pytest.raises(ValueError, match="nómina SIGE válida"):
        svc._clasificar(id_t)


def test_aplicar_exige_estado_listo_y_limita_varios_colegios(api):
    id_t = svc.crear_trabajo({"sub": TI})["id"]
    assert api.post(f"/carga-sige/trabajos/{id_t}/aplicar", headers=cab(TI), json={"rbds": ["9001"]}).status_code == 409
    svc._mutar(id_t, lambda e: (e.update(estado="LISTO", anio=2026),
                                e["colegios"].update({r: {"estado": "ANALIZADO"} for r in ("9001", "9002")})))
    r = api.post(f"/carga-sige/trabajos/{id_t}/aplicar", headers=cab(TI), json={"rbds": ["9001", "9002"]})
    assert r.status_code == 403 and "3 colegios" in r.json()["detail"]                     # solo 1 colegio aplicado hasta ahora
    assert api.post(f"/carga-sige/trabajos/{id_t}/aplicar", headers=cab(TI), json={"rbds": ["9999"]}).status_code == 409
    assert api.post(f"/carga-sige/trabajos/{id_t}/aplicar", headers=cab(TI), json={"rbds": []}).status_code == 400


def test_trabajo_interrumpido_por_reinicio_se_repara(api):
    id_t = svc.crear_trabajo({"sub": TI})["id"]
    svc._mutar(id_t, lambda e: (e.update(estado="APLICANDO"), e["colegios"].update({"9001": {"estado": "APLICANDO"}})))
    e = svc.obtener_trabajo(id_t)                       # nadie tiene el candado: el proceso murió
    assert e["estado"] == "LISTO" and e["colegios"]["9001"]["estado"] == "ERROR" and "interrumpió" in e["mensaje"]


def test_un_solo_proceso_a_la_vez(api):
    assert svc._ocupado.acquire(blocking=False)
    try:
        id_t = svc.crear_trabajo({"sub": TI})["id"]
        svc.guardar_archivo(id_t, "n.xls", html_sige("9001", ["10000001"]))
        r = api.post(f"/carga-sige/trabajos/{id_t}/analizar", headers=cab(TI))
        assert r.status_code == 409 and svc.leer_estado(id_t)["estado"] == "SUBIENDO"        # el estado no se altera si no pudo arrancar
        assert api.post("/carga-sige/cargas/1/revertir", headers=cab(TI)).status_code == 409
    finally:
        svc._ocupado.release()
