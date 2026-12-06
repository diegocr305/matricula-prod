/** Texto enriquecido de actas y memorándum (steering 25). El servidor ya sanitiza; esto es una segunda barrera al mostrar. */
const PERMITIDAS = new Set(['P', 'BR', 'STRONG', 'EM', 'U', 'H2', 'H3', 'UL', 'OL', 'LI', 'BLOCKQUOTE', 'TABLE', 'THEAD', 'TBODY', 'TR', 'TH', 'TD', 'A']);
const DESCARTAR = new Set(['SCRIPT', 'STYLE', 'IFRAME', 'OBJECT', 'EMBED', 'SVG', 'MATH', 'NOSCRIPT', 'TEMPLATE', 'TEXTAREA', 'TITLE', 'HEAD', 'IMG']);
const ALIAS: Record<string, string> = { B: 'STRONG', I: 'EM', H1: 'H2', H4: 'H3', H5: 'H3', H6: 'H3', DIV: 'P' };

const hrefSeguro = (v: string | null): string | null => {
  const limpio = (v ?? '').replace(/[\u0000-\u0020\u007f-\u009f\u200b-\u200f\u2028-\u202e\ufeff]+/g, '');
  return /^(https?:\/\/|mailto:)/i.test(limpio) ? limpio : null;
};

function limpiarNodo(origen: Node, destino: Node, doc: Document) {
  origen.childNodes.forEach((n) => {
    if (n.nodeType === Node.TEXT_NODE) { destino.appendChild(doc.createTextNode(n.textContent ?? '')); return; }
    if (n.nodeType !== Node.ELEMENT_NODE) return;
    const el = n as Element;
    const etiqueta = ALIAS[el.tagName] ?? el.tagName;
    if (DESCARTAR.has(el.tagName)) return;
    if (!PERMITIDAS.has(etiqueta)) { limpiarNodo(el, destino, doc); return; }
    const nuevo = doc.createElement(etiqueta.toLowerCase());
    if (etiqueta === 'A') {
      const href = hrefSeguro(el.getAttribute('href'));
      if (!href) { limpiarNodo(el, destino, doc); return; }
      nuevo.setAttribute('href', href);
      nuevo.setAttribute('rel', 'noopener noreferrer nofollow');
    }
    if (etiqueta !== 'BR') limpiarNodo(el, nuevo, doc);
    destino.appendChild(nuevo);
  });
}

/** HTML limpio con la misma lista blanca del servidor (sin atributos salvo a[href]). */
export function limpiarHtml(html: string): string {
  const entrada = new DOMParser().parseFromString(html ?? '', 'text/html');
  const salida = document.implementation.createHTMLDocument('');
  const raiz = salida.createElement('div');
  limpiarNodo(entrada.body, raiz, salida);
  return raiz.innerHTML;
}

const escapar = (t: string) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/** Texto plano (formato antiguo) a HTML: un párrafo por bloque, saltos simples como <br>. */
export function planoAHtml(texto: string | null | undefined): string {
  const t = (texto ?? '').trim();
  if (!t) return '';
  return t.split(/\n\s*\n/).map((b) => `<p>${escapar(b.trim()).replace(/\n/g, '<br>')}</p>`).join('');
}

/** ¿El HTML no tiene texto visible ni tablas? Tiptap vacío entrega <p></p>. */
export function htmlVacio(html: string): boolean {
  if (/<table/i.test(html)) return false;
  return new DOMParser().parseFromString(html ?? '', 'text/html').body.textContent?.trim() === '';
}

/** Valor para guardar: '' si el editor quedó vacío. */
export const htmlParaGuardar = (html: string): string => (htmlVacio(html) ? '' : limpiarHtml(html));