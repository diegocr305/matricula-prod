"""Extracción + transformación de la PLANILLA (.xlsx) que los colegios llenan.

Diseñado para NO romperse cuando un colegio modifica la plantilla:
  * detecta la hoja y la fila de encabezados por contenido (no asume hoja ni fila fija);
  * resuelve cada campo por nombre de encabezado (ver columnas.py / config.py);
  * si falta el encabezado del RUT, lo busca por el contenido de las columnas;
  * el dígito verificador no se necesita (se valida si viene, no se exige);
  * ignora columnas extra, vacías o repetidas, filas vacías, filas de totales y celdas corruptas;
  * nunca lanza excepción por datos: devuelve un informe de qué se pudo y qué no.
"""
import re
import warnings
from collections import Counter

import openpyxl

from .columnas import resolver_columnas
from .config import CAMPOS_PLANILLA, MINIMO_PLANILLA_ALGUNO_DE
from .crudo import a_json, claves_unicas
from .rut import a_texto, separar_rut
from .textos import curso_clave, es_vacio, normalizar_sexo, normtxt, parsear_fecha

MAX_FILAS_ENCABEZADO = 15      # el encabezado debe estar dentro de las primeras filas
MIN_CAMPOS_ENCABEZADO = 3      # mínimo de campos reconocidos para aceptar una fila como encabezado
_RE_CURSO = re.compile(r"^\d\s*[°º]?\s*(basico|medio)\b|^(kinder|pre ?kinder|medio (mayor|menor)|sala cuna)")

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")


# ---------------------------------------------------------------- detección de estructura
def _detectar_encabezado(filas):
    """-> (indice_fila, mapa_columnas, no_reconocidas) de la fila con más campos reconocidos."""
    mejor = (-1, 0, {}, [])
    for i, fila in enumerate(filas[:MAX_FILAS_ENCABEZADO]):
        if not fila or sum(1 for c in fila if c not in (None, "")) < MIN_CAMPOS_ENCABEZADO:
            continue
        mapa, no_rec = resolver_columnas(fila, CAMPOS_PLANILLA)
        if len(mapa) > mejor[1]:
            mejor = (i, len(mapa), mapa, no_rec)
    if mejor[1] < MIN_CAMPOS_ENCABEZADO:
        return None
    return mejor[0], mejor[2], mejor[3]


def _parece_run(valor):
    r = separar_rut(valor)
    return bool(r["cuerpo"]) and r["tipo"] == "RUN" and r["plausible"]


def _buscar_run_por_contenido(filas_datos, headers, usadas):
    """Columna cuyo contenido parece RUT de estudiante: ≥85% RUN plausibles y casi sin repetidos
    (los RUT de apoderado se repiten entre hermanos; los teléfonos no son RUN plausibles)."""
    n_cols = max((len(f) for f in filas_datos[:200]), default=0)
    mejor = None
    for j in range(n_cols):
        if j in usadas:
            continue
        h = normtxt(headers[j]) if j < len(headers) else ""
        if any(p in h for p in ("apoderado", "titular", "suplente", "telefono", "fono", "celular", "fecha")):
            continue
        valores = [f[j] for f in filas_datos if j < len(f) and f[j] not in (None, "")]
        if len(valores) < 5:
            continue
        ok = [v for v in valores if _parece_run(v)]
        if len(ok) / len(valores) < 0.85:
            continue
        unicos = len(set(a_texto(v) for v in ok)) / len(ok)
        if unicos < 0.95:
            continue
        if mejor is None or len(ok) > mejor[1]:
            mejor = (j, len(ok))
    return mejor[0] if mejor else None


def _buscar_curso_por_contenido(filas_datos, headers, usadas):
    n_cols = max((len(f) for f in filas_datos[:200]), default=0)
    for j in range(n_cols):
        if j in usadas:
            continue
        valores = [f[j] for f in filas_datos if j < len(f) and f[j] not in (None, "")]
        if len(valores) < 5:
            continue
        ok = [v for v in valores if _RE_CURSO.match(curso_clave(v))]
        if len(ok) / len(valores) >= 0.85:
            return j
    return None


# ---- corrimiento de columnas: algunos colegios insertan o borran celdas y los datos quedan bajo otro encabezado
def _es_nombre(v):
    s = a_texto(v).strip()
    return len(s) >= 5 and " " in s and "@" not in s and not any(c.isdigit() for c in s)


def _es_rut(v):
    d = re.sub(r"\D", "", a_texto(v))
    return 7 <= len(d) <= 10 and not re.search(r"[A-Za-z@]", a_texto(v).replace("K", "").replace("k", ""))


def _es_mail(v):
    return "@" in a_texto(v)


def _es_tel(v):
    return 8 <= len(re.sub(r"\D", "", a_texto(v))) <= 12 and "@" not in a_texto(v)


BLOQUES = {
    "apt": ("apt_nombre", "apt_rut", "apt_dv", "apt_telefono", "apt_nivel_educ", "apt_correo"),
    "aps": ("aps_nombre", "aps_rut", "aps_dv", "aps_telefono", "aps_nivel_educ", "aps_correo"),
}
_CHEQUEOS = {"nombre": _es_nombre, "rut": _es_rut, "telefono": _es_tel, "correo": _es_mail}


def _realinear_bloques(mapa, datos, informe, hoja):
    """Si los datos de un bloque (apoderado titular / suplente) están corridos 1-2 columnas respecto de sus encabezados,
    desplaza el bloque completo. Se decide por el CONTENIDO (nombre con espacios, RUT numérico, teléfono, correo)."""
    muestra = [f for f in datos if f and any(c not in (None, "") for c in f)][:300]
    if len(muestra) < 5:
        return
    n_cols = max(len(f) for f in muestra)
    for bloque, campos in BLOQUES.items():
        presentes = [c for c in campos if c in mapa]
        chequeados = [(c, _CHEQUEOS[c.split("_", 1)[1]]) for c in presentes if c.split("_", 1)[1] in _CHEQUEOS]
        if not chequeados:
            continue

        def puntaje(s):
            total = 0
            for c, fn in chequeados:
                j = mapa[c]["indice"] + s
                if 0 <= j < n_cols:
                    total += sum(1 for f in muestra if j < len(f) and f[j] not in (None, "") and fn(f[j]))
            return total / (len(muestra) * len(chequeados))
        puntajes = {s: puntaje(s) for s in (-2, -1, 0, 1, 2)}
        mejor = max(puntajes, key=puntajes.get)
        if mejor != 0 and puntajes[mejor] >= 0.25 and puntajes[mejor] > puntajes[0] + 0.15:
            for c in presentes:
                mapa[c] = dict(mapa[c], indice=mapa[c]["indice"] + mejor, metodo=f"corrido {mejor:+d}")
            informe.setdefault("desalineados", []).append({"hoja": hoja.strip(), "bloque": bloque, "desplazamiento": mejor})


def _hojas_candidatas(wb):
    """Todas las hojas con una fila de encabezados reconocible (los colegios pueden tener una hoja por nivel:
    pre-básica, básica, media). -> [(titulo, filas, deteccion)] en el orden del libro."""
    candidatas = []
    for ws in wb.worksheets:
        filas = [tuple(f) for f in ws.iter_rows(values_only=True)]
        det = _detectar_encabezado(filas)
        if det:
            candidatas.append((ws.title, filas, det))
    return candidatas


# ---------------------------------------------------------------- lectura
def leer_planilla(ruta, con_crudo=False):
    """-> (registros {clave: dict}, informe dict). No lanza excepciones por contenido del archivo.

    Lee TODAS las hojas de nómina del libro y las combina (un RUT repetido entre hojas se cuenta una vez)."""
    informe = {
        "archivo": str(ruta), "hoja": None, "hojas": [], "fila_encabezado": None, "columnas": {},
        "faltantes_criticos": [], "faltantes_opcionales": [], "no_reconocidas": [],
        "filas_total": 0, "filas_con_run": 0, "filas_sin_run_con_datos": 0,
        "duplicados": [], "dv_invalidos": [], "run_implausibles": [], "fechas_invalidas": 0,
        "utilizable": False, "motivo": "",
    }
    try:
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    except Exception as e:  # archivo corrupto, protegido, formato incorrecto
        informe["motivo"] = f"no se pudo abrir el archivo: {e}"
        return {}, informe
    try:
        candidatas = _hojas_candidatas(wb)
    finally:
        wb.close()
    if not candidatas:
        informe["motivo"] = "no se reconoció ninguna fila de encabezados con campos esperados"
        return {}, informe

    registros, vistos, crudo = {}, Counter(), []
    motivos = []
    for titulo, filas, det in candidatas:
        n_antes = len(registros)
        motivo = _procesar_hoja(titulo, filas, det, registros, vistos, crudo, con_crudo, informe)
        informe["hojas"].append({"hoja": titulo, "fila_encabezado": det[0] + 1, "alumnos_nuevos": len(registros) - n_antes,
                                 "motivo": motivo})
        if motivo:
            motivos.append(f"{titulo.strip()}: {motivo}")
    informe["hoja"] = ", ".join(h["hoja"].strip() for h in informe["hojas"] if h["alumnos_nuevos"] or not h["motivo"]) \
        or informe["hojas"][0]["hoja"]
    informe["duplicados"] = [c for c, n in vistos.items() if n > 1]
    if con_crudo:
        informe["filas_crudas"] = crudo
    informe["utilizable"] = bool(registros)
    if not registros:
        informe["motivo"] = "; ".join(motivos) or "se reconocieron columnas pero no hay filas con RUT"
    return registros, informe


def _procesar_hoja(titulo, filas, det, registros, vistos, crudo, con_crudo, informe):
    """Procesa una hoja y agrega sus alumnos a `registros`. -> motivo de descarte ('' si se pudo leer)."""
    i_enc, mapa, no_rec = det
    headers = filas[i_enc]
    datos = [f for f in filas[i_enc + 1:]]
    informe["filas_total"] += len(datos)

    usadas = {v["indice"] for v in mapa.values()}
    if "run" not in mapa:
        j = _buscar_run_por_contenido(datos, headers, usadas)
        if j is not None:
            mapa["run"] = {"indice": j, "encabezado": str(headers[j] or "(sin encabezado)"), "metodo": "contenido"}
            usadas.add(j)
    if "curso" not in mapa:
        j = _buscar_curso_por_contenido(datos, headers, usadas)
        if j is not None:
            mapa["curso"] = {"indice": j, "encabezado": str(headers[j] or "(sin encabezado)"), "metodo": "contenido"}
    _realinear_bloques(mapa, datos, informe, titulo)
    if informe["fila_encabezado"] is None:                # la primera hoja leída describe la estructura en el informe
        informe["fila_encabezado"] = i_enc + 1
        informe["columnas"] = mapa
        informe["no_reconocidas"] = no_rec
        criticos = [c.nombre for c in CAMPOS_PLANILLA if c.critico]
        informe["faltantes_criticos"] = [c for c in criticos if c not in mapa]
        esperados_opcionales = ("nombres", "apellido_paterno", "fecha_nacimiento", "sexo", "curso", "fecha_matricula",
                                "fecha_retiro", "se_retira", "calle", "comuna", "apt_nombre", "apt_rut", "apt_telefono")
        informe["faltantes_opcionales"] = [c for c in esperados_opcionales if c not in mapa]

    if "run" not in mapa:
        return "no se encontró la columna de RUT del estudiante (ni por encabezado ni por contenido)"
    if not any(c in mapa for c in MINIMO_PLANILLA_ALGUNO_DE):
        return "falta nombres y curso: la hoja no aporta datos utilizables"

    def val(fila, campo):
        info = mapa.get(campo)
        if not info or info["indice"] >= len(fila):
            return None
        return fila[info["indice"]]

    claves_json = claves_unicas(headers) if con_crudo else []
    for k, fila in enumerate(datos):
        if not fila or all(c in (None, "") for c in fila):
            continue
        if con_crudo:
            crudo.append(dict(_fila_cruda(fila, claves_json, val, k + i_enc + 2), hoja=titulo))
        primero = next((str(c) for c in fila if c not in (None, "")), "")
        if normtxt(primero).startswith("total"):
            continue
        rut = separar_rut(val(fila, "run"), val(fila, "dv"))
        if not rut["cuerpo"]:
            if any(val(fila, c) not in (None, "") for c in ("nombres", "apellido_paterno", "curso")):
                informe["filas_sin_run_con_datos"] += 1
            continue
        informe["filas_con_run"] += 1
        clave = rut["cuerpo"]
        vistos[clave] += 1
        if vistos[clave] > 1:
            continue                       # se conserva la primera aparición
        if rut["valido"] is False:
            informe["dv_invalidos"].append(clave)
        if rut["tipo"] == "RUN" and not rut["plausible"]:
            informe["run_implausibles"].append(clave)
        reg = _registro(fila, val, rut, k + i_enc + 2, informe)
        reg["hoja"] = titulo.strip()
        registros[clave] = reg
    return "" if any(r.get("hoja") == titulo.strip() for r in registros.values()) else "sin filas con RUT"


def _texto(v):
    t = a_texto(v)
    return "" if es_vacio(t) else t.strip()


def _registro(fila, val, rut, nro_fila_excel, informe):
    def fecha(campo):
        v = val(fila, campo)
        f = parsear_fecha(v)
        if v not in (None, "") and f is None:
            informe["fechas_invalidas"] += 1
        return f

    tipo_ens_txt = _texto(val(fila, "tipo_ensenanza"))
    m = re.match(r"\s*(\d+)\b", tipo_ens_txt)
    se_retira_txt = normtxt(val(fila, "se_retira"))
    f_retiro = fecha("fecha_retiro")
    retirado = se_retira_txt.startswith("si") or (f_retiro is not None)
    calle, numero, sector, comuna = (_texto(val(fila, c)) for c in ("calle", "numero", "sector", "comuna"))
    reg = {
        "origen": "planilla", "fila_excel": nro_fila_excel,
        "run_tipo": rut["tipo"], "dv": rut["dv"], "dv_valido": rut["valido"],
        "nombres": _texto(val(fila, "nombres")),
        "apellido_paterno": _texto(val(fila, "apellido_paterno")),
        "apellido_materno": _texto(val(fila, "apellido_materno")),
        "sexo": normalizar_sexo(val(fila, "sexo")),
        "fecha_nacimiento": fecha("fecha_nacimiento"),
        "nacionalidad": _texto(val(fila, "nacionalidad")),
        "nombre_social": _texto(val(fila, "nombre_social")),
        "identidad_genero": _texto(val(fila, "identidad_genero")),
        "pueblo_originario": _texto(val(fila, "pueblo_originario")),
        "calle": calle, "numero": numero, "sector": sector, "comuna": comuna,
        "domicilio": " ".join(x for x in (calle, numero, sector, comuna) if x),
        "tipo_ensenanza_cod": int(m.group(1)) if m else None,
        "curso": _texto(val(fila, "curso")),
        "sede": _texto(val(fila, "sede")), "correo_estudiante": _texto(val(fila, "correo_estudiante")).lower(),
        "n_matricula_planilla": _texto(val(fila, "n_matricula")),   # contador de filas; solo informativo
        "fecha_matricula": fecha("fecha_matricula"),
        "retirado": retirado, "fecha_retiro": f_retiro,
        "motivo_retiro": _texto(val(fila, "motivo_retiro")),
    }
    for p in ("apt", "aps"):
        r = separar_rut(val(fila, f"{p}_rut"), val(fila, f"{p}_dv"))
        reg[f"{p}_nombre"] = _texto(val(fila, f"{p}_nombre"))
        reg[f"{p}_rut"] = r["cuerpo"]
        reg[f"{p}_telefono"] = _texto(val(fila, f"{p}_telefono"))
        reg[f"{p}_correo"] = _texto(val(fila, f"{p}_correo")).lower()
        reg[f"{p}_nivel_educ"] = _texto(val(fila, f"{p}_nivel_educ"))
    for campo in [c.nombre for c in CAMPOS_PLANILLA if c.nombre.startswith("salud_")]:
        reg[campo] = _texto(val(fila, campo))
    return reg

def _fila_cruda(fila, claves, val, nro_fila):
    """Fila original (todas las celdas no vacías, con su encabezado) + campos clave normalizados."""
    datos = {claves[j]: a_json(c) for j, c in enumerate(fila) if j < len(claves) and c not in (None, "")}
    rut = separar_rut(val(fila, "run"), val(fila, "dv"))
    m = re.match(r"\s*(\d+)\b", a_texto(val(fila, "tipo_ensenanza")))
    return {
        "nro_fila": nro_fila, "datos": datos,
        "norm": {
            "run_raw": a_texto(val(fila, "run")), "run_norm": rut["cuerpo"],
            "nombres": a_texto(val(fila, "nombres")), "apellido_paterno": a_texto(val(fila, "apellido_paterno")),
            "apellido_materno": a_texto(val(fila, "apellido_materno")),
            "sexo": normalizar_sexo(val(fila, "sexo")),
            "fecha_nacimiento": parsear_fecha(val(fila, "fecha_nacimiento")),
            "cod_ensenanza": int(m.group(1)) if m else None, "cod_grado": None,
            "curso": a_texto(val(fila, "curso")), "letra_curso": None,
            "fecha_incorporacion": parsear_fecha(val(fila, "fecha_matricula")),
            "fecha_retiro": parsear_fecha(val(fila, "fecha_retiro")),
            "estado": a_texto(val(fila, "se_retira")), "rbd": None, "anio": None,
        },
    }
