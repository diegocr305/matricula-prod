"""Texto enriquecido (editor Tiptap) de actas y memorandum: sanitizador, compatibilidad con texto plano y PDF (steering 25)."""
import pymupdf
import pytest

import reglas_documental as reglas
from produccion.generar_muestras_documentos import CONTENIDO_RICO, _base, _firmantes
from services import texto_rico
from services.pdf_documento_service import generar_pdf_documento


def S(x):
    return texto_rico.sanitizar_html(x)


def test_rechaza_script_y_su_contenido():
    out = S("<p>hola</p><script>alert(1)</script><style>p{color:red}</style>")
    assert out == "<p>hola</p>"


@pytest.mark.parametrize("html", [
    '<p onclick="x()">a</p>', '<p onmouseover=alert(1)>a</p>', '<strong onload="x">a</strong>',
    '<a href="https://a.cl" onclick="x()">a</a>', '<p style="color:red" class="c" id="i" data-x="1">a</p>',
])
def test_quita_atributos_no_permitidos(html):
    out = S(html).lower()
    for malo in ("onclick", "onmouseover", "onload", "style", "class=", "id=", "data-"):
        assert malo not in out


@pytest.mark.parametrize("href", ["javascript:alert(1)", " JaVaScRiPt:alert(1)", "java\tscript:alert(1)", "data:text/html;base64,AAA",
                                  "vbscript:x", "//evil.com", "/ruta"])
def test_enlaces_peligrosos_pierden_el_href(href):
    out = S(f'<a href="{href}">texto</a>')
    assert "href" not in out and "texto" in out


def test_enlace_http_se_conserva_con_rel():
    out = S('<a href="https://www.mineduc.cl/x?a=1&b=2" target="_blank">ok</a>')
    assert 'href="https://www.mineduc.cl/x?a=1&amp;b=2"' in out and "noopener" in out and "target" not in out


def test_sin_imagenes_ni_iframes():
    out = S('<p>a</p><img src="https://evil.com/p.png" onerror="x()"><iframe src="https://e.com"></iframe><svg onload="x"><circle/></svg>')
    assert out == "<p>a</p>"
    assert "img" not in S('<img src="data:image/png;base64,AAAA">')


def test_alias_y_formato_permitido():
    assert S("<b>a</b><i>b</i><h1>t</h1>") == "<strong>a</strong><em>b</em><h2>t</h2>"
    tabla = "<table><tbody><tr><th><p>A</p></th><td><p>B</p></td></tr></tbody></table>"
    assert S(tabla) == tabla
    assert S("<ul><li><p>x</p></li></ul><ol><li>y</li></ol><u>u</u>") == "<ul><li><p>x</p></li></ul><ol><li>y</li></ol><u>u</u>"


def test_idempotente():
    sucio = '<p>a &amp; b <script>x</script><b>n<i>c</b></i><a href="javascript:x">l</a><td>suelto'
    una = S(sucio)
    assert S(una) == una


def test_texto_con_menor_que_se_escapa():
    assert S("<p>1 &lt; 2 &amp; 3</p>") == "<p>1 &lt; 2 &amp; 3</p>"


def test_sanitizar_contenido_campos_ricos():
    c = {"formato_texto": "html", "cuerpo": "<p>x</p><script>y</script>", "observaciones": '<p onclick="a">o</p>',
         "temas": [{"titulo": "T", "desarrollo": "<img src=x onerror=a><p>d</p>"}, "tema plano"]}
    r = texto_rico.sanitizar_contenido(c)
    assert r["cuerpo"] == "<p>x</p>" and r["observaciones"] == "<p>o</p>"
    assert r["temas"][0]["desarrollo"] == "<p>d</p>" and r["temas"][1] == "tema plano"
    assert c["cuerpo"].endswith("</script>")  # no muta la entrada


def test_compatibilidad_texto_plano_sin_marca():
    plano = {"cuerpo": "Linea <b>1</b>\nLinea 2 & mas", "materia": "m"}
    assert texto_rico.sanitizar_contenido(plano) is plano
    assert reglas.validar_contenido("memorandum", {**plano, "remitente": "r", "destinatarios": ["a"]}) == []
    h1 = reglas.huella_contenido(plano)
    assert h1 == reglas.huella_contenido(texto_rico.sanitizar_contenido(plano))


def test_marca_desconocida_se_elimina_y_se_rechaza_en_validacion():
    assert reglas.validar_contenido("memorandum", {"formato_texto": "markdown"}, estricto=False)
    assert "formato_texto" not in texto_rico.sanitizar_contenido({"formato_texto": "markdown", "cuerpo": "x"})


def test_cuerpo_html_vacio_no_cuenta_como_texto():
    base = {"remitente": "r", "destinatarios": ["a"], "materia": "m", "formato_texto": "html"}
    assert reglas.validar_contenido("memorandum", {**base, "cuerpo": "<p></p><p><br></p>"})
    assert reglas.validar_contenido("memorandum", {**base, "cuerpo": "<p>hola</p>"}) == []


def test_limite_de_largo_html():
    c = {"formato_texto": "html", "cuerpo": "<p>" + "a" * (texto_rico.MAX_HTML + 1) + "</p>"}
    assert reglas.validar_contenido("memorandum", c, estricto=False)


def test_plano_a_html():
    assert texto_rico.a_html_desde_plano("a <b>\nb\n\nc") == "<p>a &lt;b&gt;<br>b</p><p>c</p>"


def _texto_pdf(pdf: bytes) -> str:
    d = pymupdf.open(stream=pdf, filetype="pdf")
    return "\n".join(p.get_text() for p in d)


def test_pdf_formato_rico_y_sello():
    doc = _base("acta_consejo_profesores", CONTENIDO_RICO, "ACT-CPR-1520-2027-0002")
    pdf = generar_pdf_documento(doc, _firmantes(), codigo="RGM-3H8P-1WN5-ZC6T")
    d = pymupdf.open(stream=pdf, filetype="pdf")
    texto = _texto_pdf(pdf)
    for esperado in ("avance por asignatura", "Resumen por curso", "Primer contacto por tel", "1° Medio B", "Responsables", "RBD 1520"):
        assert esperado in texto
    assert "alert(1)" not in texto and "<strong>" not in texto and "<p>" not in texto
    fuentes = {f[3] for p in d for f in p.get_fonts(full=True)}
    assert any("Bold" in f for f in fuentes) and any("Oblique" in f or "Italic" in f for f in fuentes)
    # sello 600 px, QR y firma electronica simple
    assert any(img for p in d for img in p.get_images(full=True))
    assert "FIRMA ELECTRÓNICA SIMPLE" in texto and "RGM-3H8P-1WN5-ZC6T" in texto


def test_pdf_texto_plano_antiguo_sigue_igual():
    doc = _base("memorandum", {"remitente": "r", "materia": "m", "cuerpo": "Hola <b>no negrita</b>\nsegunda linea",
                               "destinatarios": ["a"], "copias": []}, "MEM-1520-2027-0001")
    texto = _texto_pdf(generar_pdf_documento(doc, _firmantes()[:1], codigo="RGM-3H8P-1WN5-ZC6T"))
    assert "<b>no negrita</b>" in texto and "segunda linea" in texto


def test_pdf_html_malicioso_no_llega_al_pdf():
    c = {"formato_texto": "html", "remitente": "r", "materia": "m", "destinatarios": ["a"], "copias": [],
         "cuerpo": '<p>ok</p><img src="https://evil.com/x.png"><a href="javascript:alert(1)">pulse</a><script>alert(2)</script>'}
    pdf = generar_pdf_documento(_base("memorandum", c, "MEM-1520-2027-0003"), _firmantes()[:1], codigo="RGM-3H8P-1WN5-ZC6T")
    assert b"javascript" not in pdf and b"evil.com" not in pdf
    assert "pulse" in _texto_pdf(pdf)