"""Vista ejecutiva del proceso de matricula (nivel central). Reutiliza proyeccion_service.monitoreo_slep (cache de 90 s);
no duplica SQL. Solo conteos y nombres de colegios, sin datos personales. Cifras segun reglas_vista_ejecutiva (regla unica)."""
import reglas_vista_ejecutiva as rve
from services import foto_diaria_service, proyeccion_service


def _colegio(f: dict) -> dict:
    codigo, texto = rve.etiqueta_estado(f)
    return {"id_establecimiento": f["id_establecimiento"], "rbd": f.get("rbd"), "nombre": f.get("nombre"),
            "requiere_proceso": bool(f.get("requiere_proceso")), "estado": f.get("estado"),
            "etiqueta_codigo": codigo, "etiqueta": texto,
            "proyectados": f.get("proyectados") or 0, "matriculados": f.get("matriculados_proyeccion") or 0,
            "pct_avance": f.get("pct_avance_proyectado"), "firmadas_cu": f.get("firmadas_clave_unica") or 0,
            "firmadas_papel": f.get("firmadas_papel") or 0, "nuevos_sae_sin_matricular": f.get("nuevos_sae_pendientes") or 0,"pendientes_firma": f.get("pendientes_firma") or 0,
            "cursos_sin_capacidad": f.get("cursos_sin_capacidad") or 0, "semaforo": f.get("semaforo"),
            "accion_sugerida": f.get("accion_sugerida")}


def semaforo_avance(anio: int) -> dict:
    datos = proyeccion_service.monitoreo_slep(anio)
    filas = rve.ordenar_semaforo_avance(datos["colegios"])
    return {"anio": anio, "colegios": [_colegio(f) for f in filas]}


def resumen(anio: int) -> dict:
    datos = proyeccion_service.monitoreo_slep(anio)
    filas = datos["colegios"]
    curva = foto_diaria_service.serie(anio)
    return {"anio": anio, "indicadores": rve.indicadores(filas), "totales": rve.totales_por_grupo(filas), "configuracion": rve.clasificar_configuracion(filas),
            "ranking": rve.ranking(filas), "colegios": [_colegio(f) for f in rve.ordenar_semaforo_avance(filas)],
            "curva": curva, "curva_disponible": len(curva) > 0}
