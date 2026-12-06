"""Texto enriquecido de actas y memorandum (editor Tiptap): sanitizador de HTML y arbol para el PDF. Sin BD ni red.

El editor del navegador guarda HTML dentro del `contenido` JSONB. El servidor NO confia en ese HTML: lo reescribe
con una lista blanca de etiquetas y atributos antes de guardar, antes de devolverlo y antes de generar el PDF.
Compatibilidad: un documento sin la marca `formato_texto = "html"` es texto plano (como se guardaba antes) y no se toca.

Lista blanca
  etiquetas: p, br, strong, em, u, h2, h3, ul, ol, li, blockquote, table, thead, tbody, tr, th, td, a
  alias:     b -> strong, i -> em, h1 -> h2, h4..h6 -> h3, div -> p
  atributos: solo a[href] con esquema http, https o mailto (rel fijo). Ningun style, class, id, on*, src ni data-*.
  se descartan con su contenido: script, style, iframe, object, embed, svg, math, noscript, template, textarea, title, head.
  img y el resto de etiquetas desconocidas se eliminan (el texto interno se conserva salvo en las anteriores).
La salida es idempotente: sanitizar(sanitizar(x)) == sanitizar(x), requisito para que la huella del contenido no cambie.
"""
import re
from html import escape, unescape
from html.parser import HTMLParser
from typing import Optional

FORMATO_HTML = "html"
CLAVE_FORMATO = "formato_texto"
MAX_HTML = 20000          # largo maximo de un campo enriquecido (ya sanitizado), mayor que MAX_TEXTO del texto plano
MAX_PROFUNDIDAD = 12
MAX_ENTRADA = 200000      # se rechaza antes de parsear algo absurdo

_ALIAS = {"b": "strong", "i": "em", "h1": "h2", "h4": "h3", "h5": "h3", "h6": "h3", "div": "p"}
_PERMITIDAS = {"p", "br", "strong", "em", "u", "h2", "h3", "ul", "ol", "li", "blockquote",
               "table", "thead", "tbody", "tr", "th", "td", "a"}
_VACIAS = {"br"}
_DESCARTAR_CON_CONTENIDO = {"script", "style", "iframe", "object", "embed", "svg", "math", "noscript", "template",
                            "textarea", "title", "head", "frame", "frameset", "applet"}
_ESQUEMAS = ("http://", "https://", "mailto:")
_RE_CONTROL = re.compile(r"[\x00-\x20\x7f-\x9f\u200b-\u200f\u2028-\u202e\ufeff]+")

# Campos enriquecidos del contenido: (clave de primer nivel, es_lista_de_dicts_con_subclave)
CAMPOS_RICOS = ("cuerpo", "observaciones")
SUBCAMPO_TEMAS = "desarrollo"


def _href_seguro(valor: str) -> Optional[str]:
    limpio = _RE_CONTROL.sub("", unescape(valor or ""))
    if not limpio.lower().startswith(_ESQUEMAS) or len(limpio) > 500:
        return None
    return limpio


class _Sanitizador(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.salida = []
        self.abiertas = []          # pila de etiquetas permitidas abiertas
        self.omitiendo = 0          # profundidad dentro de una etiqueta descartada con contenido
        self.pila_omitir = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if self.omitiendo:
            if tag in _DESCARTAR_CON_CONTENIDO and tag not in _VACIAS:
                self.pila_omitir.append(tag)
                self.omitiendo += 1
            return
        if tag in _DESCARTAR_CON_CONTENIDO:
            self.pila_omitir.append(tag)
            self.omitiendo = 1
            return
        tag = _ALIAS.get(tag, tag)
        if tag not in _PERMITIDAS:
            return
        if tag in _VACIAS:
            self.salida.append(f"<{tag}>")
            return
        if len(self.abiertas) >= MAX_PROFUNDIDAD:
            return
        if tag == "a":
            href = None
            for nombre, valor in attrs:
                if (nombre or "").lower() == "href":
                    href = _href_seguro(valor)
            if href is None:
                # enlace sin destino valido: se descarta la etiqueta y queda el texto
                self.abiertas.append("a:x")
                return
            self.abiertas.append("a")
            self.salida.append(f'<a href="{escape(href, quote=True)}" rel="noopener noreferrer nofollow">')
            return
        self.abiertas.append(tag)
        self.salida.append(f"<{tag}>")

    def handle_startendtag(self, tag, attrs):
        tag = _ALIAS.get(tag.lower(), tag.lower())
        if tag in _VACIAS and not self.omitiendo:
            self.salida.append(f"<{tag}>")
        # el resto de etiquetas autocerradas (img, etc.) se descarta

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.omitiendo:
            if tag in _DESCARTAR_CON_CONTENIDO and self.pila_omitir and self.pila_omitir[-1] == tag:
                self.pila_omitir.pop()
                self.omitiendo -= 1
            return
        tag = _ALIAS.get(tag, tag)
        if tag in _VACIAS or tag not in _PERMITIDAS:
            return
        buscado = tag
        for i in range(len(self.abiertas) - 1, -1, -1):
            if self.abiertas[i].split(":")[0] == buscado:
                while len(self.abiertas) > i:
                    cerrada = self.abiertas.pop()
                    if cerrada != "a:x":
                        self.salida.append(f"</{cerrada}>")
                return

    def handle_data(self, data):
        if not self.omitiendo and data:
            self.salida.append(escape(data, quote=False))

    def handle_comment(self, data):
        pass

    def handle_decl(self, decl):
        pass

    def handle_pi(self, data):
        pass

    def unknown_decl(self, data):
        pass

    def cerrar_todo(self) -> str:
        while self.abiertas:
            cerrada = self.abiertas.pop()
            if cerrada != "a:x":
                self.salida.append(f"</{cerrada}>")
        return "".join(self.salida)


def sanitizar_html(valor) -> str:
    """HTML reescrito con la lista blanca. Un valor que no es texto devuelve cadena vacia."""
    if not isinstance(valor, str) or not valor:
        return ""
    if len(valor) > MAX_ENTRADA:
        raise ValueError("Texto demasiado largo.")
    p = _Sanitizador()
    p.feed(valor)
    p.close()
    return p.cerrar_todo()


def texto_plano(html) -> str:
    """Texto visible de un HTML (sin etiquetas), para validar que no esta vacio."""
    if not isinstance(html, str):
        return ""
    limpio = sanitizar_html(html)
    sin = re.sub(r"<br>|</p>|</li>|</h2>|</h3>|</tr>", "\n", limpio)
    sin = re.sub(r"<[^>]+>", "", sin)
    return unescape(sin).strip()


def a_html_desde_plano(texto) -> str:
    """Texto plano (formato antiguo) a HTML: un parrafo por linea en blanco, saltos simples como <br>."""
    if not isinstance(texto, str) or not texto.strip():
        return ""
    bloques = re.split(r"\n\s*\n", texto.strip())
    return "".join("<p>" + escape(b.strip(), quote=False).replace("\n", "<br>") + "</p>" for b in bloques)


def es_html(contenido) -> bool:
    return isinstance(contenido, dict) and contenido.get(CLAVE_FORMATO) == FORMATO_HTML


def sanitizar_contenido(contenido):
    """Copia del contenido con los campos enriquecidos sanitizados. Sin la marca `formato_texto=html` devuelve el
    mismo objeto (texto plano antiguo). Un valor distinto de la marca se elimina (queda texto plano)."""
    if not isinstance(contenido, dict):
        return contenido
    if CLAVE_FORMATO in contenido and contenido[CLAVE_FORMATO] != FORMATO_HTML:
        contenido = {k: v for k, v in contenido.items() if k != CLAVE_FORMATO}
    if not es_html(contenido):
        return contenido
    c = dict(contenido)
    for clave in CAMPOS_RICOS:
        if isinstance(c.get(clave), str):
            c[clave] = sanitizar_html(c[clave])
    temas = c.get("temas")
    if isinstance(temas, list):
        nuevos = []
        for t in temas:
            if isinstance(t, dict) and isinstance(t.get(SUBCAMPO_TEMAS), str):
                t = {**t, SUBCAMPO_TEMAS: sanitizar_html(t[SUBCAMPO_TEMAS])}
            nuevos.append(t)
        c["temas"] = nuevos
    return c


def errores_largo(contenido) -> list:
    """Errores de largo de los campos enriquecidos (el limite del texto plano sigue en reglas_documental)."""
    errores = []
    if not es_html(contenido):
        return errores
    for clave in CAMPOS_RICOS:
        v = contenido.get(clave)
        if isinstance(v, str) and len(v) > MAX_ENTRADA:
            errores.append(f"El campo '{clave}' es demasiado largo.")
    for t in contenido.get("temas") or []:
        if isinstance(t, dict) and isinstance(t.get(SUBCAMPO_TEMAS), str) and len(t[SUBCAMPO_TEMAS]) > MAX_ENTRADA:
            errores.append("El desarrollo de un tema es demasiado largo.")
    return errores


def errores_largo_sanitizado(contenido) -> list:
    """Con el HTML ya sanitizado: ningun campo enriquecido excede MAX_HTML."""
    errores = []
    if not es_html(contenido):
        return errores
    for clave in CAMPOS_RICOS:
        v = contenido.get(clave)
        if isinstance(v, str) and len(v) > MAX_HTML:
            errores.append(f"El campo '{clave}' excede {MAX_HTML} caracteres de formato.")
    for t in contenido.get("temas") or []:
        if isinstance(t, dict) and isinstance(t.get(SUBCAMPO_TEMAS), str) and len(t[SUBCAMPO_TEMAS]) > MAX_HTML:
            errores.append(f"El desarrollo de un tema excede {MAX_HTML} caracteres de formato.")
    return errores


# --------------------------------------------------------------------------- arbol para el PDF
class Nodo:
    __slots__ = ("tag", "href", "hijos", "texto")

    def __init__(self, tag, href=None, texto=None):
        self.tag, self.href, self.texto, self.hijos = tag, href, texto, []


class _Arbol(HTMLParser):
    """Arma un arbol desde HTML YA sanitizado (se sanitiza antes de llamar)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.raiz = Nodo("raiz")
        self.pila = [self.raiz]

    def handle_starttag(self, tag, attrs):
        n = Nodo(tag, href=dict(attrs).get("href") if tag == "a" else None)
        self.pila[-1].hijos.append(n)
        if tag not in _VACIAS:
            self.pila.append(n)

    def handle_endtag(self, tag):
        for i in range(len(self.pila) - 1, 0, -1):
            if self.pila[i].tag == tag:
                del self.pila[i:]
                return

    def handle_data(self, data):
        if data:
            self.pila[-1].hijos.append(Nodo("#texto", texto=data))


def parsear(html) -> Nodo:
    """Arbol del HTML sanitizado."""
    a = _Arbol()
    a.feed(sanitizar_html(html))
    a.close()
    return a.raiz
