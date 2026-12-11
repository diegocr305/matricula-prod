"""Reglas puras de la vista ejecutiva (sin BD)."""
import reglas_vista_ejecutiva as rve


def fila(id_est=1, nombre="Colegio", **kw):
    base = {"id_establecimiento": id_est, "rbd": str(1000 + id_est), "nombre": nombre, "requiere_proceso": True, "estado": "activo",
            "estructura_confirmada": True, "cursos_sin_capacidad": 0, "firmadas": 5, "firmadas_clave_unica": 3, "firmadas_papel": 2,
            "proyectados": 100, "matriculados": 999, "matriculados_proyeccion": 40, "pct_avance_proyectado": 40.0,
            "nuevos_sae_pendientes": 7}
    base.update(kw)
    return base


def test_anio_admision_vigente():
    assert rve.anio_admision_vigente({"anio_actual": 2026, "anios_permitidos": [2026, 2027], "siguiente_abierto": True}) == 2027
    assert rve.anio_admision_vigente({"anio_actual": 2026, "anios_permitidos": [2026], "siguiente_abierto": False}) == 2026


def test_etiquetas_los_siete_casos():
    assert rve.etiqueta_estado(fila(requiere_proceso=False, estado="no_iniciado")) == ("no_requiere", "No requiere")
    assert rve.etiqueta_estado(fila(estado="no_iniciado"))[1] == "No ha iniciado"
    assert rve.etiqueta_estado(fila(estado="en_configuracion", estructura_confirmada=False))[1] == "Configurando: falta confirmar la estructura"
    assert rve.etiqueta_estado(fila(estado="en_configuracion"))[1] == "Estructura confirmada: falta activar"
    assert rve.etiqueta_estado(fila(cursos_sin_capacidad=3))[1] == "3 curso(s) sin capacidad"
    assert rve.etiqueta_estado(fila(firmadas=0))[1] == "Activo sin firmas"
    assert rve.etiqueta_estado(fila())[1] == "En curso"


def test_orden_por_porcentaje_y_no_requiere_al_final():
    filas = [fila(1, "B", pct_avance_proyectado=10.0), fila(2, "A", pct_avance_proyectado=80.0),
             fila(3, "Z", requiere_proceso=False, pct_avance_proyectado=99.0), fila(4, "C", pct_avance_proyectado=None),
             fila(5, "Y", requiere_proceso=False)]
    assert [f["id_establecimiento"] for f in rve.ordenar_semaforo_avance(filas)] == [2, 1, 4, 5, 3]


def test_clasificar_excluye_los_que_no_requieren():
    filas = [fila(1, estado="no_iniciado"), fila(2, estado="en_configuracion"), fila(3, cursos_sin_capacidad=2),
             fila(4, firmadas=0),
             fila(5, requiere_proceso=False, estado="no_iniciado", cursos_sin_capacidad=4, firmadas=0)]
    c = rve.clasificar_configuracion(filas)
    assert [x["id_establecimiento"] for x in c["no_iniciado"]] == [1]
    assert [x["id_establecimiento"] for x in c["en_configuracion"]] == [2]
    assert [x["id_establecimiento"] for x in c["estructura_confirmada_sin_activar"]] == [2]
    assert c["con_cursos_sin_capacidad"] == [{"id_establecimiento": 3, "rbd": "1003", "nombre": "Colegio", "cantidad": 2}]
    assert [x["id_establecimiento"] for x in c["activos_sin_firmas"]] == [4]


def test_ranking_solo_requeridos_y_disjunto():
    filas = [fila(i, f"C{i}", pct_avance_proyectado=float(i * 10), matriculados_proyeccion=i) for i in range(1, 7)]
    filas.append(fila(9, "NoReq", requiere_proceso=False, pct_avance_proyectado=100.0))
    filas.append(fila(10, "SinProy", proyectados=0))
    r = rve.ranking(filas)
    mejores = [x["id_establecimiento"] for x in r["mas_avance"]]
    peores = [x["id_establecimiento"] for x in r["mas_atrasados"]]
    assert mejores == [6, 5, 4, 3, 2]
    assert peores == [1]
    assert not set(mejores) & set(peores)
    assert 9 not in mejores + peores and 10 not in mejores + peores


def test_indicadores_usa_matriculados_proyeccion():
    filas = [fila(1), fila(2, matriculados_proyeccion=60), fila(3, requiere_proceso=False, proyectados=500, matriculados_proyeccion=0)]
    i = rve.indicadores(filas)
    assert i["proyectados"] == 200 and i["matriculados"] == 100 and i["pct_avance"] == 50.0
    assert i["firmadas_cu"] == 6 and i["firmadas_papel"] == 4 and i["nuevos_sae_sin_matricular"] == 14
    assert i["colegios_activos"] == 2 and i["colegios_total"] == 2
    assert rve.indicadores([])["pct_avance"] is None
