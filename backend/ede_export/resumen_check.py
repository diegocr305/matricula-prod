"""Resumen del LOG del `check` del contenedor oficial edemineduc/etl.

Lee el `*_LOG.txt` (una línea JSON por evento) y entrega, por función `fnXXX`:
estado (aprobado / rechazado / sin_datos / no_ejecutada), los motivos agregados con conteo
y la cantidad de personas afectadas. NUNCA copia RUN, IPE ni ids de persona: solo conteos.

Uso:
    python -m ede_export.resumen_check <ruta al *_LOG.txt> [--salida resumen_check.json]
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Mensajes con diccionario {personId: [motivos]} (fn2EA, fn4FA, ...)
_RE_DICT_MOTIVOS = re.compile(r"^(?P<titulo>[^{]*?):\s*(?P<dic>\{.*\})\s*$", re.DOTALL)
_RE_RUN = re.compile(r"\b\d{1,9}-[\dKk]\b")
_RE_FN = re.compile(r"^fn[0-9A-Fa-f]{3}$")


def _estado_final(mensaje: str) -> dict[str, bool] | None:
    """Interpreta el diccionario final {'fn2FA': True, ...} que escribe checkSQLiteEDE."""
    try:
        dato = ast.literal_eval(mensaje)
    except (ValueError, SyntaxError):
        return None
    if isinstance(dato, dict) and dato and all(_RE_FN.match(str(k)) for k in dato):
        return {str(k): bool(v) for k, v in dato.items()}
    return None


def _anonimizar(mensaje: str) -> tuple[str, int]:
    """Quita listas/tuplas con datos personales; devuelve (texto genérico, cantidad de afectados)."""
    afectados = len(_RE_RUN.findall(mensaje))
    texto = re.split(r"[\[\(\{]", mensaje, maxsplit=1)[0].strip(" :")
    return (texto or mensaje[:120]), afectados


def parsear_log(texto: str) -> dict:
    """Devuelve {'funciones': {fn: {...}}, 'totales': {...}} a partir del texto del LOG."""
    final: dict[str, bool] | None = None
    por_fn: dict[str, dict] = defaultdict(lambda: {"s_datos": False, "rechazado": False, "mensajes": Counter(),
                                                    "afectados": 0, "motivos": Counter(), "personas_con_error": 0})
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea.startswith("{"):
            continue
        try:
            ev = json.loads(linea)
        except json.JSONDecodeError:
            continue
        modulo = str(ev.get("module", ""))
        mensaje = str(ev.get("message", ""))
        if modulo == "checkSQLiteEDE":
            est = _estado_final(mensaje)
            if est:
                final = est
            continue
        if not _RE_FN.match(modulo) or re.search(r"iniciando|finalizando", mensaje):
            continue
        info = por_fn[modulo]
        if mensaje.strip() == "S/Datos":
            info["s_datos"] = True
        elif mensaje.strip() == "Rechazado":
            info["rechazado"] = True
        else:
            m = _RE_DICT_MOTIVOS.match(mensaje)
            dic = None
            if m:
                try:
                    dic = ast.literal_eval(m.group("dic"))
                except (ValueError, SyntaxError):
                    dic = None
            if isinstance(dic, dict):
                info["personas_con_error"] = max(info["personas_con_error"], len(dic))
                for motivos in dic.values():
                    for mot in (motivos if isinstance(motivos, (list, tuple)) else [motivos]):
                        info["motivos"][str(mot)] += 1
            elif ev.get("levelname") == "ERROR":
                texto_gen, afectados = _anonimizar(mensaje)
                info["mensajes"][texto_gen] += 1
                info["afectados"] = max(info["afectados"], afectados)

    funciones: dict[str, dict] = {}
    for fn in sorted(set(final or {}) | set(por_fn)):
        info = por_fn.get(fn)
        ok = (final or {}).get(fn)
        if ok is None:
            estado = "no_ejecutada"
        elif ok:
            estado = "aprobado"
        elif info and info["rechazado"]:
            estado = "rechazado"
        else:
            estado = "sin_datos"
        item = {"estado": estado, "vacuo": bool(ok and info and info["s_datos"])}
        if info:
            if info["motivos"]:
                item["motivos"] = dict(info["motivos"].most_common())
                item["personas_con_error"] = info["personas_con_error"]
            if info["mensajes"]:
                item["mensajes"] = dict(info["mensajes"])
            if info["afectados"]:
                item["afectados"] = info["afectados"]
        funciones[fn] = item
    totales = Counter(v["estado"] for v in funciones.values())
    por_familia: dict[str, Counter] = defaultdict(Counter)
    for fn, v in funciones.items():
        por_familia[fn[:3]][v["estado"]] += 1
    return {
        "funciones": funciones,
        "totales": dict(totales),
        "por_familia": {k: dict(v) for k, v in sorted(por_familia.items())},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Resume el LOG del check EDE (solo conteos).")
    ap.add_argument("log", help="ruta al *_LOG.txt")
    ap.add_argument("--salida", help="escribe el resumen en este JSON")
    args = ap.parse_args(argv)
    resumen = parsear_log(Path(args.log).read_text(encoding="utf-8", errors="replace"))
    if args.salida:
        Path(args.salida).write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    for fn, v in resumen["funciones"].items():
        extra = f" vacuo" if v["vacuo"] else ""
        print(f"{fn}: {v['estado']}{extra}")
    print("totales:", resumen["totales"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
