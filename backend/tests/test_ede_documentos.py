"""Documentos de respaldo incrustados en el EDE (funciones puras, sin BD ni Storage reales)."""
import base64
import datetime

import pytest

from ede_export import cli, documentos as D, lectura_rgm
from ede_export import constantes as K
from ede_export.construccion import construir_tablas
from ede_fixtures import apo as _apo, datos_local as _datos, lectura as _lectura, mat as _mat


def _doc(id_doc, tipo, id_est=1, contenido=b"%PDF-1.4 prueba", **kw):
    d = {"id_documento": id_doc, "id_matricula": id_est, "id_estudiante": id_est, "tipo": tipo, "ruta": f"x/{id_doc}.pdf",
         "fecha_documento": datetime.date(2026, 3, 1), "observacion": None, "fecha_carga": None}
    if contenido is not None:
        d["base64"] = base64.b64encode(contenido).decode()
    d.update(kw)
    return d


def _construir(mats, docs, apos=None, **kw):
    apos = apos or [_apo(100 + m["id_estudiante"]) for m in mats]
    return construir_tablas(_lectura(mats, apos, documentos=docs), _datos(), relleno=True, **kw)


def _estado(tablas, tipo, pid=None):
    return [s for s in tablas["PersonStatus"] if s["RefPersonStatusTypeId"] == tipo and (pid is None or s["PersonId"] == pid)]


def _contenido(tablas, id_doc):
    return next(d["fileScanBase64"] for d in tablas["Document"] if d["documentId"] == id_doc)


# ---------- cargar_contenidos ----------

def test_cargar_contenidos_codifica_base64_y_cuenta():
    docs = [_doc(1, "certificado_promocion", contenido=None), _doc(2, "otro", contenido=None),
            _doc(3, "convalidacion_estudios", contenido=None)]
    c = D.cargar_contenidos(docs, lambda ruta: (b"hola", "application/pdf", "a.pdf"))
    assert base64.b64decode(docs[0]["base64"]) == b"hola" and "base64" not in docs[1]
    assert c["documentos_descargados"] == 2 and c["documentos_sin_mapeo"] == 1


def test_cargar_contenidos_respeta_limite_vacio_y_errores_sin_filtrar_la_ruta():
    docs = [_doc(1, "resolucion", contenido=None), _doc(2, "resolucion", contenido=None), _doc(3, "resolucion", contenido=None),
            _doc(4, "resolucion", contenido=None, ruta=None)]
    respuestas = {"x/1.pdf": b"A" * 11, "x/2.pdf": b""}

    def obtener(ruta):
        if ruta == "x/3.pdf":
            raise FileNotFoundError("secreto/x/3.pdf")
        return respuestas[ruta]
    c = D.cargar_contenidos(docs, obtener, max_bytes=10)
    assert c["documentos_sobre_limite_de_tamano"] == 1 and c["documentos_vacios"] == 1
    assert c["documentos_descarga_fallida"] == 1 and c["documentos_sin_ruta"] == 1
    assert all("base64" not in d for d in docs)
    assert not any("secreto" in k for k in c)


def test_documentos_legacy_no_duplica_rutas_existentes():
    mats = [_mat(1, ruta_documento_traslado="a.pdf", ruta_documento_resolucion="b.pdf"), _mat(2)]
    legacy = D.documentos_legacy(mats, {"a.pdf"})
    assert [(d["tipo"], d["id_estudiante"]) for d in legacy] == [("resolucion", 1)]


# ---------- planificar ----------

def test_planificar_elige_un_documento_por_destino():
    docs = [_doc(1, "certificado_traslado"), _doc(2, "certificado_promocion"), _doc(3, "certificado_promocion"),
            _doc(4, "informe_ausencia"), _doc(5, "declaracion_baja", contenido=None)]
    elegidos, c = D.planificar(docs)
    assert elegidos[D.DESTINO_ALTA]["id_documento"] == 3  # promoción antes que traslado; el más reciente
    assert D.DESTINO_BAJA not in elegidos and c["documentos_sin_contenido"] == 1
    assert c["documentos_sobrantes_mismo_destino"] == 2


# ---------- construcción: fn2DA / fn28A-B / fn2CA / fn2CB ----------

def test_alta_cuelga_el_documento_del_estado_27():
    t, inf = _construir([_mat(1)], [_doc(7, "certificado_promocion", contenido=b"alta")])
    (s27,) = _estado(t, K.EST_MATRICULA_DEFINITIVA)
    assert base64.b64decode(_contenido(t, s27["fileScanBase64"])) == b"alta"
    assert inf["omitidos_por_motivo"]["documentos_incrustados"] == 1
    assert "Incident" not in t


def test_alta_no_se_incrusta_si_el_alumno_es_promovido():
    lect = _lectura([_mat(1)], [_apo(101)], documentos=[_doc(7, "certificado_promocion")])
    lect["con_previa"] = {1}
    t, inf = construir_tablas(lect, _datos(), relleno=True)
    assert "Document" not in t and _estado(t, K.EST_PROMOVIDO)[0]["fileScanBase64"] is None
    assert inf["omitidos_por_motivo"]["documento_alta_no_incrustado_sin_estado_destino"] == 1


def test_convalidacion_genera_estado_34_con_docnumber_y_descripcion():
    t, _ = _construir([_mat(1, run_ipe="100000001")],
                      [_doc(9, "convalidacion_estudios", observacion="  Res. 123 \n Mineduc ")])
    (s34,) = _estado(t, K.EST_CONVALIDACION_ESTUDIOS)
    assert s34["docNumber"] == 9 and s34["Description"] == "Res. 123 Mineduc" and s34["StatusValue"] == 1
    assert s34["fileScanBase64"] is not None


def test_convalidacion_sin_observacion_usa_texto_fijo_y_correlativo_si_es_legacy():
    t, _ = _construir([_mat(1)], [_doc(None, "convalidacion_estudios")])
    (s34,) = _estado(t, K.EST_CONVALIDACION_ESTUDIOS)
    assert s34["docNumber"] == 1 and s34["Description"] == "Convalidación de estudios"


def test_baja_documento_en_estado_30_e_incidente_del_apoderado_titular():
    m = _mat(1, estado="Retirada", fecha_retiro=datetime.date(2026, 6, 1), motivo_retiro="Cambio de ciudad")
    t, inf = _construir([m], [_doc(5, "declaracion_baja", contenido=b"baja", fecha_documento=datetime.date(2026, 6, 2))])
    (s30,) = _estado(t, K.EST_RETIRADO_DEFINITIVO)
    assert s30["Description"] == "Cambio de ciudad" and base64.b64decode(_contenido(t, s30["fileScanBase64"])) == b"baja"
    (inc,) = t["Incident"]
    (ip,) = t["IncidentPerson"]
    assert inc["RefIncidentBehaviorId"] == K.INCIDENTE_ENTREGA_DOCS_RETIRO and inc["IncidentDate"].startswith("2026-06-02")
    assert ip["IncidentId"] == inc["IncidentId"] and ip["RefIncidentPersonTypeId"] == K.INCIDENTE_PERSONA_APODERADO
    assert ip["fileScanBase64"] == s30["fileScanBase64"] and len(t["Document"]) == 1  # un solo Document compartido
    titular = next(r for r in t["PersonRelationship"] if r["RefPersonRelationshipId"] == K.REL_APODERADO)
    assert ip["PersonId"] == titular["PersonId"]
    assert inf["omitidos_por_motivo"]["documentos_incrustados"] == 1


def test_baja_sin_documento_no_inventa_incidente():
    m = _mat(1, estado="Retirada", fecha_retiro=datetime.date(2026, 6, 1))
    t, _ = _construir([m], [])
    assert "Incident" not in t and "Document" not in t
    assert _estado(t, K.EST_RETIRADO_DEFINITIVO)[0]["fileScanBase64"] is None


def test_baja_sin_apoderado_titular_cuelga_el_documento_pero_no_crea_incidente():
    m = _mat(1, estado="Retirada", fecha_retiro=datetime.date(2026, 6, 1), id_apoderado_principal=None)
    t, inf = _construir([m], [_doc(5, "declaracion_baja")], apos=[])
    assert "Incident" not in t and _estado(t, K.EST_RETIRADO_DEFINITIVO)[0]["fileScanBase64"] is not None
    assert inf["omitidos_por_motivo"]["documento_baja_sin_apoderado_titular_para_incidente"] == 1


def test_declaracion_de_baja_de_alumno_no_retirado_no_se_incrusta():
    t, inf = _construir([_mat(1)], [_doc(5, "declaracion_baja")])
    assert "Document" not in t
    assert inf["omitidos_por_motivo"]["documento_baja_no_incrustado_sin_estado_destino"] == 1


def test_resolucion_va_al_estado_de_excedente():
    m = _mat(1, es_excedente=True, numero_resolucion_excedente="456")
    t, _ = _construir([m], [_doc(6, "resolucion")])
    (s24,) = _estado(t, K.EST_EXCEDENTE_SIN_SUBV)
    assert s24["docNumber"] == 456 and s24["fileScanBase64"] is not None


def test_tipos_sin_contraparte_y_documentos_de_otro_alumno_no_se_incrustan():
    docs = [_doc(1, "informe_ausencia"), _doc(2, "otro"), _doc(3, "certificado_promocion", id_est=99)]
    t, _ = _construir([_mat(1)], docs)
    assert "Document" not in t


def test_sin_documentos_el_resultado_es_identico_al_anterior():
    m = [_mat(1), _mat(2)]
    t1, _ = _construir(m, [])
    t2, _ = construir_tablas(_lectura(m, [_apo(101), _apo(102)]), _datos(), relleno=True)
    assert t1 == t2 and not {"Document", "Incident", "IncidentPerson"} & set(t1)


def test_ids_de_document_unicos_y_referencias_validas():
    mats = [_mat(1), _mat(2, run_ipe="100000002")]
    docs = [_doc(1, "certificado_promocion", id_est=1), _doc(2, "convalidacion_estudios", id_est=2),
            _doc(3, "certificado_promocion", id_est=2)]
    t, _ = _construir(mats, docs)
    ids = [d["documentId"] for d in t["Document"]]
    assert len(ids) == len(set(ids)) == 3
    refs = {s["fileScanBase64"] for s in t["PersonStatus"] if s["fileScanBase64"] is not None}
    assert refs == set(ids)


# ---------- CLI ----------

def _cli_con_lectura(monkeypatch, tmp_path, extra, docs):
    class Conn:
        def close(self):
            pass
    llamadas = {}

    def leer(conn, rbd, anio, **kw):
        llamadas.update(kw)
        return _lectura([_mat(1)], [_apo(101)], documentos=docs)
    descargas = []
    monkeypatch.setattr(lectura_rgm, "abrir_conexion", lambda env_file=None: Conn())
    monkeypatch.setattr(lectura_rgm, "leer", leer)
    monkeypatch.setattr(cli, "_obtener_archivo", lambda ruta: descargas.append(ruta) or b"pdf")
    rc = cli.main(["--rbd", "1520", "--anio", "2026", "--salida", str(tmp_path), "--relleno-validador", *extra])
    return rc, llamadas, descargas


def test_cli_incrusta_documentos_por_defecto(monkeypatch, tmp_path, capsys):
    rc, kw, descargas = _cli_con_lectura(monkeypatch, tmp_path, [], [_doc(1, "certificado_promocion", contenido=None)])
    assert rc == 0 and kw["incluir_documentos"] is True and descargas == ["x/1.pdf"]
    assert (tmp_path / "Document.csv").exists()
    salida = capsys.readouterr().out
    assert "documentos_descargados=1" in salida and "x/1.pdf" not in salida


def test_cli_sin_documentos_no_descarga_ni_escribe_document(monkeypatch, tmp_path):
    rc, kw, descargas = _cli_con_lectura(monkeypatch, tmp_path, ["--sin-documentos"],
                                         [_doc(1, "certificado_promocion", contenido=None)])
    assert rc == 0 and kw["incluir_documentos"] is False and descargas == []
    assert not (tmp_path / "Document.csv").exists()


def test_lectura_rgm_solo_select_con_la_consulta_de_documentos():
    """La consulta de documentos debe pasar la guarda de solo lectura."""
    sql = ("SELECT d.id_documento, d.id_matricula, m.id_estudiante, d.tipo, d.ruta, d.fecha_documento, d.observacion, "
           "d.fecha_carga FROM matriculas.documento_matricula d JOIN matriculas.matricula m ON m.id_matricula = d.id_matricula "
           "WHERE d.id_matricula = ANY(%s) AND COALESCE(d.anulado, false) = false ORDER BY d.id_documento")

    class Cur:
        description = [("a",)]

        def execute(self, s, p=None):
            self.s = s

        def fetchall(self):
            return []
    assert lectura_rgm.ejecutar_select(Cur(), sql, ([1],)) == []


# ---------- documento de tutor (sin destino en el validador) ----------
def test_documento_tutor_se_cuenta_como_sin_destino():
    ms = [_mat(1), _mat(2)]
    apos = {ms[0]['id_apoderado_principal']: {'ruta_documento_tutor': 'x/t.pdf'}, ms[1]['id_apoderado_principal']: {'ruta_documento_tutor': None}}
    assert D.contar_tutor_sin_destino(ms, apos) == 1


def test_construir_informa_tutor_sin_destino_y_no_lo_incrusta():
    m = _mat(1)
    t = construir_tablas(_lectura([m], [_apo(m['id_apoderado_principal'], ruta_documento_tutor='x/t.pdf')], documentos=[]), _datos(), relleno=True)
    assert 'Document' not in t or not t['Document']

