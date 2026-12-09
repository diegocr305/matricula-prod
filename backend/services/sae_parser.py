"""Parser puro de la lista de resultados SAE (sin BD). Dos filas por alumno: la fila del alumno y la siguiente con
el Email del apoderado en la columna Contactos (steering 27)."""
import csv
import io
import re
from collections import Counter

from fastapi import HTTPException

import reglas_sae as rs

_RE_ARCHIVO = re.compile(r"(\d{3,6})\D+?a.{1,3}?o\D*?(20\d{2})", re.IGNORECASE)


def rbd_anio_desde_nombre(nombre_archivo):
    """('1520', 2027) desde 'ListaResultadoAdmision1520_Año_2027 (6).xlsx'; (None, None) si no calza."""
    m = _RE_ARCHIVO.search(nombre_archivo or "")
    if not m:
        return None, None
    return m.group(1), int(m.group(2))


_RE_ARCHIVO_CSV = re.compile(r"admision\D*?(\d{3,6})", re.IGNORECASE)
_COLUMNAS_CSV = ("rbd", "ens", "grado", "curso", "run", "estado")
_VACIOS = ("no ingresado", "no ingresada", "sin dato", "-")


def rbd_desde_nombre_csv(nombre_archivo):
    """'1502' desde 'lista_admision_1502_2026-12-09 (2).csv'. El ano del nombre es la fecha de descarga: no se usa."""
    m = _RE_ARCHIVO_CSV.search(nombre_archivo or "")
    return m.group(1) if m else None


def _texto(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _leer_filas(contenido: bytes, nombre_archivo: str) -> list:
    nombre = (nombre_archivo or "").lower()
    try:
        if nombre.endswith((".xlsx", ".xlsm")):
            from openpyxl import load_workbook
            libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
            return [list(r) for r in libro.worksheets[0].iter_rows(values_only=True)]
        if nombre.endswith(".xls"):
            import xlrd
            hoja = xlrd.open_workbook(file_contents=contenido).sheet_by_index(0)
            return [hoja.row_values(i) for i in range(hoja.nrows)]
    except Exception:
        raise HTTPException(status_code=422, detail="No se pudo leer el archivo. Suba la lista de resultados SAE tal como se descargo (.xlsx o .xls).")
    raise HTTPException(status_code=422, detail="Formato no soportado: suba la lista de resultados SAE en .xlsx o .xls.")


def _encabezado(filas: list):
    """Busca la fila con 'Ens.' y 'RUT' (no por indice fijo) y devuelve (indice_fila, columnas)."""
    for i, fila in enumerate(filas[:30]):
        celdas = [rs.normalizar_texto(c) for c in fila]
        if "ens." in celdas and "rut" in celdas:
            nombres = [j for j, c in enumerate(celdas) if c == "nombre"]
            if len(nombres) < 1 or "estado" not in celdas:
                continue
            col = {
                "ens": celdas.index("ens."),
                "grado": next((j for j, c in enumerate(celdas) if c.startswith("nom. gr")), None),
                "rut": celdas.index("rut"),
                "estado": celdas.index("estado"),
                "alumno": nombres[0],
                "apoderado": nombres[1] if len(nombres) > 1 else None,
                "contactos": celdas.index("contactos") if "contactos" in celdas else None,
            }
            return i, col
    raise HTTPException(status_code=422, detail="No se encontro el encabezado de la lista (columnas Ens. y RUT). Suba el archivo SAE sin modificar.")


def _celda(fila, idx):
    return _texto(fila[idx]) if idx is not None and idx < len(fila) else ""


def _contacto(texto: str, prefijo: str):
    m = re.match(rf"^\s*{prefijo}\s*:\s*(.*)$", texto, re.IGNORECASE)
    if not m:
        return None
    valor = m.group(1).strip()
    if not valor or rs.normalizar_texto(valor) in ("no ingresado", "no ingresada", "sin dato", "-"):
        return ""
    return valor


def leer_lista_sae(contenido: bytes, nombre_archivo: str, anio=None) -> dict:
    """Devuelve {rbd, anio, nombre_colegio, filas, invalidas, resumen}. Una fila mala se informa, no detiene la lectura.
    .xlsx/.xls: RBD y ano salen del nombre. .csv: RBD de la columna rbd y ano escolar = parametro `anio`."""
    if (nombre_archivo or "").lower().endswith(".csv"):
        return _leer_csv(contenido, nombre_archivo, anio)
    filas_raw = _leer_filas(contenido, nombre_archivo)
    if not filas_raw:
        raise HTTPException(status_code=422, detail="El archivo esta vacio.")
    ini, col = _encabezado(filas_raw)
    rbd, anio = rbd_anio_desde_nombre(nombre_archivo)
    titulo = _texto(filas_raw[0][0]) if filas_raw and filas_raw[0] else ""
    lineas = [x.strip() for x in titulo.split("\n") if x.strip()]
    nombre_colegio = lineas[1] if len(lineas) > 1 else None

    filas, invalidas, vistos = [], [], set()
    actual = None
    for n, fila in enumerate(filas_raw[ini + 1:], start=ini + 2):
        rut_txt, ens_txt = _celda(fila, col["rut"]), _celda(fila, col["ens"])
        estado_txt = _celda(fila, col["estado"])
        contacto = _celda(fila, col["contactos"])
        if not rut_txt and not ens_txt and not estado_txt:
            correo = _contacto(contacto, "Email")
            if correo is not None and actual is not None and actual.get("_n") == n - 1:
                actual["apoderado_email"] = correo or None
            continue
        run = rs.normalizar_run(rut_txt)
        if not run:
            invalidas.append({"fila": n, "run": rut_txt, "motivo": "RUT no valido o vacio"})
            actual = None
            continue
        if not estado_txt:
            invalidas.append({"fila": n, "run": rut_txt, "motivo": "Estado vacio"})
            actual = None
            continue
        if run in vistos:
            invalidas.append({"fila": n, "run": rut_txt, "motivo": "RUT duplicado en el archivo"})
            actual = None
            continue
        vistos.add(run)
        grado, jornada, grado_texto = rs.parsear_grado(_celda(fila, col["grado"]))
        try:
            ens = int(float(ens_txt)) if ens_txt else None
        except ValueError:
            ens = None
        celular = _contacto(contacto, "Celular")
        correo = _contacto(contacto, "Email")
        actual = {
            "_n": n, "fila": n, "run": run, "run_original": rut_txt,
            "nombre": _celda(fila, col["alumno"]),
            "estado_sae": rs.normalizar_estado_sae(estado_txt), "estado_original": estado_txt,
            "cod_tipo_ensenanza": ens, "cod_grado": grado, "grado_texto": grado_texto, "jornada": jornada,
            "apoderado_nombre": _celda(fila, col["apoderado"]) or None,
            "apoderado_celular": celular or None,
            "apoderado_email": correo or None,
        }
        filas.append(actual)
    for f in filas:
        f.pop("_n", None)
    return _armar(rbd, anio, nombre_colegio, filas, invalidas)


def _decodificar(contenido: bytes) -> str:
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenido.decode("latin-1")


def _opcional(valor):
    v = _texto(valor)
    return None if not v or rs.normalizar_texto(v) in _VACIOS else v


def _leer_csv(contenido: bytes, nombre_archivo: str, anio) -> dict:
    """CSV de la descarga masiva del SAE: una fila por alumno, separador ';' (steering 27). RBD desde la columna rbd,
    validado contra el nombre; el ano escolar lo indica el llamador (el del nombre es la fecha de descarga)."""
    try:
        filas_raw = list(csv.reader(io.StringIO(_decodificar(contenido), newline=""), delimiter=";"))
    except csv.Error:
        raise HTTPException(status_code=422, detail="No se pudo leer el archivo CSV de la lista SAE.")
    if not filas_raw:
        raise HTTPException(status_code=422, detail="El archivo esta vacio.")
    cab = [rs.normalizar_texto(c) for c in filas_raw[0]]
    if any(c not in cab for c in _COLUMNAS_CSV):
        raise HTTPException(status_code=422, detail="El CSV no trae las columnas esperadas (rbd, ens, grado, curso, run, estado). Suba el archivo SAE sin modificar.")
    ix = {c: cab.index(c) for c in cab if c}
    rbd_nombre = rbd_desde_nombre_csv(nombre_archivo)
    filas, invalidas, vistos, rbds = [], [], set(), Counter()
    for n, fila in enumerate(filas_raw[1:], start=2):
        if not any(_texto(c) for c in fila):
            continue

        def g(k):
            return _celda(fila, ix.get(k))

        if g("rbd"):
            rbds[g("rbd")] += 1
        rut_txt, estado_txt = g("run"), g("estado")
        run = rs.normalizar_run(rut_txt)
        if not run:
            invalidas.append({"fila": n, "run": rut_txt, "motivo": "RUT no valido o vacio"})
            continue
        if not estado_txt:
            invalidas.append({"fila": n, "run": rut_txt, "motivo": "Estado vacio"})
            continue
        if run in vistos:
            invalidas.append({"fila": n, "run": rut_txt, "motivo": "RUT duplicado en el archivo"})
            continue
        vistos.add(run)
        grado_t, jornada, grado_texto = rs.parsear_grado(g("curso"))
        try:
            grado = int(float(g("grado"))) if g("grado") else grado_t
        except ValueError:
            grado = grado_t
        try:
            ens = int(float(g("ens"))) if g("ens") else None
        except ValueError:
            ens = None
        filas.append({
            "fila": n, "run": run, "run_original": rut_txt, "nombre": g("nombre"),
            "estado_sae": rs.normalizar_estado_sae(estado_txt), "estado_original": estado_txt,
            "cod_tipo_ensenanza": ens, "cod_grado": grado, "grado_texto": grado_texto, "jornada": jornada,
            "apoderado_nombre": _opcional(g("apoderado")),
            "apoderado_celular": _opcional(g("celular")),
            "apoderado_email": _opcional(g("email")),
        })
    if len(rbds) > 1:
        raise HTTPException(status_code=422, detail="El CSV trae filas de mas de un RBD. Cada archivo debe ser de un solo colegio.")
    rbd = next(iter(rbds), None) or rbd_nombre
    if rbd_nombre and rbd and str(rbd).strip() != rbd_nombre:
        raise HTTPException(status_code=422, detail=f"El RBD del contenido ({rbd}) no coincide con el del nombre del archivo ({rbd_nombre}).")
    return _armar(rbd, int(anio) if anio else None, None, filas, invalidas)


def _armar(rbd, anio, nombre_colegio, filas, invalidas) -> dict:
    cuenta = Counter(f["estado_sae"] for f in filas)
    desconocidos = Counter(f["estado_original"] for f in filas if f["estado_sae"] == rs.ESTADO_DESCONOCIDO)
    resumen = {
        "total": len(filas),
        "continua": cuenta.get(rs.ESTADO_CONTINUA, 0),
        "nuevo": cuenta.get(rs.ESTADO_NUEVO, 0),
        "se_va": cuenta.get(rs.ESTADO_SE_VA, 0),
        "desconocido": cuenta.get(rs.ESTADO_DESCONOCIDO, 0),
        "invalidas": len(invalidas),
        "estados_desconocidos": dict(desconocidos),
    }
    return {"rbd": rbd, "anio": anio, "nombre_colegio": nombre_colegio, "filas": filas, "invalidas": invalidas, "resumen": resumen}
