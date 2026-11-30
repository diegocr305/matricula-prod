"""Resumen de la exportación (resumen_exportacion.json). Solo conteos y banderas: nunca datos personales."""
import json
import os


def escribir_informe(directorio, informe_construccion, *, datos_local, rellenados, invalidos, opciones, csv_escritos):
    informe = dict(informe_construccion)
    informe["filas_csv"] = csv_escritos
    informe["tablas_sin_filas"] = sorted(set(informe_construccion["filas_por_tabla"]) - set(csv_escritos))
    informe["datos_local_rellenados_con_placeholder"] = sorted(rellenados)
    informe["datos_local_invalidos_descartados"] = sorted(invalidos)
    informe["jornada"] = datos_local.get("jornada")
    informe["opciones"] = opciones
    ruta = os.path.join(directorio, "resumen_exportacion.json")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=2)
    return ruta
