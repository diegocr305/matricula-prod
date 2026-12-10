"""PDF de la ficha del estudiante y de la ficha en blanco. Estilo institucional (services/pdf_institucional.py).
No toca la BD ni la red. NO incluye datos de salud, restricciones de personas ni encuestas de retiro: la funcion solo
dibuja las claves documentadas abajo, de modo que cualquier otra clave que llegue en `datos` se ignora.
Claves: anio, colegio, rbd, emitido, usuario, estudiante{...}, titular, suplente, padre, madre, matricula{...}, autorizaciones{...}."""
import io

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from services import pdf_institucional as inst
from services.pdf_ficha_firma_manual import SECCIONES

MARGEN = 50
PIE_Y = 38
LIMITE_Y = 62          # bajo esta altura se pasa a una pagina nueva
ALTO_CAMPO = 26
ETIQUETAS_SI_NO = {True: 0, False: 1}   # indice de la opcion marcada en SECCIONES 2 a 4 (Acepto / Autorizo = 0)
INDICE_RELIGION = {"catolica": 0, "evangelica": 1, "otra": 2, "no_opta": 3}
FIRMA_METODO = {"manual_papel": "Firma manual (papel)", "clave_unica_simple": "Clave Única (SIMPLE)"}


class _Hoja:
    def __init__(self, titulo: str, datos: dict, blanco: bool):
        self.buffer = io.BytesIO()
        self.c = canvas.Canvas(self.buffer, pagesize=letter)
        self.ancho, self.alto = letter
        self.datos, self.blanco, self.titulo = datos, blanco, titulo
        self.pagina = 0
        self.y = 0.0
        self._nueva_pagina()

    # ---- paginas
    def _nueva_pagina(self):
        if self.pagina:
            self._pie()
            self.c.showPage()
        self.pagina += 1
        inst.dibujar_encabezado(self.c, self.ancho, self.alto)
        y = self.alto - 105
        c = self.c
        c.setFont("Helvetica-Bold", 13)
        c.setFillColorRGB(*inst.AZUL)
        c.drawCentredString(self.ancho / 2, y, self.titulo)
        y -= 15
        colegio = str(self.datos.get("colegio") or "").split("(")[0].strip().upper()
        c.setFont("Helvetica-Bold", 9.5)
        c.drawCentredString(self.ancho / 2, y, inst.con_rbd(colegio, self.datos.get("rbd")) if colegio else
                            "ESTABLECIMIENTO: ______________________________  RBD: ________")
        y -= 12
        c.setFont("Helvetica", 8)
        c.setFillColorRGB(0.3, 0.3, 0.3)
        c.drawCentredString(self.ancho / 2, y, f"Año escolar {self.datos.get('anio', '')}")
        y -= 10
        c.setStrokeColorRGB(*inst.CELESTE)
        c.setLineWidth(0.8)
        c.line(MARGEN, y, self.ancho - MARGEN, y)
        self.y = y - 14

    def _pie(self):
        c = self.c
        c.setFont("Helvetica", 6.5)
        c.setFillColorRGB(0.3, 0.3, 0.3)
        c.drawCentredString(self.ancho / 2, PIE_Y + 9,
                            "Ficha emitida por el Registro General de Matrícula (RGM) del SLEP Valparaíso.")
        usuario = f" por {self.datos['usuario']}" if self.datos.get("usuario") else ""
        c.drawCentredString(self.ancho / 2, PIE_Y,
                            f"Impresa el {self.datos.get('emitido', '')}{usuario}. Página {self.pagina}.")

    def espacio(self, alto: float):
        if self.y - alto < LIMITE_Y:
            self._nueva_pagina()

    # ---- elementos
    def seccion(self, texto: str):
        self.espacio(ALTO_CAMPO + 24)
        c = self.c
        c.setFont("Helvetica-Bold", 10)
        c.setFillColorRGB(*inst.AZUL)
        c.drawString(MARGEN, self.y, texto.upper())
        self.y -= 4
        c.setStrokeColorRGB(*inst.CELESTE)
        c.setLineWidth(0.5)
        c.line(MARGEN, self.y, self.ancho - MARGEN, self.y)
        self.y -= 12

    def fila(self, campos: list):
        """campos: [(etiqueta, valor, peso)]. Cada campo lleva la etiqueta pequena y el valor sobre una linea para completar."""
        self.espacio(ALTO_CAMPO)
        c = self.c
        total = sum(c[2] for c in campos)
        util = self.ancho - 2 * MARGEN - 10 * (len(campos) - 1)
        x = MARGEN
        for campo in campos:
            etiqueta, valor, peso = campo[:3]
            fijo = len(campo) > 3 and campo[3]
            w = util * peso / total
            c.setFont("Helvetica", 6.8)
            c.setFillColorRGB(0.35, 0.35, 0.35)
            c.drawString(x, self.y, etiqueta)
            c.setStrokeColorRGB(0.45, 0.45, 0.45)
            c.setLineWidth(0.5)
            c.line(x, self.y - 14, x + w, self.y - 14)
            texto = "" if (self.blanco and not fijo) else str(valor or "")
            if texto:
                c.setFont("Helvetica", 9)
                c.setFillColorRGB(0, 0, 0)
                while c.stringWidth(texto, "Helvetica", 9) > w - 2 and len(texto) > 4:
                    texto = texto[:-2]
                c.drawString(x + 1, self.y - 11, texto)
            x += w + 10
        self.y -= ALTO_CAMPO

    def nota(self, texto: str):
        self.espacio(24)
        self.y = inst.dibujar_parrafo(self.c, texto, MARGEN, self.y + 4, self.ancho - 2 * MARGEN,
                                      inst.estilo("nota", tam=8, color=(0.3, 0.3, 0.3))) - 6

    def casilla(self, x: float, marcada: bool):
        c = self.c
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(0.9)
        c.rect(x, self.y - 2, 10, 10)
        if marcada:
            c.setFont("Helvetica-Bold", 10)
            c.setFillColorRGB(0, 0, 0)
            c.drawString(x + 1.8, self.y - 0.5, "X")

    def autorizacion(self, titulo: str, texto: str, opciones: list, marcada):
        self.espacio(66)
        c = self.c
        c.setFont("Helvetica-Bold", 9)
        c.setFillColorRGB(*inst.AZUL)
        c.drawString(MARGEN, self.y, titulo)
        self.y -= 3
        self.y = inst.dibujar_parrafo(c, texto, MARGEN, self.y, self.ancho - 2 * MARGEN, inst.estilo("aut", tam=8)) - 7
        x = MARGEN + 6
        for i, opcion in enumerate(opciones):
            w = c.stringWidth(opcion, "Helvetica", 9)
            if x + 16 + w > self.ancho - MARGEN:
                x = MARGEN + 6
                self.y -= 15
            self.casilla(x, (not self.blanco) and marcada == i)
            c.setFont("Helvetica", 9)
            c.setFillColorRGB(0, 0, 0)
            c.drawString(x + 15, self.y, opcion)
            x += 15 + w + 22
        self.y -= 18

    def firmas(self):
        self.espacio(70)
        c = self.c
        self.y -= 16
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(0.8)
        c.line(MARGEN, self.y, MARGEN + 200, self.y)
        c.line(self.ancho - MARGEN - 200, self.y, self.ancho - MARGEN, self.y)
        c.setFont("Helvetica", 8.5)
        c.setFillColorRGB(0, 0, 0)
        c.drawString(MARGEN, self.y - 11, "Firma del apoderado/a o del estudiante")
        c.drawString(self.ancho - MARGEN - 200, self.y - 11, "Nombre y firma del funcionario/a")
        self.y -= 30

    def terminar(self) -> io.BytesIO:
        self._pie()
        self.c.showPage()
        self.c.save()
        self.buffer.seek(0)
        return self.buffer


def _persona(h: _Hoja, titulo: str, p, parentesco: bool = True):
    p = p or {}
    h.seccion(titulo)
    h.fila([("Nombre completo", p.get("nombre"), 3), ("RUN / documento", p.get("rut"), 1.4)]
           + ([("Parentesco", p.get("parentesco"), 1.2)] if parentesco else []))
    h.fila([("Teléfono", p.get("telefono"), 1), ("Correo electrónico", p.get("correo"), 1.6)])
    h.fila([("Domicilio", p.get("domicilio"), 1)])


def _dibujar(h: _Hoja):
    d = h.datos
    e = d.get("estudiante") or {}
    h.seccion("Datos del estudiante")
    h.fila([("Nombres", e.get("nombres"), 1), ("Apellidos", e.get("apellidos"), 1)])
    h.fila([("RUN / IPE", e.get("run"), 1), ("Fecha de nacimiento", e.get("fecha_nacimiento"), 1),
            ("Sexo", e.get("sexo"), 0.7), ("Nacionalidad", e.get("nacionalidad"), 1)])
    h.fila([("Calle", e.get("calle"), 2), ("Número", e.get("numero"), 0.7), ("Sector / villa", e.get("sector"), 1.3),
            ("Comuna", e.get("comuna"), 1.2)])
    if not h.blanco and e.get("domicilio") and not e.get("calle"):
        h.fila([("Domicilio registrado", e.get("domicilio"), 1)])
    h.fila([("Correo personal", e.get("correo_personal"), 1), ("Correo institucional", e.get("correo_institucional"), 1)])
    _persona(h, "Apoderado/a titular", d.get("titular"))
    _persona(h, "Apoderado/a suplente", d.get("suplente"))
    if h.blanco or d.get("padre"):
        _persona(h, "Padre", d.get("padre"), parentesco=False)
    if h.blanco or d.get("madre"):
        _persona(h, "Madre", d.get("madre"), parentesco=False)
    m = d.get("matricula") or {}
    h.seccion(f"Matrícula {d.get('anio', '')}")
    if not h.blanco and not d.get("matricula"):
        h.nota("El estudiante no tiene matrícula vigente del año seleccionado en este establecimiento.")
    h.fila([("Establecimiento", d.get("colegio"), 2.4, True), ("RBD", d.get("rbd"), 0.7, True)])
    h.fila([("Curso", m.get("curso"), 1.4), ("Estado", m.get("estado"), 1), ("Fecha de matrícula", m.get("fecha_matricula"), 1),
            ("N° correlativo", m.get("correlativo"), 0.9)])
    metodo = FIRMA_METODO.get(str(m.get("metodo_firma") or ""), m.get("metodo_firma"))
    h.fila([("Estado de la firma", m.get("estado_firma"), 1), ("Método de firma", metodo, 1.4)])
    a = d.get("autorizaciones") or {}
    h.seccion("Autorizaciones")
    marcas = [INDICE_RELIGION.get(a.get("religion")), ETIQUETAS_SI_NO.get(a.get("acepta_compromiso")),
              ETIQUETAS_SI_NO.get(a.get("autoriza_entrevista")), ETIQUETAS_SI_NO.get(a.get("autoriza_imagen"))]
    for (titulo, texto, opciones), marca in zip(SECCIONES, marcas):
        h.autorizacion(titulo, texto, opciones, marca)
    if not h.blanco and not d.get("autorizaciones"):
        h.nota("Sin matrícula del año: las autorizaciones no están registradas.")
    h.firmas()


def generar_ficha_estudiante_pdf(datos: dict) -> io.BytesIO:
    h = _Hoja("FICHA DEL ESTUDIANTE", datos, blanco=False)
    _dibujar(h)
    return h.terminar()


def generar_ficha_en_blanco_pdf(datos: dict) -> io.BytesIO:
    """Mismo formulario sin datos del estudiante: lineas para completar a mano (uso sin conexion)."""
    h = _Hoja("FICHA DEL ESTUDIANTE (PARA COMPLETAR A MANO)", {k: datos.get(k) for k in ("anio", "colegio", "rbd", "emitido", "usuario")},
              blanco=True)
    _dibujar(h)
    return h.terminar()
