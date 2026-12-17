"""Hotfix retroceso: una pre-matricula 'Por renovar' es una propuesta, no un curso ya cursado."""
import reglas_plan_curso
from services.matricula_service import historial_academico, obtener_rango_curso


def _mp(curso, cod_grado, anio, estado, er, id_est=1):
    return (1, curso, "Básica", cod_grado, anio, estado, id_est, "Colegio", "1554", None, None, er)


def _bloquea(previas, curso_dest, cod_dest):
    dest = obtener_rango_curso(curso_dest, "Básica", cod_dest)
    return any(reglas_plan_curso.es_regresion(dest, obtener_rango_curso(mp[1], mp[2], mp[3]))
               for mp in historial_academico(previas))


def test_prematricula_por_renovar_superior_no_bloquea_repitencia():
    previas = [_mp("8° Básico A", 8, 2027, "Activa", "Por renovar"), _mp("7° Básico A", 7, 2026, "Repitente", None)]
    assert _bloquea(previas, "7° Básico A", 7) is False


def test_por_renovar_se_detecta_con_mayusculas_y_espacios():
    assert historial_academico([_mp("8° Básico A", 8, 2027, "Activa", "  POR   renovar ")]) == []


def test_regresion_real_sigue_bloqueando():
    previas = [_mp("8° Básico A", 8, 2026, "Promovido", None)]
    assert _bloquea(previas, "7° Básico A", 7) is True
    previas = [_mp("8° Básico A", 8, 2027, "Activa", "Firmada")]
    assert _bloquea(previas, "7° Básico A", 7) is True


def test_pendiente_firma_si_cuenta():
    previas = [_mp("8° Básico A", 8, 2027, "Pendiente Firma", "Pendiente firma")]
    assert _bloquea(previas, "7° Básico A", 7) is True


def test_activa_sin_estado_renovacion_cuenta():
    assert _bloquea([_mp("8° Básico A", 8, 2027, "Activa", None)], "7° Básico A", 7) is True