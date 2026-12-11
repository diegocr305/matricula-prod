"""Parvularia (tipo 10) en el proceso anual: estructura, propuesta precargada y proyeccion (RBD 1534 y 1518)."""
import reglas_promocion as rp
import reglas_proceso_anual as rpa
from services import proceso_anual_service as pas
from services import proyeccion_service
from tests._proceso_fake import BD, Cur, instalar

DIRECTOR = {"rol": "Colegio", "id_usuario": 9, "id_establecimiento": 27, "alcance_cursos": None}
PREKINDER_A = "1er nivel de Transición (Pre-kinder) A"
KINDER_A = "2° nivel de Transición (Kinder) A"


def _fila(tipo, grado, letra, etiqueta):
    return {"cod_tipo_ensenanza": tipo, "cod_grado": grado, "letra": letra, "curso_etiqueta": etiqueta,
            "capacidad_autorizada": 35, "cupos_ofrecidos": 30}


def test_la_estructura_acepta_parvularia_y_tp():
    filas = [_fila(10, 4, "A", PREKINDER_A), _fila(10, 5, "A", KINDER_A), _fila(610, 2, "A", "2° Medio A")]
    validas, errores = rpa.validar_estructura(filas, confirmar=True)
    assert errores == [] and len(validas) == 3


def test_adultos_siguen_fuera_y_especial_entra_a_la_estructura():
    _v, errores = rpa.validar_estructura([_fila(165, 1, "A", "1° Básico Adultos A"), _fila(212, 1, "A", "1° Básico A")])
    assert len(errores) == 1 and "adultos" in errores[0]


def test_la_propuesta_incluye_parvularia_con_el_texto_canonico(monkeypatch):
    bd = instalar(monkeypatch, BD())
    bd.cuando("GROUP BY m.cod_tipo_ensenanza", [(10, 4, "A", 21), (10, 4, "B", 17), (10, 5, "A", 22), (10, 5, "B", 18), (110, 1, "A", 30)])
    bd.cuando("SELECT DISTINCT cod_tipo_ensenanza", [(10,), (110,)])
    r = pas.propuesta_estructura(DIRECTOR, 2027, 27)
    etiquetas = {(f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]): f["curso_etiqueta"] for f in r["filas"]}
    # Pre-kinder se repite del anio anterior (nadie lo alimenta); Kinder y 1° basico salen de la promocion.
    assert etiquetas[(10, 4, "A")] == PREKINDER_A and etiquetas[(10, 4, "B")] == "1er nivel de Transición (Pre-kinder) B"
    assert etiquetas[(10, 5, "A")] == KINDER_A and etiquetas[(10, 5, "B")] == "2° nivel de Transición (Kinder) B"
    assert etiquetas[(110, 1, "A")] == "1° Básico A" and etiquetas[(110, 2, "A")] == "2° Básico A"
    prekinder = next(f for f in r["filas"] if (f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]) == (10, 4, "A"))
    assert prekinder["alumnos_origen"] == 0 and prekinder["origen"] == "promocion"
    kinder = next(f for f in r["filas"] if (f["cod_tipo_ensenanza"], f["cod_grado"], f["letra"]) == (10, 5, "A"))
    assert kinder["alumnos_origen"] == 21


def test_el_mapa_de_parvularia_es_nt1_nt2_primero_basico():
    assert rp.destino_promocion(10, 4, {10, 110})["cod_grado"] == 5
    d = rp.destino_promocion(10, 5, {10, 110})
    assert (d["accion"], d["cod_tipo_ensenanza"], d["cod_grado"]) == (rp.ACCION_PROMUEVE, 110, 1)
    assert rp.destino_promocion(10, 5, {10})["accion"] == rp.ACCION_EGRESA_ESTABLECIMIENTO
    assert rp.destino_promocion(10, 1, {10})["accion"] == rp.ACCION_SIN_REGLA   # sala cuna / nivel medio (VTF)
    assert rp.construir_curso(rp.destino_promocion(10, 4, {10})["label"], "A") == KINDER_A


def test_la_proyeccion_de_parvularia_usa_el_mapa_y_no_se_rompe(monkeypatch):
    bd = instalar(monkeypatch, BD())
    bd.cuando("GROUP BY m.cod_tipo_ensenanza, m.cod_grado", [(10, 4, 0, 0, 0, 0), (10, 5, 40, 30, 5, 2), (110, 1, 38, 20, 3, 1)])
    bd.cuando("SELECT COUNT(*)", [(0,)])
    estructura = [
        {"cod_tipo_ensenanza": 10, "cod_grado": 4, "letra": "A", "curso_etiqueta": PREKINDER_A, "capacidad_autorizada": 35, "cupos_ofrecidos": 30},
        {"cod_tipo_ensenanza": 10, "cod_grado": 5, "letra": "A", "curso_etiqueta": KINDER_A, "capacidad_autorizada": 35, "cupos_ofrecidos": 30},
    ]
    calc = {"fila": None, "estructura": estructura, "lista_sae": False, "no_aplica": False, "sae_aplicable": True,
            "checklist": rpa.calcular_checklist(None, estructura, False, False, {"configurado": False}, None, True), "disponible": True}
    cur = Cur(bd)
    r = proyeccion_service.proyeccion_cur(cur, 27, 2027, calc)
    por_grado = {(g["cod_tipo_ensenanza"], g["cod_grado"]): g for g in r["grados"]}
    assert por_grado[(10, 4)]["etiqueta"] == "Pre-kínder (NT1)" and por_grado[(10, 5)]["etiqueta"] == "Kínder (NT2)"
    assert por_grado[(10, 5)]["demanda"] == 40 and por_grado[(10, 5)]["oferta"] == 35
    assert por_grado[(10, 5)]["cursos"][0]["etiqueta"] == KINDER_A
    assert r["totales"]["demanda"] == 78
