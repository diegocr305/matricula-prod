"""Desglose del grupo sin proceso SAE: jardines VTF, escuelas de educacion especial, educacion de adultos y otros."""
from datetime import date
import pytest
import reglas_vista_ejecutiva as rve
from services import foto_diaria_service as fds, pdf_vista_ejecutiva, proyeccion_service
from services.email_service import _parrafos_totales
from tests.test_vista_ejecutiva_reglas import fila


@pytest.mark.parametrize("pesos,esperado", [
    ({10: 120}, rve.VTF),
    ({10: 0}, rve.VTF),
    ({10: 3, 212: 36}, rve.ESPECIAL),            # caso 1510: 3 parvularia y 36 especial
    ({212: 20, 214: 10}, rve.ESPECIAL),
    ({10: 10, 212: 10}, rve.OTROS),              # mitad y mitad: no hay predominio
    ({165: 80, 363: 40}, rve.ADULTOS),
    ({463: 5, 10: 1}, rve.ADULTOS),
    ({}, rve.OTROS),
    (None, rve.OTROS),
    ({212: 0, 10: 0}, rve.OTROS),                # solo oferta, un tipo especial y otro parvularia: sin predominio
    ({212: 0}, rve.ESPECIAL),                    # solo oferta de especial
    ({110: 50, 165: 10}, rve.OTROS),
])
def test_clasificar_subgrupo(pesos, esperado):
    assert rve.clasificar_subgrupo(pesos) == esperado


def _filas():
    return [
        fila(1, proyectados=100, matriculados_proyeccion=40, matriculados=40, por_confirmar=50),
        fila(2, requiere_proceso=False, estado="no_iniciado", proyectados=60, matriculados_proyeccion=0, matriculados=0, por_confirmar=60,
             tipos_pesos={10: 80}),
        fila(3, requiere_proceso=False, estado="no_iniciado", proyectados=3, matriculados_proyeccion=3, matriculados=39, por_confirmar=0,
             tipos_pesos={10: 3, 212: 36}),
        fila(4, requiere_proceso=False, estado="no_iniciado", proyectados=0, matriculados_proyeccion=0, matriculados=25, por_confirmar=5,
             tipos_pesos={165: 20, 363: 5}),
        fila(5, requiere_proceso=False, estado="no_iniciado", proyectados=0, matriculados_proyeccion=0, matriculados=0, por_confirmar=0),
    ]


def test_escuela_especial_muestra_su_matricula_real():
    t = rve.totales_por_grupo(_filas())
    esp = next(g for g in t["subgrupos"] if g["clave"] == rve.ESPECIAL)
    assert esp["matriculados"] == 39 and esp["proyectados"] == 39 and esp["pct_avance"] == 100.0 and esp["colegios_total"] == 1
    assert esp["rbds"] == ["1003"]


def test_solo_salen_subgrupos_con_establecimientos_y_en_orden():
    t = rve.totales_por_grupo(_filas())
    assert [g["clave"] for g in t["subgrupos"]] == ["vtf", "especial", "adultos", "otros"]
    assert [g["clave"] for g in rve.totales_por_grupo(_filas()[:3])["subgrupos"]] == ["vtf", "especial"]
    assert rve.totales_por_grupo([fila(1)])["subgrupos"] == []


def test_total_es_suma_de_los_grupos_y_de_los_subgrupos():
    t = rve.totales_por_grupo(_filas())
    for k in ("proyectados", "matriculados", "por_confirmar", "colegios_total"):
        assert t["no_requiere"][k] == sum(g[k] for g in t["subgrupos"])
        assert t["total_slep"][k] == t["sae"][k] + sum(g[k] for g in t["subgrupos"])
    assert t["sae"]["matriculados"] == 40
    assert t["total_slep"]["matriculados"] == 40 + 0 + 39 + 25 + 0
    assert t["total_slep"]["colegios_total"] == 5


def test_equivalente_panel_es_la_base_sin_especial_ni_adultos():
    t = rve.totales_por_grupo(_filas())
    assert t["equivalente_panel"]["matriculados"] == 40 + 0 + 3 + 0 + 0
    assert t["total_slep"]["matriculados"] > t["equivalente_panel"]["matriculados"]
    assert "no incluye educación especial ni adultos" in rve.nota_panel(t)
    sin_extra = rve.totales_por_grupo([fila(1, matriculados=40), fila(2, requiere_proceso=False, matriculados=3, matriculados_proyeccion=3,
                                                                      tipos_pesos={10: 3})])
    assert rve.nota_panel(sin_extra) == ""


def test_pdf_informe_y_excel_usan_los_subgrupos():
    filas = _filas()
    datos = {"anio": 2027, "indicadores": rve.indicadores(filas), "totales": rve.totales_por_grupo(filas),
             "configuracion": rve.clasificar_configuracion(filas), "ranking": rve.ranking(filas), "colegios": filas}
    assert pdf_vista_ejecutiva.generar(datos).getvalue().startswith(b"%PDF")
    lineas = _parrafos_totales(datos["totales"])
    assert any("Escuelas de educación especial" in x and "39 matriculados" in x for x in lineas)
    assert any(x.startswith("Total SLEP") for x in lineas)
    import openpyxl
    buf, _ = proyeccion_service.generar_excel_monitoreo({"anio": 2027, "colegios": [_fila_excel(f) for f in filas]}, {})
    celdas = [r[1] for r in openpyxl.load_workbook(buf).active.iter_rows(values_only=True) if r[1]]
    assert any("Escuelas de educación especial" in str(c) for c in celdas)


def _fila_excel(f):
    from reglas_panel_proceso import SEM_VERDE
    return {**f, "rbd": f["rbd"], "semaforo": SEM_VERDE, "estado": "activo", "estructura_confirmada": True, "fecha_activacion": None,
            "sae": "cargada", "cursos_estructura": 0, "cursos_sin_capacidad": 0, "nuevos_sae_pendientes": 0, "pct_avance_proyectado": None,
            "pct_ocupacion": None, "pendientes_firma": 0, "firmadas_clave_unica": 0, "firmadas_papel": 0, "matriculas_nuevas": 0,
            "no_renueva": 0, "egresados": 0, "pct_avance_firmas": 0, "ultimo_movimiento": None, "accion_sugerida": ""}


def test_foto_diaria_desglose_suma_el_total():
    fotos = [fds.fila_desde_monitoreo(f, date(2027, 1, 5), 2027) for f in _filas()]
    t = fds.totales_fotos_por_grupo(fotos)
    assert t["subgrupos"]["especial"]["matriculados"] == 39 and t["subgrupos"]["especial"]["colegios_total"] == 1
    assert t["total_slep"]["matriculados"] == t["sae"]["matriculados"] + sum(g["matriculados"] for g in t["subgrupos"].values()) == 104
    assert t["no_requiere"]["matriculados"] == 64
