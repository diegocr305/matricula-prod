"""Flujo del motor documental: borrador -> en_firma -> firmado, rechazo, anulacion, inmutabilidad y adenda.
Repositorio en memoria (tests/fake_documental.py); la firma OTP se simula. Sin BD ni red."""
import hashlib

import pytest
from fastapi import HTTPException

import reglas_documental as reglas
from fake_documental import mundo, usuario  # noqa: F401  (fixture)
from services import documento_gestion_service as svc

DIRECTOR = usuario(1, "Colegio")
JEFE = usuario(2, "Docente_Jefe")
MATRICULADOR = usuario(3, "Matriculador")


def codigo_http(fn, *a, **k):
    with pytest.raises(HTTPException) as e:
        fn(*a, **k)
    return e.value.status_code


def test_acta_recorre_borrador_en_firma_firmado_con_dos_firmantes(mundo):
    d = svc.crear_borrador(JEFE, "acta_consejo_profesores", mundo.acta_valida(), anio=2027)
    assert d["estado"] == "borrador" and d["folio_texto"] is None  # los borradores no consumen folio
    d = svc.enviar_a_firma(JEFE, d["id"])
    assert d["estado"] == "en_firma"
    assert d["folio_texto"] == "ACT-CPR-1520-2027-0001"
    assert [f["id_usuario"] for f in d["firmantes"]] == [2, 1]  # redactor + Director/a
    # primera firma: sigue en firma
    r1 = svc.firmar(JEFE, d["id"], "mineduc", "123456")
    assert r1["estado"] == "en_firma" and r1["resultado_firma"]["cerrado"] is False
    # segunda firma: cierra
    r2 = svc.firmar(DIRECTOR, d["id"], "mineduc", "123456")
    assert r2["estado"] == "firmado" and r2["resultado_firma"]["cerrado"] is True
    assert r2["codigo_verificacion"].startswith("RGM-") and reglas.normalizar_codigo(r2["codigo_verificacion"])
    doc = mundo.docs[d["id"]]
    pdf = mundo.archivos[doc["ruta_pdf"]]
    assert pdf.startswith(b"%PDF") and hashlib.sha256(pdf).hexdigest() == doc["huella_pdf"]
    assert doc["ruta_pdf"] == "documentos/1520/2027/ACT-CPR-1520-2027-0001.pdf"
    assert mundo.verificacion[doc["codigo_verificacion"]]["estado"] == "vigente"
    assert [v[0] for v in mundo.verificaciones] == [2, 1]  # cada firma verificada con el OTP del propio usuario


def test_memorandum_firma_solo_del_remitente_si_es_el_director(mundo):
    d = mundo.crear_y_enviar(DIRECTOR, "memorandum")
    assert [f["id_usuario"] for f in d["firmantes"]] == [1]
    assert d["folio_texto"] == "MEM-1520-2027-0001"
    r = svc.firmar(DIRECTOR, d["id"], "mineduc", "123456")
    assert r["estado"] == "firmado"


def test_firmante_extra_y_orden(mundo):
    d = svc.crear_borrador(JEFE, "acta_compromiso", mundo.acta_valida(), anio=2027)
    d = svc.enviar_a_firma(JEFE, d["id"], [3])
    assert [f["id_usuario"] for f in d["firmantes"]] == [2, 1, 3]
    assert svc.firmar(JEFE, d["id"], "mineduc", "123456")["estado"] == "en_firma"
    assert svc.firmar(MATRICULADOR, d["id"], "mineduc", "123456")["estado"] == "en_firma"
    assert svc.firmar(DIRECTOR, d["id"], "mineduc", "123456")["estado"] == "firmado"


def test_acuerdos_se_copian_al_cerrar(mundo):
    d = mundo.crear_y_enviar(DIRECTOR)
    mundo.firmar_todos(d["id"])
    assert len(mundo.acuerdos_) == 1
    assert svc.acuerdos_pendientes(JEFE)[0]["descripcion"] == "Citar a reunión"  # responsable 2
    assert svc.acuerdos_pendientes(MATRICULADOR) == []
    assert len(svc.acuerdos_pendientes(DIRECTOR)) == 1  # el Director/a ve los del colegio
    assert codigo_http(svc.marcar_cumplido, MATRICULADOR, 1) == 403
    assert svc.marcar_cumplido(JEFE, 1) == {"ok": True}
    assert svc.acuerdos_pendientes(JEFE) == []


def test_firma_incorrecta_es_422_nunca_401(mundo):
    d = mundo.crear_y_enviar(DIRECTOR, "memorandum")
    with pytest.raises(HTTPException) as e:
        svc.firmar(DIRECTOR, d["id"], "mineduc", "000000")
    assert e.value.status_code == 422
    assert mundo.docs[d["id"]]["estado"] == "en_firma"
    assert svc.firmar(DIRECTOR, d["id"], "mineduc", "123456")["estado"] == "firmado"  # puede reintentar


def test_ningun_error_del_flujo_usa_401(mundo):
    d = mundo.crear_y_enviar(JEFE)
    casos = [
        lambda: svc.firmar(usuario(4, "Visualizador_Colegio"), d["id"], "mineduc", "123456"),
        lambda: svc.firmar(MATRICULADOR, d["id"], "mineduc", "123456"),
        lambda: svc.firmar(DIRECTOR, d["id"], "mineduc", "xx"),
        lambda: svc.anular(JEFE, d["id"], "m"),
        lambda: svc.editar_borrador(JEFE, d["id"], {}),
    ]
    for caso in casos:
        with pytest.raises(HTTPException) as e:
            caso()
        assert e.value.status_code != 401


def test_firma_con_mineduc_caido_propaga_503_sin_cambiar_estado(mundo):
    mundo.firma_error = HTTPException(status_code=503, detail={"codigo": "MINEDUC_NO_DISPONIBLE", "respaldo_disponible": True})
    d = mundo.crear_y_enviar(DIRECTOR, "memorandum")
    assert codigo_http(svc.firmar, DIRECTOR, d["id"], "mineduc", "123456") == 503
    assert mundo.docs[d["id"]]["estado"] == "en_firma"


def test_firma_de_quien_no_es_firmante_es_409(mundo):
    d = mundo.crear_y_enviar(JEFE)
    assert codigo_http(svc.firmar, MATRICULADOR, d["id"], "mineduc", "123456") == 409
    assert mundo.verificaciones == []  # ni siquiera se consulto el OTP


def test_no_firma_dos_veces(mundo):
    d = mundo.crear_y_enviar(JEFE)
    svc.firmar(JEFE, d["id"], "mineduc", "123456")
    assert codigo_http(svc.firmar, JEFE, d["id"], "mineduc", "123456") == 409


def test_rechazo_con_motivo_obligatorio(mundo):
    d = mundo.crear_y_enviar(JEFE)
    assert codigo_http(svc.rechazar, DIRECTOR, d["id"], "  ") == 422
    r = svc.rechazar(DIRECTOR, d["id"], "Falta el acuerdo 2")
    assert r["estado"] == "rechazado" and r["motivo_rechazo"] == "Falta el acuerdo 2"
    assert codigo_http(svc.firmar, JEFE, d["id"], "mineduc", "123456") == 409  # ya no esta en firma
    assert codigo_http(svc.editar_borrador, JEFE, d["id"], mundo.acta_valida()) == 409  # un rechazado no se reabre


def test_rechazo_solo_de_un_firmante_pendiente(mundo):
    d = mundo.crear_y_enviar(JEFE)
    assert codigo_http(svc.rechazar, MATRICULADOR, d["id"], "no") == 409


def test_anulacion_solo_director_con_motivo(mundo):
    d = mundo.crear_y_enviar(JEFE)
    mundo.firmar_todos(d["id"])
    assert codigo_http(svc.anular, JEFE, d["id"], "motivo") == 403
    assert codigo_http(svc.anular, MATRICULADOR, d["id"], "motivo") == 403
    assert codigo_http(svc.anular, DIRECTOR, d["id"], "") == 422
    r = svc.anular(DIRECTOR, d["id"], "Error de fecha")
    assert r["estado"] == "anulado" and r["motivo_anulacion"] == "Error de fecha"
    assert mundo.verificacion[mundo.docs[d["id"]]["codigo_verificacion"]]["estado"] == "anulado"
    assert codigo_http(svc.anular, DIRECTOR, d["id"], "otra vez") == 409
    assert mundo.docs[d["id"]]["ruta_pdf"] in mundo.archivos  # conserva el PDF


def test_director_de_otro_colegio_no_anula(mundo):
    d = mundo.crear_y_enviar(JEFE)
    assert codigo_http(svc.anular, usuario(60, "Colegio", colegio=99), d["id"], "x") == 404


def test_se_puede_anular_un_borrador_y_uno_en_firma(mundo):
    # el borrador es privado del redactor: el Director/a no lo ve (404); el redactor Director si lo anula
    b = svc.crear_borrador(DIRECTOR, "memorandum", mundo.memo_valido(), anio=2027)
    assert svc.anular(DIRECTOR, b["id"], "Ya no corresponde")["estado"] == "anulado"
    e = mundo.crear_y_enviar(JEFE)
    assert svc.anular(DIRECTOR, e["id"], "Duplicado")["estado"] == "anulado"


def test_inmutable_tras_enviar_a_firma_y_tras_firmar(mundo):
    d = mundo.crear_y_enviar(JEFE)
    assert codigo_http(svc.editar_borrador, JEFE, d["id"], mundo.acta_valida()) == 409  # en_firma: contenido bloqueado
    assert codigo_http(svc.eliminar_borrador, JEFE, d["id"]) == 409
    mundo.firmar_todos(d["id"])
    antes = dict(mundo.docs[d["id"]])
    assert codigo_http(svc.editar_borrador, JEFE, d["id"], {**mundo.acta_valida(), "lugar": "Otro"}) == 409
    assert codigo_http(svc.eliminar_borrador, JEFE, d["id"]) == 409
    assert codigo_http(svc.retirar_de_firma, JEFE, d["id"]) == 409
    assert codigo_http(svc.enviar_a_firma, JEFE, d["id"]) == 409
    assert mundo.docs[d["id"]]["contenido"] == antes["contenido"] and mundo.docs[d["id"]]["huella_contenido"] == antes["huella_contenido"]


def test_si_el_contenido_cambia_despues_de_enviar_la_firma_se_rechaza(mundo):
    d = mundo.crear_y_enviar(DIRECTOR, "memorandum")
    mundo.docs[d["id"]]["contenido"]["cuerpo"] = "alterado fuera del servicio"
    assert codigo_http(svc.firmar, DIRECTOR, d["id"], "mineduc", "123456") == 409


def test_retirar_de_firma_solo_si_nadie_firmo_y_conserva_el_folio(mundo):
    d = mundo.crear_y_enviar(JEFE)
    folio = d["folio_texto"]
    r = svc.retirar_de_firma(JEFE, d["id"])
    assert r["estado"] == "borrador" and r["folio_texto"] == folio and r["firmantes"] == []
    editado = svc.editar_borrador(JEFE, d["id"], {**mundo.acta_valida(), "lugar": "Biblioteca"})
    assert editado["contenido"]["lugar"] == "Biblioteca"
    again = svc.enviar_a_firma(JEFE, d["id"])
    assert again["folio_texto"] == folio  # no consume otro folio: sin huecos
    assert again["huella_contenido"] == reglas.huella_contenido(editado["contenido"])
    svc.firmar(JEFE, d["id"], "mineduc", "123456")
    assert codigo_http(svc.retirar_de_firma, JEFE, d["id"]) == 409


def test_solo_el_redactor_envia_edita_elimina(mundo):
    b = svc.crear_borrador(JEFE, "acta_compromiso", mundo.acta_valida(), anio=2027)
    # otro funcionario no ve el borrador
    assert codigo_http(svc.enviar_a_firma, MATRICULADOR, b["id"]) == 404
    assert codigo_http(svc.editar_borrador, DIRECTOR, b["id"], {}) == 404
    assert svc.eliminar_borrador(JEFE, b["id"]) == {"ok": True}
    assert b["id"] not in mundo.docs


def test_enviar_a_firma_valida_campos_obligatorios(mundo):
    b = svc.crear_borrador(JEFE, "memorandum", {"materia": "x"}, anio=2027)  # borrador permisivo
    with pytest.raises(HTTPException) as e:
        svc.enviar_a_firma(JEFE, b["id"])
    assert e.value.status_code == 422 and "remitente" in e.value.detail
    assert mundo.docs[b["id"]]["estado"] == "borrador" and mundo.docs[b["id"]]["folio_texto"] is None


def test_enviar_a_firma_lista_a_quienes_no_tienen_run(mundo):
    mundo.perfiles_run.discard(2)
    b = svc.crear_borrador(JEFE, "acta_compromiso", mundo.acta_valida(), anio=2027)
    with pytest.raises(HTTPException) as e:
        svc.enviar_a_firma(JEFE, b["id"])
    assert e.value.status_code == 422
    assert e.value.detail["sin_run"] == ["Usuario 2"] and "Mi firma" in e.value.detail["mensaje"]
    assert mundo.docs[b["id"]]["folio_texto"] is None  # no se asigno folio


def test_firmante_extra_de_otro_colegio_o_sin_permiso_es_422(mundo):
    b = svc.crear_borrador(JEFE, "acta_compromiso", mundo.acta_valida(), anio=2027)
    assert codigo_http(svc.enviar_a_firma, JEFE, b["id"], [60]) == 422  # otro colegio
    assert codigo_http(svc.enviar_a_firma, JEFE, b["id"], [4]) == 422  # Visualizador_Colegio no firma


def test_adenda_solo_desde_firmado_y_cita_al_original(mundo):
    d = mundo.crear_y_enviar(JEFE)
    assert codigo_http(svc.crear_adenda, JEFE, d["id"], "corrige") == 409  # aun no firmado
    mundo.firmar_todos(d["id"])
    original = dict(mundo.docs[d["id"]])
    assert codigo_http(svc.crear_adenda, JEFE, d["id"], "  ") == 422
    a = svc.crear_adenda(JEFE, d["id"], "Se corrige la fecha", {**mundo.acta_valida(), "fecha": "2027-05-11"})
    assert a["es_adenda"] and a["estado"] == "borrador" and a["id_documento_origen"] == d["id"]
    assert a["contenido"]["adenda_motivo"] == "Se corrige la fecha"
    a = svc.enviar_a_firma(JEFE, a["id"])
    assert a["folio_texto"] == original["folio_texto"] + "-A1"
    mundo.firmar_todos(a["id"])
    assert mundo.docs[d["id"]]["contenido"] == original["contenido"]  # el original no cambia
    assert mundo.docs[d["id"]]["huella_pdf"] == original["huella_pdf"]
    assert mundo.docs[a["id"]]["estado"] == "firmado" and mundo.docs[a["id"]]["codigo_verificacion"] != original["codigo_verificacion"]
    # una segunda adenda toma -A2
    a2 = svc.crear_adenda(JEFE, d["id"], "Otra correccion")
    assert svc.enviar_a_firma(JEFE, a2["id"])["folio_texto"] == original["folio_texto"] + "-A2"


def test_adenda_no_consume_folio_de_tipo(mundo):
    d = mundo.crear_y_enviar(JEFE)
    mundo.firmar_todos(d["id"])
    a = svc.crear_adenda(JEFE, d["id"], "x")
    svc.enviar_a_firma(JEFE, a["id"])
    siguiente = mundo.crear_y_enviar(JEFE)
    assert siguiente["folio_texto"] == "ACT-CPR-1520-2027-0002"


def test_el_pdf_de_la_adenda_cita_folio_codigo_y_huella_del_original(mundo):
    pymupdf = pytest.importorskip("pymupdf")
    d = mundo.crear_y_enviar(JEFE)
    mundo.firmar_todos(d["id"])
    original = mundo.docs[d["id"]]
    a = svc.enviar_a_firma(JEFE, svc.crear_adenda(JEFE, d["id"], "Correccion de lugar")["id"])
    mundo.firmar_todos(a["id"])
    pdf = mundo.archivos[mundo.docs[a["id"]]["ruta_pdf"]]
    texto = "".join(p.get_text() for p in pymupdf.open(stream=pdf, filetype="pdf"))
    assert original["folio_texto"] in texto and original["codigo_verificacion"] in texto
    assert original["huella_contenido"][:20] in texto.replace("\n", "")
    assert "ADENDA" in texto


def test_adenda_de_otro_colegio_es_404(mundo):
    d = mundo.crear_y_enviar(JEFE)
    mundo.firmar_todos(d["id"])
    assert codigo_http(svc.crear_adenda, usuario(60, "Colegio", colegio=99), d["id"], "x") == 404


def test_visualizador_no_crea(mundo):
    assert codigo_http(svc.crear_borrador, usuario(4, "Visualizador_Colegio"), "memorandum", mundo.memo_valido()) == 403
    assert codigo_http(svc.crear_borrador, usuario(50, "UATP", colegio=None), "memorandum", mundo.memo_valido()) == 403
    assert codigo_http(svc.crear_borrador, JEFE, "tipo_inventado", {}) == 422


def test_pdf_de_vista_previa_antes_de_firmar(mundo):
    d = mundo.crear_y_enviar(JEFE)
    contenido, nombre = svc.descargar_pdf(JEFE, d["id"])
    assert contenido.startswith(b"%PDF") and nombre == "ACT-CPR-1520-2027-0001.pdf"
    pymupdf = pytest.importorskip("pymupdf")
    texto = "".join(p.get_text() for p in pymupdf.open(stream=contenido, filetype="pdf"))
    assert "VISTA PREVIA" in texto and "RGM-" not in texto


def test_pdf_firmado_trae_sello_codigo_y_firmantes(mundo):
    pymupdf = pytest.importorskip("pymupdf")
    d = mundo.crear_y_enviar(JEFE)
    mundo.firmar_todos(d["id"])
    contenido, _ = svc.descargar_pdf(JEFE, d["id"])
    doc_pdf = pymupdf.open(stream=contenido, filetype="pdf")
    texto = "".join(p.get_text() for p in doc_pdf)
    codigo = mundo.docs[d["id"]]["codigo_verificacion"]
    assert codigo in texto and "FIRMA ELECTR" in texto and "ACT-CPR-1520-2027-0001" in texto
    assert "Citar a reuni" in texto and "OTP Mineduc" in texto and "Ana P" in texto
    assert "VISTA PREVIA" not in texto


def test_descarga_detecta_pdf_alterado(mundo):
    d = mundo.crear_y_enviar(JEFE)
    mundo.firmar_todos(d["id"])
    mundo.archivos[mundo.docs[d["id"]]["ruta_pdf"]] = b"%PDF-alterado"
    assert codigo_http(svc.descargar_pdf, JEFE, d["id"]) == 500


def test_el_respaldo_totp_no_firma_documentos(mundo):
    d = mundo.crear_y_enviar(JEFE)
    assert codigo_http(svc.firmar, JEFE, d["id"], "totp_rgm", "123456") == 422  # 422, nunca 401
    assert mundo.docs[d["id"]]["estado"] == "en_firma"
    assert all(f["estado"] == "pendiente" for f in mundo.r_firmantes(d["id"]))