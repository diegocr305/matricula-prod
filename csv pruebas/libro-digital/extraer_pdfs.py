"""Extrae texto y tablas de los PDF de referencia del libro digital.

Uso (desde la raíz del repo):
    python "csv pruebas/libro-digital/extraer_pdfs.py"

Lee todos los .pdf de  csv pruebas/libro-digital/referencias/  y deja, por cada PDF:
    referencias/extraido/<nombre>.txt          texto página por página
    referencias/extraido/<nombre>_tablas.csv   tablas detectadas (solo si hay pdfplumber)

Usa pdfplumber si está instalado (mejor para tablas); si no, pypdf (solo texto).
Instalar pdfplumber:  pip install pdfplumber
Los PDF escaneados (imagen) no tienen texto: necesitan OCR aparte.
"""
import csv
import os

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "referencias")
SALIDA = os.path.join(BASE, "extraido")

try:
    import pdfplumber
except ImportError:
    pdfplumber = None


def con_pdfplumber(ruta, nombre):
    textos, tablas = [], []
    with pdfplumber.open(ruta) as pdf:
        for n, pag in enumerate(pdf.pages, 1):
            textos.append(f"\n===== Página {n} =====\n{pag.extract_text() or ''}")
            for t, tabla in enumerate(pag.extract_tables(), 1):
                for fila in tabla:
                    tablas.append([n, t] + [(c or "").replace("\n", " ").strip() for c in fila])
    if tablas:
        with open(os.path.join(SALIDA, f"{nombre}_tablas.csv"), "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["pagina", "tabla", "columnas..."])
            w.writerows(tablas)
    return textos, len(tablas)


def con_pypdf(ruta):
    from pypdf import PdfReader
    lector = PdfReader(ruta)
    return [f"\n===== Página {n} =====\n{p.extract_text() or ''}" for n, p in enumerate(lector.pages, 1)], 0


def main():
    os.makedirs(SALIDA, exist_ok=True)
    pdfs = sorted(f for f in os.listdir(BASE) if f.lower().endswith(".pdf"))
    if not pdfs:
        print(f"No hay PDF en {BASE}")
        return
    for f in pdfs:
        nombre = os.path.splitext(f)[0]
        ruta = os.path.join(BASE, f)
        textos, n_filas = con_pdfplumber(ruta, nombre) if pdfplumber else con_pypdf(ruta)
        with open(os.path.join(SALIDA, f"{nombre}.txt"), "w", encoding="utf-8") as fh:
            fh.write("".join(textos))
        vacias = sum(1 for t in textos if len(t.strip().splitlines()) <= 1)
        aviso = f" | {vacias} páginas sin texto (¿escaneado?)" if vacias else ""
        print(f"{f}: {len(textos)} páginas, {n_filas} filas de tablas{aviso}")
    print(f"Salida en {SALIDA}")


if __name__ == "__main__":
    main()
