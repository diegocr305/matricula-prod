"""Extracción + transformación de la exportación SIGE (nómina .xls que en realidad es HTML).

SIGE obliga a exportar UN ARCHIVO POR TIPO DE ENSEÑANZA (110, 310, 610...): un colegio tiene varios
archivos que se complementan, no que se repiten. Este módulo lee todos los de un colegio y los combina.
Si dos archivos cubren los mismos códigos de enseñanza (p. ej. una exportación vieja y una nueva) se
usa el más reciente y se avisa.

Una persona puede aparecer en varias filas (cambio de sección o modalidad no depurado en SIGE, o en
dos archivos). Se devuelve 1 registro "vigente" por RUT (la fila no retirada, si existe) y se listan
los duplicados.
"""
import os
from collections import defaultdict
from pathlib import Path

from lxml import html as lh

from .columnas import resolver_columnas
from .config import CAMPOS_SIGE
from .crudo import a_json, claves_unicas, sha256_archivo
from .rut import a_texto, separar_rut
from .textos import normalizar_sexo, parsear_fecha

COLUMNAS_MINIMAS = ("run", "nombres", "desc_grado")


def _tabla_html(raw: bytes):
    if raw[:8] == bytes.fromhex("D0CF11E0A1B11AE1"):
        raise ValueError("el archivo es un .xls binario (no HTML). Exportar la nómina desde SIGE o convertirla a HTML/xlsx.")
    if not raw.strip():
        raise ValueError("el archivo está vacío")
    try:
        doc = lh.fromstring(raw)
    except Exception:
        doc = lh.fromstring(raw.decode("latin-1"))
    tablas = doc.xpath("//table")
    if not tablas:
        raise ValueError("el archivo no contiene ninguna tabla (¿exportación vacía?)")
    return max(tablas, key=lambda t: len(t.xpath(".//tr")))


def _leer_archivo(ruta, con_crudo=False):
    """Lee UN archivo SIGE. -> (por_clave {clave: [filas]}, crudo [filas], informe_archivo)."""
    inf = {"archivo": Path(ruta).name, "columnas": {}, "faltantes": [], "no_reconocidas": [], "filas": 0,
           "filas_con_run": 0, "dv_invalidos": [], "codigos": [], "usado": False, "motivo": "",
           "hash": None, "modificado": os.path.getmtime(ruta)}
    try:
        inf["hash"] = sha256_archivo(ruta)
        with open(ruta, "rb") as fh:
            tabla = _tabla_html(fh.read())
    except Exception as e:
        inf["motivo"] = f"no se pudo leer: {e}"
        return {}, [], inf
    celdas = [[c.text_content().strip() for c in tr.xpath(".//td|.//th")] for tr in tabla.xpath(".//tr")]
    if len(celdas) < 2:
        inf["motivo"] = "sin filas de datos"
        return {}, [], inf
    mapa, no_rec = resolver_columnas(celdas[0], CAMPOS_SIGE)
    inf.update(columnas=mapa, no_reconocidas=no_rec, filas=len(celdas) - 1)
    inf["faltantes"] = [c for c in COLUMNAS_MINIMAS if c not in mapa]
    if "run" not in mapa:
        inf["motivo"] = "sin columna de RUN"
        return {}, [], inf

    def val(fila, campo):
        info = mapa.get(campo)
        return fila[info["indice"]] if info and info["indice"] < len(fila) else None

    por_clave = defaultdict(list)
    crudo = []
    claves_json = claves_unicas(celdas[0]) if con_crudo else []
    codigos = set()
    for i_fila, fila in enumerate(celdas[1:], start=2):
        if con_crudo and any(c for c in fila):
            crudo.append(_fila_cruda(fila, claves_json, val, i_fila))
        rut = separar_rut(val(fila, "run"), val(fila, "dv"))
        if not rut["cuerpo"]:
            continue
        inf["filas_con_run"] += 1
        if rut["valido"] is False:
            inf["dv_invalidos"].append(rut["cuerpo"])
        f_retiro = parsear_fecha(val(fila, "fecha_retiro"))
        desc = a_texto(val(fila, "desc_grado")).strip()
        letra = a_texto(val(fila, "letra_curso")).strip()
        cod_ens = a_texto(val(fila, "cod_ensenanza")).strip()
        codigos.add(int(cod_ens) if cod_ens.isdigit() else None)
        por_clave[rut["cuerpo"]].append({
            "origen": "sige", "archivo": inf["archivo"], "run_tipo": rut["tipo"], "dv": rut["dv"], "dv_valido": rut["valido"],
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
            "curso": f"{desc} {letra}".strip(), "desc_grado": desc, "letra_curso": letra or None,
            "fecha_ingreso_curso": parsear_fecha(val(fila, "fecha_ingreso_curso")),
            "fecha_retiro": f_retiro, "retirado": f_retiro is not None,
            "rbd": a_texto(val(fila, "rbd")).strip(), "anio": a_texto(val(fila, "anio")).strip(),
        })
    inf["codigos"] = sorted(c for c in codigos if c is not None)
    if not por_clave:
        inf["motivo"] = "sin filas con RUN"
    return por_clave, crudo, inf


def leer_sige(rutas, con_crudo=False):
    """Lee uno o varios archivos SIGE de un mismo colegio y los combina.

    -> (vigentes {clave: dict}, duplicados {clave: [filas]}, informe). El informe incluye 'archivos'
    con el detalle de cada uno (usado / reemplazado / ilegible) y 'avisos'.
    """
    if isinstance(rutas, (str, os.PathLike)):
        rutas = [rutas]
    informe = {"archivo": ", ".join(Path(r).name for r in rutas), "archivos": [], "avisos": [], "columnas": {},
               "faltantes": [], "no_reconocidas": [], "filas": 0, "filas_con_run": 0, "dv_invalidos": [],
               "utilizable": False, "motivo": ""}
    leidos = [(_leer_archivo(r, con_crudo), r) for r in rutas]
    # más reciente primero: si dos archivos cubren los mismos códigos, gana el más nuevo
    leidos.sort(key=lambda x: x[0][2]["modificado"], reverse=True)
    codigos_cubiertos, hashes = set(), set()
    por_clave = defaultdict(list)
    crudo_total = []
    for (pk, crudo, inf), _r in leidos:
        informe["archivos"].append(inf)
        if not pk:
            informe["avisos"].append(f"{inf['archivo']}: {inf['motivo'] or 'sin datos'}")
            continue
        cods = set(inf["codigos"])
        if inf["hash"] in hashes or (cods and cods <= codigos_cubiertos):
            inf["motivo"] = "reemplazado por una exportación más reciente de los mismos códigos de enseñanza"
            informe["avisos"].append(f"{inf['archivo']}: {inf['motivo']} {sorted(cods)}")
            continue
        hashes.add(inf["hash"])
        solapados = cods & codigos_cubiertos
        if solapados:                                    # parte del archivo ya está cubierta por uno más nuevo
            pk = {k: [f for f in lista if f["cod_ensenanza"] not in solapados] for k, lista in pk.items()}
            pk = {k: lista for k, lista in pk.items() if lista}
            crudo = [f for f in crudo if f["norm"]["cod_ensenanza"] not in solapados]
            inf["filas_con_run"] = sum(len(v) for v in pk.values())
            informe["avisos"].append(f"{inf['archivo']}: se ignoran las filas de enseñanza {sorted(solapados)} "
                                     "porque un archivo más reciente ya las trae")
        codigos_cubiertos |= cods
        inf["usado"] = True
        informe["filas"] += inf["filas"]
        informe["filas_con_run"] += inf["filas_con_run"]
        informe["dv_invalidos"] += inf["dv_invalidos"]
        informe["faltantes"] = sorted(set(informe["faltantes"]) | set(inf["faltantes"]))
        informe["no_reconocidas"] = sorted(set(informe["no_reconocidas"]) | set(inf["no_reconocidas"]))
        if not informe["columnas"]:
            informe["columnas"] = inf["columnas"]
        for clave, lista in pk.items():
            por_clave[clave].extend(lista)
        crudo_total.extend(dict(f, archivo=inf["archivo"], hash_archivo=inf["hash"]) for f in crudo)
    informe["codigos_ensenanza"] = sorted(codigos_cubiertos)
    vigentes, duplicados = {}, {}
    for clave, lista in por_clave.items():
        if len(lista) > 1:
            duplicados[clave] = lista
        vigentes[clave] = dict(next((f for f in lista if not f["retirado"]), lista[0]), n_filas=len(lista))
    if con_crudo:
        informe["filas_crudas"] = crudo_total
    informe["utilizable"] = bool(vigentes)
    if not vigentes:
        informe["motivo"] = "; ".join(informe["avisos"]) or "sin filas con RUN"
    return vigentes, duplicados, informe


def _fila_cruda(fila, claves, val, nro_fila):
    """Fila original de SIGE (todas las celdas no vacías, con su encabezado) + campos clave normalizados."""
    datos = {claves[j]: a_json(c) for j, c in enumerate(fila) if j < len(claves) and c not in (None, "")}
    rut = separar_rut(val(fila, "run"), val(fila, "dv"))
    cod = a_texto(val(fila, "cod_ensenanza")).strip()
    grado = a_texto(val(fila, "cod_grado")).strip()
    return {
        "nro_fila": nro_fila, "datos": datos,
        "norm": {
            "run_raw": a_texto(val(fila, "run")), "run_norm": rut["cuerpo"],
            "nombres": a_texto(val(fila, "nombres")), "apellido_paterno": a_texto(val(fila, "apellido_paterno")),
            "apellido_materno": a_texto(val(fila, "apellido_materno")), "sexo": normalizar_sexo(val(fila, "sexo")),
            "fecha_nacimiento": parsear_fecha(val(fila, "fecha_nacimiento")),
            "cod_ensenanza": int(cod) if cod.isdigit() else None, "cod_grado": int(grado) if grado.isdigit() else None,
            "curso": a_texto(val(fila, "desc_grado")).strip(), "letra_curso": a_texto(val(fila, "letra_curso")).strip() or None,
            "fecha_incorporacion": parsear_fecha(val(fila, "fecha_ingreso_curso")),
            "fecha_retiro": parsear_fecha(val(fila, "fecha_retiro")), "estado": "",
            "rbd": a_texto(val(fila, "rbd")).strip() or None,
            "anio": int(a_texto(val(fila, "anio"))) if a_texto(val(fila, "anio")).isdigit() else None,
        },
    }
