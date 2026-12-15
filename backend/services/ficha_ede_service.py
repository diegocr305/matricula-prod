"""Campos de la ficha exigidos por la Circular 0030 / mapeo EDE (lectura y escritura por NOMBRE de columna).

Separado de estudiante_service.py a propósito: allí las consultas se leen por posición y agregar
columnas es frágil. Aquí se usan columnas nombradas y validación contra catalogos_ede.

Padre y madre: se guardan como personas en la tabla apoderado (estudiante.id_padre / id_madre).
Son obligatorios salvo que se marque "No se cuenta con datos" (sin_datos_padre / sin_datos_madre).
La auditoría la hace el trigger de la BD (auditoria_registro).
"""
import re

from fastapi import HTTPException
from services import identidad_persona as identidad

from catalogos_ede import (IDENTIDADES_GENERO, NIVELES_EDUCACIONALES, PUEBLOS_ORIGINARIOS, SIN_PUEBLO,
                           VIVE_CON)
from services.utils import normalizar_rut, exigir_run_valido

CAMPOS_ESTUDIANTE = ("nombre_social", "identidad_genero", "nacionalidad", "pueblo_originario",
                     "region_nacimiento", "ciudad_nacimiento", "vive_con")
CAMPOS_PERSONA = ("rut", "nombres", "apellido_paterno", "apellido_materno", "domicilio", "telefono",
                  "correo", "nivel_educacional")
_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _txt(v, largo=None):
    v = (str(v).strip() if v is not None else "") or None
    return v[:largo] if v and largo else v


def validar(f: dict) -> list:
    """Errores de validación (lista vacía = OK). Lógica pura, sin BD."""
    errores = []
    if f.get("identidad_genero") and f["identidad_genero"] not in IDENTIDADES_GENERO:
        errores.append("Identidad de género no válida.")
    if f.get("pueblo_originario") and f["pueblo_originario"] not in PUEBLOS_ORIGINARIOS + [SIN_PUEBLO]:
        errores.append("Pueblo originario no válido.")
    if f.get("vive_con") and f["vive_con"] not in VIVE_CON:
        errores.append("'Con quién vive' no válido.")
    for clave in ("nivel_educacional_apoderado", "nivel_educacional_suplente"):
        if f.get(clave) and f[clave] not in NIVELES_EDUCACIONALES:
            errores.append("Nivel educacional del apoderado no válido.")
    for rol, etiqueta in (("padre", "del padre"), ("madre", "de la madre")):
        # Solo se exige si el cliente gestiona esa sección (envía la persona o la casilla).
        if f.get(f"sin_datos_{rol}") or f.get(f"{rol}_es") in ("titular", "suplente") \
                or (rol not in f and f"sin_datos_{rol}" not in f):
            continue
        p = f.get(rol) or {}
        if not (_txt(p.get("nombres")) and _txt(p.get("apellido_paterno"))):
            errores.append(f"Ingrese nombre y apellido {etiqueta}, o marque 'No se cuenta con datos {etiqueta}'.")
            continue
        if not (_txt(p.get("telefono")) or _txt(p.get("correo")) or _txt(p.get("domicilio"))):
            errores.append(f"Ingrese al menos un dato de contacto {etiqueta} (teléfono, correo o domicilio).")
        if _txt(p.get("correo")) and not _CORREO.match(p["correo"].strip()):
            errores.append(f"El correo {etiqueta} no tiene un formato válido.")
        if p.get("nivel_educacional") and p["nivel_educacional"] not in NIVELES_EDUCACIONALES:
            errores.append(f"Nivel educacional {etiqueta} no válido.")
    return errores


def _persona(cur, id_apoderado):
    if not id_apoderado:
        return None
    cur.execute("""SELECT rut_pasaporte, nombres, apellido_paterno, apellido_materno, domicilio, telefono,
                          correo_electronico, nivel_educacional FROM matriculas.apoderado WHERE id_apoderado = %s""",
                (id_apoderado,))
    r = cur.fetchone()
    if not r:
        return None
    rut = r[0] if not str(r[0]).startswith("PEND-") else None
    return dict(zip(CAMPOS_PERSONA, (rut,) + tuple(r[1:])))


def leer(cur, id_estudiante) -> dict:
    cur.execute(f"""SELECT {', '.join(CAMPOS_ESTUDIANTE)}, id_padre, id_madre, sin_datos_padre, sin_datos_madre,
                           id_apoderado_principal, id_apoderado_suplente
                    FROM matriculas.estudiante WHERE id_estudiante = %s""", (id_estudiante,))
    r = cur.fetchone()
    if not r:
        return {}
    n = len(CAMPOS_ESTUDIANTE)
    datos = dict(zip(CAMPOS_ESTUDIANTE, r[:n]))
    id_padre, id_madre, sin_p, sin_m, id_ap, id_as = r[n:]
    niveles = {}
    for clave, i in (("nivel_educacional_apoderado", id_ap), ("nivel_educacional_suplente", id_as)):
        p = _persona(cur, i)
        niveles[clave] = p["nivel_educacional"] if p else None
    def es(id_p):
        return "titular" if id_p and id_p == id_ap else "suplente" if id_p and id_p == id_as else None
    return {**datos, **niveles, "sin_datos_padre": sin_p, "sin_datos_madre": sin_m,
            "padre_es": es(id_padre), "madre_es": es(id_madre),
            "padre_igual_madre": bool(id_padre and id_padre == id_madre),
            "padre": _persona(cur, id_padre), "madre": _persona(cur, id_madre)}


def _guardar_persona(cur, id_actual, p: dict, run_alumno: str, sufijo: str, id_estudiante=None):
    """Crea o actualiza la persona (padre/madre). Solo escribe los campos que vienen con valor."""
    rut = normalizar_rut(p.get("rut")) if _txt(p.get("rut")) else None
    id_persona = id_actual
    if rut:
        cur.execute("SELECT id_apoderado FROM matriculas.apoderado WHERE rut_pasaporte = %s", (rut,))
        fila = cur.fetchone()
        if fila:
            id_persona = fila[0]
        else:
            # Solo RUT nuevos: los ya existentes (históricos) no se rechazan.
            exigir_run_valido(rut, 'del padre' if sufijo == 'P' else 'de la madre')
    valores = {
        "nombres": _txt(p.get("nombres"), 100), "apellido_paterno": _txt(p.get("apellido_paterno"), 100),
        "apellido_materno": _txt(p.get("apellido_materno"), 100), "domicilio": _txt(p.get("domicilio"), 255),
        "telefono": _txt(p.get("telefono"), 20), "correo_electronico": _txt(p.get("correo"), 100),
        "nivel_educacional": _txt(p.get("nivel_educacional"), 40),
    }
    # RUN nuevo distinto del de la persona vinculada: si esa fila la comparte otro
    # estudiante (o es el apoderado titular/suplente), se crea una persona nueva en vez de
    # cambiarle el RUN y el nombre a la fila compartida.
    if (id_persona and id_persona == id_actual and rut and not identidad.mismo_rut(cur, id_persona, rut)
            and (id_estudiante is None or identidad.persona_compartida(cur, id_persona, id_estudiante))):
        id_persona = None
    if id_persona:
        cambios = {k: v for k, v in valores.items() if v}
        if id_persona != id_actual:
            # Persona ya registrada con ese RUN (de otro estudiante): no se renombra.
            identidad.verificar_identidad(cur, id_persona, valores["nombres"], valores["apellido_paterno"],
                                          valores["apellido_materno"], 'del padre' if sufijo == 'P' else 'de la madre')
            for k in ("nombres", "apellido_paterno", "apellido_materno"):
                cambios.pop(k, None)
        if rut:
            cambios["rut_pasaporte"] = rut
        if cambios:
            sets = ", ".join(f"{k} = %s" for k in cambios)
            cur.execute(f"UPDATE matriculas.apoderado SET {sets} WHERE id_apoderado = %s",
                        (*cambios.values(), id_persona))
        return id_persona
    cuerpo = re.sub(r"[^0-9K]", "", (run_alumno or "").upper())[:-1] or "0"
    rut_guardar = rut or f"PEND-{cuerpo}-{sufijo}"[:20]
    cur.execute("""INSERT INTO matriculas.apoderado (rut_pasaporte, nombres, apellido_paterno, apellido_materno,
                       domicilio, telefono, correo_electronico, nivel_educacional, relacion_estudiante)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (rut_pasaporte) DO UPDATE SET nombres = EXCLUDED.nombres
                   RETURNING id_apoderado""",
                (rut_guardar, valores["nombres"], valores["apellido_paterno"], valores["apellido_materno"],
                 valores["domicilio"] or "Sin registro", valores["telefono"], valores["correo_electronico"],
                 valores["nivel_educacional"], "Padre" if sufijo == "P" else "Madre"))
    return cur.fetchone()[0]


def exigir_padre_distinto_madre(id_padre, id_madre):
    """El padre y la madre son personas distintas: 422 si ambos apuntan a la misma fila."""
    if id_padre and id_madre and id_padre == id_madre:
        raise HTTPException(status_code=422, detail="El padre y la madre no pueden ser la misma persona. "
                            "Revise quién es el padre y quién es la madre, o marque \"No se cuenta con datos\".")


def parentesco_incompatible(rol: str, parentesco) -> bool:
    """True si el parentesco declarado de la persona contradice el rol (una Madre no es el padre y viceversa)."""
    p = (str(parentesco or "")).strip().lower()
    return (rol == "padre" and p == "madre") or (rol == "madre" and p == "padre")


def _exigir_parentesco_compatible(cur, rol: str, vinculo: str, id_vinc):
    cur.execute("SELECT relacion_estudiante FROM matriculas.apoderado WHERE id_apoderado = %s", (id_vinc,))
    fila = cur.fetchone()
    if fila and parentesco_incompatible(rol, fila[0]):
        raise HTTPException(status_code=422, detail=f"El apoderado {vinculo} figura como {str(fila[0]).strip()}: "
                            f"no puede registrarse como {rol}. Elija \"Otra persona\" o \"No se cuenta con datos\".")


def guardar(cur, id_estudiante, run_alumno, f: dict):
    """Valida y guarda la ficha EDE dentro de la transacción del llamador (no hace commit)."""
    errores = validar(f)
    if errores:
        raise HTTPException(status_code=422, detail=" ".join(errores))
    cur.execute("SELECT id_padre, id_madre, id_apoderado_principal, id_apoderado_suplente "
                "FROM matriculas.estudiante WHERE id_estudiante = %s", (id_estudiante,))
    id_padre, id_madre, id_ap, id_as = cur.fetchone()
    nuevos = {}
    for rol, id_actual, sufijo in (("padre", id_padre, "P"), ("madre", id_madre, "M")):
        vinculo = f.get(f"{rol}_es")
        if f.get(f"sin_datos_{rol}"):
            nuevos[f"id_{rol}"] = None
        elif vinculo in ("titular", "suplente"):
            id_vinc = id_ap if vinculo == "titular" else id_as
            if not id_vinc:
                raise HTTPException(status_code=422, detail=f"No hay apoderado {vinculo} registrado para vincular como {rol}.")
            _exigir_parentesco_compatible(cur, rol, vinculo, id_vinc)
            nuevos[f"id_{rol}"] = id_vinc
        elif f.get(rol):
            # "Otra persona": nunca se escribe sobre la fila del titular o del suplente.
            base = None if id_actual in (id_ap, id_as) else id_actual
            nuevos[f"id_{rol}"] = _guardar_persona(cur, base, f[rol], run_alumno, sufijo, id_estudiante)
            if nuevos[f"id_{rol}"] in (id_ap, id_as):   # el RUT tipeado es el del titular o suplente
                _exigir_parentesco_compatible(cur, rol, "titular" if nuevos[f"id_{rol}"] == id_ap else "suplente",
                                              nuevos[f"id_{rol}"])
        if f"sin_datos_{rol}" in f:
            nuevos[f"sin_datos_{rol}"] = bool(f[f"sin_datos_{rol}"])
    if "id_padre" in nuevos or "id_madre" in nuevos:
        exigir_padre_distinto_madre(nuevos.get("id_padre", id_padre), nuevos.get("id_madre", id_madre))
    for c in CAMPOS_ESTUDIANTE:   # solo los campos que vienen en la petición
        if c in f:
            nuevos[c] = _txt(f.get(c), 150)
    if not nuevos:
        return
    sets = ", ".join(f"{k} = %s" for k in nuevos)
    cur.execute(f"UPDATE matriculas.estudiante SET {sets}, fecha_actualizacion = now() WHERE id_estudiante = %s",
                (*nuevos.values(), id_estudiante))
    for clave, i in (("nivel_educacional_apoderado", id_ap), ("nivel_educacional_suplente", id_as)):
        if i and f.get(clave):
            cur.execute("UPDATE matriculas.apoderado SET nivel_educacional = %s WHERE id_apoderado = %s", (f[clave], i))
