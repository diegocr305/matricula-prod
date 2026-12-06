"""Genera favicons, iconos del manifiesto y la imagen para compartir (Open Graph).

Uso (desde frontend-matriculas/):  python scripts/generar_iconos_seo.py
Fuentes: public/images/favicon-slep.png (la "V" de colores) y public/images/logo_slep.png.
Salidas en public/: favicon.ico, favicon-16x16.png, favicon-32x32.png, apple-touch-icon.png,
icon-192.png, icon-512.png, icon-maskable-512.png, og-image.png.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent.parent
PUB = BASE / "public"
AZUL = (37, 48, 107)       # #25306B
CELESTE = (0, 107, 185)    # #006BB9
ROJO = (255, 29, 61)       # #FF1D3D


def cuadrado(img: Image.Image, margen: float, fondo=None) -> Image.Image:
    """Centra la imagen en un lienzo cuadrado con margen relativo."""
    img = img.convert("RGBA")
    lado = int(max(img.size) * (1 + 2 * margen))
    lienzo = Image.new("RGBA", (lado, lado), fondo or (0, 0, 0, 0))
    lienzo.alpha_composite(img, ((lado - img.width) // 2, (lado - img.height) // 2))
    return lienzo


def fuente(tam: int, negrita: bool = False):
    for nombre in (["arialbd.ttf", "DejaVuSans-Bold.ttf"] if negrita else ["arial.ttf", "DejaVuSans.ttf"]):
        try:
            return ImageFont.truetype(nombre, tam)
        except OSError:
            continue
    return ImageFont.load_default()


def main():
    v = Image.open(PUB / "images" / "favicon-slep.png")

    transp = cuadrado(v, 0.04)
    for t in (16, 32):
        transp.resize((t, t), Image.LANCZOS).save(PUB / f"favicon-{t}x{t}.png")
    transp.save(PUB / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    transp.resize((192, 192), Image.LANCZOS).save(PUB / "icon-192.png")
    transp.resize((512, 512), Image.LANCZOS).save(PUB / "icon-512.png")

    blanco = cuadrado(v, 0.14, (255, 255, 255, 255)).convert("RGB")
    blanco.resize((180, 180), Image.LANCZOS).save(PUB / "apple-touch-icon.png")
    # maskable: zona segura del 80%
    cuadrado(v, 0.25, (255, 255, 255, 255)).convert("RGB").resize((512, 512), Image.LANCZOS).save(
        PUB / "icon-maskable-512.png")

    # Imagen para compartir 1200x630
    og = Image.new("RGB", (1200, 630), AZUL)
    d = ImageDraw.Draw(og)
    d.rectangle([0, 0, 600, 12], fill=CELESTE)
    d.rectangle([600, 0, 1200, 12], fill=ROJO)
    logo = Image.open(PUB / "images" / "logo_slep.png").convert("RGBA")
    logo.thumbnail((520, 200), Image.LANCZOS)
    og.paste(logo, (80, 90), logo)
    d.text((80, 330), "Sistema de Gestión Educativa", font=fuente(64, True), fill="white")
    d.text((80, 415), "Registro General de Matrícula", font=fuente(40), fill=(191, 219, 254))
    d.text((80, 520), "Servicio Local de Educación Pública Valparaíso", font=fuente(28), fill=(203, 213, 225))
    og.save(PUB / "og-image.png", optimize=True)
    print("Iconos generados en", PUB)


if __name__ == "__main__":
    main()
