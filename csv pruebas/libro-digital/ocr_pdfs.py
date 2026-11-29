"""OCR de PDF escaneados (sin texto) de referencias/ -> referencias/extraido/<nombre>.txt

Requiere: pip install pymupdf pytesseract  + Tesseract instalado
(winget install UB-Mannheim.TesseractOCR) + tessdata/spa.traineddata en esta carpeta.

Uso:  python "csv pruebas/libro-digital/ocr_pdfs.py" [nombre_parcial_del_pdf]
"""
import os
import sys

import fitz  # pymupdf
import pytesseract
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(AQUI, "referencias")
SALIDA = os.path.join(BASE, "extraido")
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
os.environ["TESSDATA_PREFIX"] = os.path.join(AQUI, "tessdata")


def ocr_pdf(ruta):
    doc = fitz.open(ruta)
    partes = []
    for n, pag in enumerate(doc, 1):
        pix = pag.get_pixmap(dpi=250)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        texto = pytesseract.image_to_string(img, lang="spa", config="--psm 6")
        partes.append(f"\n===== Página {n} =====\n{texto}")
        print(f"  pág {n}/{len(doc)}", flush=True)
    return "".join(partes)


def main():
    filtro = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    os.makedirs(SALIDA, exist_ok=True)
    for f in sorted(os.listdir(BASE)):
        if not f.lower().endswith(".pdf") or filtro not in f.lower():
            continue
        print(f)
        texto = ocr_pdf(os.path.join(BASE, f))
        with open(os.path.join(SALIDA, os.path.splitext(f)[0] + ".txt"), "w", encoding="utf-8") as fh:
            fh.write(texto)
    print("Salida en", SALIDA)


if __name__ == "__main__":
    main()
