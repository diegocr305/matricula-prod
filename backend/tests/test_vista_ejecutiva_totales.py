"""Totales en tres niveles de la vista ejecutiva: colegios con SAE + jardines VTF y escuela especial = total SLEP = Panel."""
from datetime import date
import reglas_cuadro_proyeccion as rcp
import reglas_informe as ri
import reglas_vista_ejecutiva as rve
from services import foto_diaria_service as fds, pdf_vista_ejecutiva
from tests.test_vista_ejecutiva_reglas import fila


def _filas():
    return [fila(1, proyectados=100, matriculados_proyeccion=40, matriculados=40, por_confirmar=50, pendientes_firma=5),
            fila(2, proyectados=200, matriculados_proyeccion=90, matriculados=90, por_confirmar=80, pendientes_firma=7),
            fila(3, requiere_proceso=False, estado="no_iniciado", proyectados=60, matriculados_proyeccion=0, matriculados=0, por_confirmar=60,
                 firmadas_clave_unica=0, firmadas_papel=0, nuevos_sae_pendientes=0),
            fila(4, requiere_proceso=False, estado="no_iniciado", proyectados=3, matriculados_proyeccion=3, matriculados=3, por_confirmar=0,
                 firmadas_clave_unica=0, firmadas_papel=0, nuevos_sae_pendientes=0)]


def test_total_slep_es_sae_mas_no_requiere():
    t = rve.totales_por_grupo(_filas())
    for k in ("proyectados", "matriculados", "por_confirmar", "pendientes_firma", "firmadas_cu", "firmadas_papel", "colegios_total"):
        assert t["total_slep"][k] == t["sae"][k] + t["no_requiere"][k]
    assert (t["sae"]["proyectados"], t["sae"]["matriculados"], t["sae"]["por_confirmar"]) == (300, 130, 130)
    assert (t["no_requiere"]["proyectados"], t["no_requiere"]["matriculados"], t["no_requiere"]["por_confirmar"]) == (63, 3, 60)
    assert (t["total_slep"]["proyectados"], t["total_slep"]["matriculados"]) == (363, 133)
    assert t["total_slep"]["pct_avance"] == rcp.pct(133, 363)


def test_indicadores_siguen_siendo_solo_del_grupo_sae():
    i = rve.indicadores(_filas())
    assert (i["proyectados"], i["matriculados"], i["colegios_total"]) == (300, 130, 2)


def test_grupo_vacio_no_rompe():
    t = rve.totales_por_grupo([fila(1)])
    assert t["no_requiere"]["proyectados"] == 0 and t["no_requiere"]["pct_avance"] is None and t["no_requiere"]["colegios_total"] == 0


def test_total_slep_coincide_con_el_cuadro_del_panel():
    """El Panel combina los cuadros por colegio; la fila del monitoreo toma de cada cuadro proyectados y matriculados."""
    datos = [("a", True, 100, 40, 50), ("b", True, 200, 90, 80), ("c", False, 60, 0, 60), ("d", False, 3, 3, 0)]
    cuadros, filas = [], []
    for i, (_n, req, proy, mat, por) in enumerate(datos, 1):
        f = rcp.fila_nivel("Básica", capacidad=300, proyectados=proy, matriculados=mat, por_confirmar=por)
        c = rcp.armar_cuadro([f], sae_estado="cargada", sae_aplicable=req, tiene_estructura=True)
        c["_filas"] = [f]
        cuadros.append(c)
        ct = c["totales"]
        filas.append(fila(i, requiere_proceso=req, proyectados=ct["proyectados"], matriculados_proyeccion=ct["matriculados"], matriculados=ct["matriculados"],
                          por_confirmar=ct["por_confirmar"]))
    panel = rcp.combinar_cuadros(cuadros)["totales"]
    total = rve.totales_por_grupo(filas)["total_slep"]
    assert (total["proyectados"], total["matriculados"], total["por_confirmar"]) == \
           (panel["proyectados"], panel["matriculados"], panel["por_confirmar"])
    assert total["pct_avance"] == panel["pct_avance"]


def test_informe_uatp_lleva_los_tres_niveles():
    r = ri.construir_resumen_uatp({"anio": 2027, "colegios": _filas()})
    assert r["totales"]["total_slep"]["proyectados"] == 363 and r["proyectados"] == 300 and r["por_confirmar"] == 130


def test_foto_totales_por_grupo():
    fotos = [fds.fila_desde_monitoreo(f, date(2027, 1, 5), 2027) for f in _filas()]
    t = fds.totales_fotos_por_grupo(fotos)
    assert t["total_slep"]["matriculados"] == t["sae"]["matriculados"] + t["no_requiere"]["matriculados"] == 133
    assert t["no_requiere"]["por_confirmar"] == 60


def test_pdf_incluye_los_totales():
    datos = {"anio": 2027, "indicadores": rve.indicadores(_filas()), "totales": rve.totales_por_grupo(_filas()),
             "configuracion": rve.clasificar_configuracion(_filas()), "ranking": rve.ranking(_filas()), "colegios": _filas()}
    assert pdf_vista_ejecutiva.generar(datos).getvalue().startswith(b"%PDF")