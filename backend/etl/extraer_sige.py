"""Extracción + transformación de la exportación SIGE (nómina .xls que en realidad es HTML).

Una persona puede aparecer en varias filas (cambio de sección o modalidad no depurado en SIGE).
Se devuelve 1 registro "vigente" por RUT (la fila no retirada, si existe) y se listan los duplicados.
"""
from collections import defaultdict

from lxml import html as lh

from .columnas import resolver_columnas
from .config import CAMPOS_SIGE
from .rut import a_texto, separar_rut
from .textos import normalizar_sexo, parsear_fecha

COLUMNAS_MINIMAS = ("run", "nombres", "desc_grado")


def _tabla_html(raw: bytes):
    if raw[:8] == bytes.fromhex("D0CF11E0A1B11AE1"):
        raise ValueError("el archivo es un .xls binario (no HTML). Exportar la nómina desde SIGE o convertirla a HTML/xlsx.")
    try:
        doc = lh.fromstring(raw)
    except Exception:
        doc = lh.fromstring(raw.decode("latin-1"))
    tablas = doc.xpath("//table")
    if not tablas:
        raise ValueError("el archivo no contiene ninguna tabla")
    return max(tablas, key=lambda t: len(t.xpath(".//tr")))


def leer_sige(ruta):
    """-> (vigentes {clave: dict}, duplicados {clave: [filas]}, informe)."""
    informe = {"archivo": str(ruta), "columnas": {}, "faltantes": [], "no_reconocidas": [],
               "filas": 0, "filas_con_run": 0, "dv_invalidos": [], "utilizable": False, "motivo": ""}
    try:
        with open(ruta, "rb") as fh:
            tabla = _tabla_html(fh.read())
    except Exception as e:
        informe["motivo"] = f"no se pudo leer SIGE: {e}"
        return {}, {}, informe
    filas = tabla.xpath(".//tr")
    celdas = [[c.text_content().strip() for c in tr.xpath(".//td|.//th")] for tr in filas]
    if not celdas:
        informe["motivo"] = "tabla vacía"
        return {}, {}, informe
    mapa, no_rec = resolver_columnas(celdas[0], CAMPOS_SIGE)
    informe.update(columnas=mapa, no_reconocidas=no_rec, filas=len(celdas) - 1)
    informe["faltantes"] = [c for c in COLUMNAS_MINIMAS if c not in mapa]
    if "run" not in mapa:
        informe["motivo"] = "SIGE sin columna de RUN"
        return {}, {}, informe

    def val(fila, campo):
        info = mapa.get(campo)
        return fila[info["indice"]] if info and info["indice"] < len(fila) else None

    por_clave = defaultdict(list)
    for fila in celdas[1:]:
        rut = separar_rut(val(fila, "run"), val(fila, "dv"))
        if not rut["cuerpo"]:
            continue
        informe["filas_con_run"] += 1
        if rut["valido"] is False:
            informe["dv_invalidos"].append(rut["cuerpo"])
        f_retiro = parsear_fecha(val(fila, "fecha_retiro"))
        desc = a_texto(val(fila, "desc_grado")).strip()
        letra = a_texto(val(fila, "letra_curso")).strip()
        cod_ens = a_texto(val(fila, "cod_ensenanza")).strip()
        por_clave[rut["cuerpo"]].append({
            "origen": "sige", "run_tipo": rut["tipo"], "dv": rut["dv"], "dv_valido": rut["valido"],
            "nombres": a_texto(val(fila, "nombres")).strip(),
            "apellido_paterno": a_texto(val(fila, "apellido_paterno")).strip(),
            "apellido_materno": a_texto(val(fila, "apellido_materno")).strip(),
            "sexo": normalizar_sexo(val(fila, "sexo")),
            "fecha_nacimiento": parsear_fecha(val(fila, "fecha_nacimiento")),
            "direccion": a_texto(val(fila, "direccion")).strip(),
            "comuna": a_texto(val(fila, "comuna")).strip(),
            "email": a_texto(val(fila, "email")).strip().lower(),
            "telefono": a_texto(val(fila, "telefono")).strip(),
            "celular": a_texto(val(fila, "celular")).strip(),
            "cod_ensenanza": int(cod_ens) if cod_ens.isdigit() else None,
            "cod_grado": a_texto(val(fila, "cod_grado")).strip(),
            "curso": f"{desc} {letra}".strip(),
            "fecha_ingreso_curso": parsear_fecha(val(fila, "fecha_ingreso_curso")),
            "fecha_retiro": f_retiro, "retirado": f_retiro is not None,
            "rbd": a_texto(val(fila, "rbd")).strip(), "anio": a_texto(val(fila, "anio")).strip(),
        })
    vigentes, duplicados = {}, {}
    for clave, lista in por_clave.items():
        if len(lista) > 1:
            duplicados[clave] = lista
        vigentes[clave] = next((f for f in lista if not f["retirado"]), lista[0])
        vigentes[clave] = dict(vigentes[clave], n_filas=len(lista))
    informe["utilizable"] = bool(vigentes)
    if not vigentes:
        informe["motivo"] = "sin filas con RUN"
    return vigentes, duplicados, informe
