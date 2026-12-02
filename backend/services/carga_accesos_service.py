"""Carga masiva de accesos de colegio desde planilla (Excel o CSV).

Uso: UATP o TI descargan la plantilla, la completan con lo que piden los directores y la suben.
Primero se VALIDA (vista previa, no escribe nada). Luego se APLICA. Cada fila se aplica con
las mismas funciones y reglas del alta individual (crear_acceso / actualizar_acceso /
cambiar_estado_acceso), así que la carga masiva no puede saltarse ninguna validación.
Las filas con error se informan y no se aplican; las demás sí.

Columnas (la fila 1 es el encabezado; el orden no importa):
  correo     correo institucional @slepvalparaiso.cl (obligatorio)
  rbd        RBD del establecimiento, ej. 1520 (obligatorio)
  rol        Director/a | Matriculador | Visualizador colegio | Profesor jefe (obligatorio; también
             se aceptan los valores internos Colegio / Visualizador_Colegio / Docente_Jefe)
  cursos     opcional; varios separados por ';' (ej. "8° Básico A; 8° Básico B").
             Solo Matriculador y Docente_Jefe. Docente_Jefe exige al menos uno.
  anio       año de los cursos (obligatorio si hay cursos)
  principal  SI/NO (opcional; marca al director/a principal)
  activo     SI/NO (opcional; NO desactiva un acceso existente). Por defecto SI.
"""
import csv
import io
import unicodedata

from fastapi import HTTPException

import roles
from services import admin_usuarios_service as adm

MAX_FILAS = 500
COLUMNAS = ["correo", "rbd", "rol", "cursos", "anio", "principal", "activo"]
OBLIGATORIAS = ["correo", "rbd", "rol"]


def _clave_col(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().strip().lower()
    return {"ano": "anio", "año": "anio", "email": "correo", "correo institucional": "correo",
            "perfil": "rol", "curso": "cursos", "es_principal": "principal", "director": "principal"}.get(t, t)


def _si_no(valor, defecto):
    t = _clave_col(valor)
    if t in ("", "none", "nan"):
        return defecto
    if t in ("si", "s", "1", "true", "x", "yes"):
        return True
    if t in ("no", "n", "0", "false"):
        return False
    raise ValueError(f"valor «{valor}» no es SI/NO")


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    t = str(valor).strip()
    return "" if t.lower() in ("none", "nan") else t


def leer_planilla(contenido: bytes, nombre_archivo: str) -> list:
    """Devuelve [{fila, correo, rbd, ...}] con claves normalizadas. 422 si el archivo no sirve."""
    nombre = (nombre_archivo or "").lower()
    filas = []
    if nombre.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        try:
            libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        except Exception:
            raise HTTPException(status_code=422, detail="No se pudo leer el Excel. Use la plantilla descargada.")
        hoja = libro["Accesos"] if "Accesos" in libro.sheetnames else libro.worksheets[0]
        datos = list(hoja.iter_rows(values_only=True))
    elif nombre.endswith(".csv"):
        texto = contenido.decode("utf-8-sig", errors="replace")
        delim = ";" if texto.count(";") > texto.count(",") else ","
        datos = list(csv.reader(io.StringIO(texto), delimiter=delim))
    else:
        raise HTTPException(status_code=422, detail="Formato no soportado: suba un .xlsx o .csv.")
    if not datos:
        raise HTTPException(status_code=422, detail="La planilla está vacía.")
    encabezado = [_clave_col(c) for c in datos[0]]
    faltan = [c for c in OBLIGATORIAS if c not in encabezado]
    if faltan:
        raise HTTPException(status_code=422, detail=f"Faltan columnas en la planilla: {', '.join(faltan)}.")
    for n, valores in enumerate(datos[1:], start=2):
        registro = {col: _texto(valores[i]) if i < len(valores) else "" for i, col in enumerate(encabezado) if col in COLUMNAS}
        if not any(registro.values()):
            continue
        registro["fila"] = n
        filas.append(registro)
    if not filas:
        raise HTTPException(status_code=422, detail="La planilla no tiene filas con datos.")
    if len(filas) > MAX_FILAS:
        raise HTTPException(status_code=413, detail=f"Máximo {MAX_FILAS} filas por carga; divida la planilla.")
    return filas


def _cursos_de(registro) -> list:
    texto = registro.get("cursos") or ""
    cursos = [c.strip() for c in texto.replace("\n", ";").split(";") if c.strip()]
    if not cursos:
        return []
    try:
        anio = int(float(registro.get("anio")))
    except (TypeError, ValueError):
        raise ValueError("falta el año (columna anio) de los cursos")
    return [{"anio": anio, "curso": c} for c in cursos]


def _detalle(e: Exception) -> str:
    return e.detail if isinstance(e, HTTPException) else str(e)


def _planificar(cur, actor: dict, filas: list) -> list:
    """Valida cada fila contra la BD sin escribir. Devuelve el plan con acción o error."""
    cur.execute("SELECT id_establecimiento, rbd, nombre FROM establecimiento")
    por_rbd = {str(r[1]).strip().upper(): (r[0], r[2]) for r in cur.fetchall()}
    vistos = {}
    plan = []
    for reg in filas:
        item = {"fila": reg["fila"], "correo": reg.get("correo", ""), "rbd": reg.get("rbd", ""),
                "rol": reg.get("rol", ""), "cursos": reg.get("cursos", "")}
        try:
            correo = adm.normalizar_correo(reg.get("correo"))
            item["correo"] = correo
            est = por_rbd.get(reg.get("rbd", "").strip().upper())
            if not est:
                raise ValueError(f"RBD «{reg.get('rbd')}» no existe en el sistema")
            id_est, nombre_est = est
            item["establecimiento"] = nombre_est
            rol = adm.validar_rol_colegio(actor.get("rol"), reg.get("rol"))
            item["rol"] = rol
            cursos = _cursos_de(reg)
            activo = _si_no(reg.get("activo"), True)
            principal = _si_no(reg.get("principal"), None)
            clave = (correo, id_est)
            if clave in vistos:
                raise ValueError(f"correo y RBD repetidos (también en la fila {vistos[clave]})")
            vistos[clave] = reg["fila"]

            cur.execute("SELECT rol FROM usuario WHERE lower(email_institucional) = %s", (correo,))
            fu = cur.fetchone()
            adm.validar_correo_no_es_slep(fu[0] if fu else None)
            cur.execute("SELECT id, rol, es_principal, activo FROM acceso_establecimiento "
                        "WHERE lower(correo) = %s AND id_establecimiento = %s", (correo, id_est))
            existente = cur.fetchone()
            if cursos:
                adm.validar_cursos_para_rol(rol, cursos)
                adm.resolver_cursos(cursos, adm._cursos_existentes(cur, id_est, {c["anio"] for c in cursos}))
            elif rol == roles.DOCENTE_JEFE and not (existente and adm._total_cursos(cur, existente[0])):
                raise ValueError("el profesor jefe debe tener al menos un curso (columnas cursos y anio)")

            if not existente:
                if not activo:
                    raise ValueError("activo=NO para un acceso que no existe: no hay nada que desactivar")
                item["accion"] = "crear"
            else:
                item["id_acceso"] = existente[0]
                rol_actual = roles.canonico(existente[1]) or existente[1]
                if not activo:
                    item["accion"] = "desactivar" if existente[3] else "sin cambios"
                else:
                    cambios = []
                    if not existente[3]:
                        cambios.append("reactivar")
                    if rol_actual != rol:
                        cambios.append(f"rol {rol_actual} → {rol}")
                    if principal is not None and bool(existente[2]) != principal:
                        cambios.append("principal")
                    if cursos:
                        cambios.append("cursos")
                    item["accion"] = ("actualizar: " + ", ".join(cambios)) if cambios else "sin cambios"
            item.update({"_id_est": id_est, "_rol": rol, "_cursos": cursos, "_activo": activo,
                         "_principal": principal, "_existe": bool(existente),
                         "_reactivar": bool(existente) and not existente[3] and activo})
        except (HTTPException, ValueError) as e:
            item["accion"] = "error"
            item["error"] = _detalle(e)
        plan.append(item)
    return plan


def _publico(item: dict) -> dict:
    return {k: v for k, v in item.items() if not k.startswith("_")}


def _resumen(plan: list) -> dict:
    r = {"total": len(plan), "crear": 0, "actualizar": 0, "desactivar": 0, "sin_cambios": 0, "errores": 0}
    for i in plan:
        a = i.get("accion", "")
        if a == "error":
            r["errores"] += 1
        elif a == "crear":
            r["crear"] += 1
        elif a == "desactivar":
            r["desactivar"] += 1
        elif a == "sin cambios":
            r["sin_cambios"] += 1
        else:
            r["actualizar"] += 1
    return r


def procesar(actor: dict, contenido: bytes, nombre_archivo: str, aplicar: bool) -> dict:
    filas = leer_planilla(contenido, nombre_archivo)
    plan = adm._con_conexion(lambda cur: _planificar(cur, actor, filas))
    if aplicar:
        for item in plan:
            accion = item.get("accion", "")
            if accion in ("error", "sin cambios"):
                continue
            try:
                if accion == "crear":
                    datos = {"correo": item["correo"], "id_establecimiento": item["_id_est"], "rol": item["_rol"],
                             "es_principal": bool(item["_principal"]), "cursos": item["_cursos"]}
                    item["id_acceso"] = adm.crear_acceso(actor, datos)["id"]
                elif accion == "desactivar":
                    adm.cambiar_estado_acceso(actor, item["id_acceso"], False)
                else:
                    if item["_reactivar"]:
                        adm.cambiar_estado_acceso(actor, item["id_acceso"], True)
                    datos = {"rol": item["_rol"], "es_principal": item["_principal"],
                             "cursos": item["_cursos"] or None, "anios_vaciar": []}
                    adm.actualizar_acceso(actor, item["id_acceso"], datos)
                item["aplicado"] = True
            except HTTPException as e:
                item["aplicado"] = False
                item["error"] = e.detail
                item["accion"] = "error"
    salida = [_publico(i) for i in plan]
    return {"aplicado": aplicar, "resumen": _resumen(plan), "filas": salida}


def generar_plantilla(actor: dict) -> bytes:
    """Excel con hoja 'Accesos' (encabezado + ejemplos) e 'Instrucciones' (roles y RBD válidos)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    colegios = adm._con_conexion(lambda cur: (cur.execute(
        "SELECT rbd, nombre FROM establecimiento ORDER BY rbd"), cur.fetchall())[1])
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Accesos"
    hoja.append(COLUMNAS)
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="25306B")
    ejemplos = [
        ["directora@slepvalparaiso.cl", "1520", "Director/a", "", "", "SI", "SI"],
        ["nombre.apellido@slepvalparaiso.cl", "1520", "Matriculador", "", "", "NO", "SI"],
        ["profesor.jefe@slepvalparaiso.cl", "1520", "Profesor jefe", "8° Básico A", "2027", "NO", "SI"],
    ]
    for e in ejemplos:
        hoja.append(e)
    for col, ancho in zip("ABCDEFG", (38, 8, 22, 34, 8, 10, 8)):
        hoja.column_dimensions[col].width = ancho

    ins = libro.create_sheet("Instrucciones")
    lineas = [
        ["Carga masiva de accesos de colegio — RGM SLEP Valparaíso"],
        [""],
        ["1. Complete la hoja «Accesos»: una fila por persona y establecimiento. Borre las filas de ejemplo."],
        ["2. correo: institucional @slepvalparaiso.cl. rbd: RBD del colegio (ver tabla abajo)."],
        ["3. rol: uno de los perfiles de la tabla. Los perfiles de nivel central (SLEP) no se cargan aquí."],
        ["4. cursos: solo para Matriculador y Docente_Jefe; varios separados por ';'. Escriba el curso como"],
        ["   aparece en el sistema (ej. 8° Básico A). Indique el año en la columna anio."],
        ["5. principal: SI solo para el director/a. activo: NO desactiva un acceso existente."],
        ["6. Suba el archivo en «Usuarios y perfiles» → «Carga masiva». Primero verá una vista previa;"],
        ["   nada se guarda hasta que presione «Aplicar». Las filas con error no se aplican."],
        [""],
        ["Perfil", "Qué puede hacer"],
    ]
    for l in lineas:
        ins.append(l)
    ins.append(["(en la columna rol puede escribir el nombre visible o el valor interno; ambos sirven)"])
    for r in roles.ROLES_COLEGIO_ASIGNABLES:
        ins.append([f"{roles.etiqueta_rol(r)}  ({r})", roles.descripcion_rol(r)])
    ins.append([""])
    ins.append(["RBD", "Establecimiento"])
    for rbd, nombre in colegios:
        ins.append([str(rbd), nombre])
    ins.column_dimensions["A"].width = 24
    ins.column_dimensions["B"].width = 80
    ins["A1"].font = Font(bold=True, size=13)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
