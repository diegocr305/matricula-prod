"""Genera el sello circular de firma electrónica simple con el texto curvo en el anillo.

Toma el diseño del dueño (csv pruebas/libro-digital/PICS/Sello circular de firma electrónica simple.png, 1254x1254,
dos circunferencias con un ícono y «FIRMA ELECTRÓNICA SIMPLE» al centro) y escribe en el anillo entre ambas
circunferencias «FIRMADO CON FIRMA ELECTRÓNICA» arriba y «SLEP VALPARAÍSO» abajo, con fondo transparente.
Salida: backend/static/sello-firma-electronica-simple.png (la usa services/pdf_institucional.py).
Uso (desde la raíz del repo): python backend/produccion/generar_sello_firma.py
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ORIGEN = os.path.join(RAIZ, "csv pruebas", "libro-digital", "PICS", "Sello circular de firma electrónica simple.png")
DESTINO = os.path.join(RAIZ, "backend", "static", "sello-firma-electronica-simple.png")
FUENTES = [r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
AZUL = (19, 31, 84, 255)

ARRIBA = "FIRMADO CON FIRMA ELECTRÓNICA"
ABAJO = "SLEP VALPARAÍSO"


def fuente(tam):
    for f in FUENTES:
        if os.path.exists(f):
            return ImageFont.truetype(f, tam)
    raise SystemExit("No se encontró una fuente TTF en negrita con tildes.")


def a_transparente(img):
    """Blanco -> transparente, conservando el antialias del trazo azul."""
    img = img.convert("RGBA")
    px = img.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = px[x, y]
            # El original puede traer fondo blanco o fondo ya transparente: se combina su alfa con lo oscuro del trazo.
            oscuro = (255 - min(r, g, b)) / 255
            alfa = int(a * min(1.0, oscuro * 1.6))
            px[x, y] = (AZUL[0], AZUL[1], AZUL[2], alfa) if alfa > 8 else (0, 0, 0, 0)
    return img


def texto_en_arco(lienzo, texto, cx, cy, radio, f, arriba=True, espaciado=1.04):
    """Escribe `texto` centrado sobre un arco. Arriba se lee de izquierda a derecha por fuera; abajo, por dentro."""
    medidas = [f.getbbox(ch) for ch in texto]
    anchos = [(m[2] - m[0]) if ch != " " else f.getbbox("n")[2] * 0.55 for ch, m in zip(texto, medidas)]
    total = sum(anchos) * espaciado
    angulo_total = total / radio
    ang = (-math.pi / 2 - angulo_total / 2) if arriba else (math.pi / 2 + angulo_total / 2)
    for ch, w in zip(texto, anchos):
        paso = (w * espaciado) / radio
        medio = ang + (paso / 2 if arriba else -paso / 2)
        x = cx + radio * math.cos(medio)
        y = cy + radio * math.sin(medio)
        alto = f.getbbox("ÁH")[3]
        tile = Image.new("RGBA", (int(w * 2 + 20), int(alto * 2 + 20)), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((tile.width / 2, tile.height / 2), ch, font=f, fill=AZUL, anchor="mm")
        rot = math.degrees(medio) + (90 if arriba else -90)
        tile = tile.rotate(-rot, resample=Image.BICUBIC, expand=True)
        lienzo.alpha_composite(tile, (int(x - tile.width / 2), int(y - tile.height / 2)))
        ang += paso if arriba else -paso


def main():
    base = a_transparente(Image.open(ORIGEN))
    lado = base.width
    cx = cy = lado / 2
    # Circunferencias del diseño: exterior r~610, interior r~440 (medido sobre 1254 px). Radio medio del anillo:
    radio = 528
    f = fuente(70)
    texto_en_arco(base, ARRIBA, cx, cy, radio, f, arriba=True)
    texto_en_arco(base, ABAJO, cx, cy, radio, f, arriba=False)
    # Estrellas separadoras a los lados (puntos), como en los timbres institucionales
    d = ImageDraw.Draw(base)
    for ang in (math.radians(180), math.radians(0)):
        x, y = cx + radio * math.cos(ang), cy + radio * math.sin(ang)
        d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=AZUL)
    # 600 px: suficiente para ~3,3 cm a 300 ppp y es el ancho que esperan los tests del PDF (identifican el sello por él)
    base = base.resize((600, 600), Image.LANCZOS)
    base.save(DESTINO, optimize=True)
    vista = Image.new("RGBA", base.size, (255, 255, 255, 255))
    vista.alpha_composite(base)
    vista.convert("RGB").save(os.path.join(os.environ.get("TEMP", "."), "sello_vista.png"))
    print(DESTINO)


if __name__ == "__main__":
    main()
