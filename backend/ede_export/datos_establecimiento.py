"""Datos del local del establecimiento que el RGM no tiene (dirección, teléfono, correo, web, jornada, sostenedor).
Se leen de un JSON aparte (fuera del repo). Faltantes = error con lista, salvo --relleno-validador, que usa valores
marcados como PLACEHOLDER y los lista en el informe para que nadie los confunda con datos reales."""
import json

from .referencias import comuna_por_nombre, lista_oficial
from .validaciones import normalizar_telefono_e164, validar_email

SOSTENEDOR_DEFECTO = "SLEP Valparaíso"

# Valores usados solo con --relleno-validador (no son datos reales del colegio).
RELLENO = {
    "jornada": "Mañana",
    "direccion.calle": "SIN INFORMACION",
    "direccion.numero": "S/N",
    "direccion.depto": "S/N",
    "direccion.edificio": "S/N",
    "direccion.ciudad": "Valparaíso",
    "direccion.comuna": "Valparaíso",
    "direccion.codigo_postal": "0000000",
    "direccion.latitud": "-33.0458",
    "direccion.longitud": "-71.6197",
    "telefono_principal": "+56320000000",
    "telefono_administrativo": "+56320000000",
    "correo": "sin.informacion@example.cl",
    "sitio_web": "https://www.example.cl",
}

CAMPOS_DIRECCION = ["calle", "numero", "depto", "edificio", "ciudad", "comuna", "codigo_postal", "latitud", "longitud"]


def _plano(datos: dict) -> dict:
    """Aplana {'direccion': {'calle': ..}} -> {'direccion.calle': ..} (solo valores no vacíos)."""
    plano = {}
    for k, v in (datos or {}).items():
        if k == "direccion" and isinstance(v, dict):
            for kk, vv in v.items():
                if vv not in (None, ""):
                    plano[f"direccion.{kk}"] = str(vv).strip()
        elif v not in (None, ""):
            plano[k] = str(v).strip()
    return plano


def cargar_json(ruta: str) -> dict:
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def resolver(datos, relleno: bool):
    """-> (plano, faltantes, rellenados, invalidos). `plano` incluye 'sostenedor' y todas las claves requeridas
    (si falta alguna y no hay relleno, queda ausente y figura en `faltantes`)."""
    plano = _plano(datos)
    plano.setdefault("sostenedor", SOSTENEDOR_DEFECTO)
    invalidos = []
    # valores presentes pero inválidos se tratan como faltantes (no se envían datos mal formados)
    if "jornada" in plano and plano["jornada"] not in lista_oficial("jornadasList"):
        invalidos.append("jornada"); del plano["jornada"]
    for k in ("telefono_principal", "telefono_administrativo"):
        if k in plano:
            e164 = normalizar_telefono_e164(plano[k])
            if e164:
                plano[k] = e164
            else:
                invalidos.append(k); del plano[k]
    if "correo" in plano and not validar_email(plano["correo"]):
        invalidos.append("correo"); del plano["correo"]
    if "sitio_web" in plano and not plano["sitio_web"].lower().startswith(("http://", "https://")):
        plano["sitio_web"] = "https://" + plano["sitio_web"]
    if "direccion.comuna" in plano and not comuna_por_nombre(plano["direccion.comuna"]):
        invalidos.append("direccion.comuna"); del plano["direccion.comuna"]
    # el teléfono administrativo cae al principal si solo hay uno
    if "telefono_administrativo" not in plano and "telefono_principal" in plano:
        plano["telefono_administrativo"] = plano["telefono_principal"]
    requeridos = [k for k in RELLENO if k not in ("direccion.edificio",)] + ["direccion.edificio"]
    faltantes = [k for k in requeridos if k not in plano]
    rellenados = []
    if relleno:
        for k in faltantes:
            plano[k] = RELLENO[k]
            rellenados.append(k)
        faltantes = []
    return plano, faltantes, rellenados, invalidos
