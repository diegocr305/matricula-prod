"""Excepciones SAE, No renueva y precarga (BD simulada, sin red)."""
import pytest
from fastapi import HTTPException

from _sae_fake import ANIO, EST, bd, fila_resultado, usuario  # noqa: F401  (bd es fixture)
from services import sae_service as svc

RUN = "12345678-5"
MOTIVO = "Familia se traslada de comuna y vuelve al colegio"


def _bloqueado(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")


def _codigo(exc_info):
    return exc_info.value.status_code


# ---- crear excepcion ----
@pytest.mark.parametrize("rol", ["Colegio", "admin_slep"])
def test_director_y_ti_autorizan_directo(bd, rol):
    _bloqueado(bd)
    u = usuario(rol, est=None if rol == "admin_slep" else EST)
    r = svc.crear_excepcion(u, RUN, ANIO, MOTIVO, EST if rol == "admin_slep" else None)
    assert r == {"ok": True, "id": 55, "estado": "autorizada"} and bd.commits == 1
    ins = bd.ejecutado("INSERT INTO sae_excepcion")[0][1]
    assert ins[5] == "autorizada" and ins[7] == 7 and ins[8] == 7 and ins[9] is True
    assert not bd.ejecutado("INSERT INTO aviso_usuario")


@pytest.mark.parametrize("rol", ["Matriculador", "Docente_Jefe"])
def test_matriculador_y_docente_jefe_solo_solicitan_y_avisan_al_director(bd, rol):
    _bloqueado(bd)
    bd.estudiante_existe = True
    bd.cursos_alumno = [(ANIO - 1, "1° Medio A")]
    r = svc.crear_excepcion(usuario(rol), RUN, ANIO, MOTIVO)
    assert r["estado"] == "solicitada"
    ins = bd.ejecutado("INSERT INTO sae_excepcion")[0][1]
    assert ins[5] == "solicitada" and ins[8] is None and ins[9] is False
    avisos = bd.ejecutado("INSERT INTO aviso_usuario")
    assert len(avisos) == 1 and avisos[0][1][0] == 1 and avisos[0][1][1] == "sae_excepcion_solicitada"


def test_solicitud_no_deja_saltarse_el_bloqueo(bd):
    """Una excepcion solo solicitada (no autorizada) sigue bloqueando la matricula."""
    _bloqueado(bd)
    bd.exc_abierta = (55, "solicitada", MOTIVO)
    with pytest.raises(HTTPException) as e:
        svc.exigir_permiso_matricula(_cur(bd), usuario("Matriculador"), ANIO, EST, run=RUN, previas=[])
    assert _codigo(e) == 409


def _cur(bd):
    from _sae_fake import Cur
    return Cur(bd)


def test_roles_sin_permiso_403(bd):
    _bloqueado(bd)
    for rol in ("Visualizador_Colegio", "UATP", "Visualizador_SLEP", "Planificacion_SLEP"):
        with pytest.raises(HTTPException) as e:
            svc.crear_excepcion(usuario(rol), RUN, ANIO, MOTIVO)
        assert _codigo(e) == 403


def test_otro_colegio_403(bd):
    _bloqueado(bd)
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario("Colegio"), RUN, ANIO, MOTIVO, establecimiento_id=99)
    assert _codigo(e) == 403


def test_motivo_corto_o_largo_422(bd):
    _bloqueado(bd)
    for motivo in ("corto", "x" * 501, None):
        with pytest.raises(HTTPException) as e:
            svc.crear_excepcion(usuario(), RUN, ANIO, motivo)
        assert _codigo(e) == 422


def test_run_invalido_422(bd):
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario(), "abc", ANIO, MOTIVO)
    assert _codigo(e) == 422


def test_no_se_pide_excepcion_si_no_hay_bloqueo_ni_lista_ni_duplicada(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo")
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario(), RUN, ANIO, MOTIVO)
    assert _codigo(e) == 409 and "no necesita" in e.value.detail
    _bloqueado(bd)
    bd.exc_abierta = (4, "solicitada", MOTIVO)
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario(), RUN, ANIO, MOTIVO)
    assert _codigo(e) == 409 and "Ya existe" in e.value.detail
    bd.exc_abierta = None
    bd.lista = False
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario(), RUN, ANIO, MOTIVO)
    assert _codigo(e) == 409


def test_carrera_de_dos_solicitudes_responde_409(bd):
    _bloqueado(bd)

    class PgError(Exception):
        pgcode = "23505"

    bd.exc_pg_error = PgError("duplicate")
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario(), RUN, ANIO, MOTIVO)
    assert _codigo(e) == 409 and bd.rollbacks == 1


def test_sin_migracion_503(bd):
    bd.tablas.clear()
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario(), RUN, ANIO, MOTIVO)
    assert _codigo(e) == 503 and "apply_sae_admision_migration.py" in e.value.detail


def test_acotado_por_curso_solo_pide_para_alumnos_de_su_curso(bd):
    _bloqueado(bd)
    bd.estudiante_existe = True
    from alcance_cursos import clave_curso
    alcance = frozenset({(ANIO - 1, clave_curso("1° Medio A"))})
    bd.cursos_alumno = [(ANIO - 1, "1° Medio A")]
    assert svc.crear_excepcion(usuario("Docente_Jefe", alcance=alcance), RUN, ANIO, MOTIVO)["estado"] == "solicitada"
    bd.cursos_alumno = [(ANIO - 1, "2° Medio B")]
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario("Docente_Jefe", alcance=alcance), RUN, ANIO, MOTIVO)
    assert _codigo(e) == 403
    bd.estudiante_existe = False
    with pytest.raises(HTTPException) as e:
        svc.crear_excepcion(usuario("Docente_Jefe", alcance=alcance), RUN, ANIO, MOTIVO)
    assert _codigo(e) == 403


# ---- aprobar / rechazar ----
def test_director_aprueba_y_avisa_al_solicitante(bd):
    bd.exc_fila = (55, EST, "solicitada", 9, "ANA PEREZ")
    assert svc.aprobar_excepcion(55, usuario("Colegio")) == {"ok": True, "id": 55, "estado": "autorizada"}
    assert bd.ejecutado("SET estado = %s, id_usuario_resuelve")[0][1][0] == "autorizada"
    av = bd.ejecutado("INSERT INTO aviso_usuario")
    assert av[0][1][0] == 9 and av[0][1][1] == "sae_excepcion_resuelta"


def test_rechazo_exige_motivo_y_guarda_motivo(bd):
    bd.exc_fila = (55, EST, "solicitada", 9, "ANA")
    with pytest.raises(HTTPException) as e:
        svc.rechazar_excepcion(55, usuario("Colegio"), "no")
    assert _codigo(e) == 422
    assert svc.rechazar_excepcion(55, usuario("Colegio"), MOTIVO)["estado"] == "rechazada"
    assert bd.ejecutado("SET estado = %s, id_usuario_resuelve")[0][1][2] == MOTIVO


def test_resolver_permisos_y_estados(bd):
    bd.exc_fila = (55, EST, "solicitada", 9, "ANA")
    for rol in ("Matriculador", "Docente_Jefe", "UATP", "Visualizador_Colegio"):
        with pytest.raises(HTTPException) as e:
            svc.aprobar_excepcion(55, usuario(rol))
        assert _codigo(e) == 403
    with pytest.raises(HTTPException) as e:
        svc.aprobar_excepcion(55, usuario("Colegio", est=99))
    assert _codigo(e) == 403
    bd.exc_fila = (55, EST, "autorizada", 9, "ANA")
    with pytest.raises(HTTPException) as e:
        svc.aprobar_excepcion(55, usuario("Colegio"))
    assert _codigo(e) == 409
    bd.exc_fila = None
    with pytest.raises(HTTPException) as e:
        svc.aprobar_excepcion(55, usuario("Colegio"))
    assert _codigo(e) == 404


# ---- listar ----
def test_listar_acotado_ve_solo_las_suyas_y_sin_tabla_vacio(bd):
    svc.listar_excepciones(usuario("Matriculador", alcance=frozenset()), ANIO)
    q = bd.ejecutado("FROM sae_excepcion x")[0]
    assert "x.id_usuario_solicita = %s" in q[0]
    svc.listar_excepciones(usuario("Colegio"), ANIO)
    assert "AND x.id_usuario_solicita = %s" not in bd.ejecutado("FROM sae_excepcion x")[1][0]
    bd.tablas.clear()
    from services import modulo_academico
    modulo_academico._TABLAS_EXISTENTES.clear()
    assert svc.listar_excepciones(usuario("Colegio"), ANIO) == {"lista_no_cargada": True, "excepciones": []}
    with pytest.raises(HTTPException) as e:
        svc.listar_excepciones(usuario("Visualizador_Colegio") | {"rol": "Otro"}, ANIO)
    assert _codigo(e) == 403


# ---- No renueva ----
def test_no_renueva_marca_prematricula_de_alumno_que_se_va(bd):
    bd.matricula_fila = (10, EST, ANIO, "Por renovar", RUN)
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")
    r = svc.marcar_no_renueva(300, usuario("Colegio"))
    assert r["estado_renovacion"] == "No renueva" and bd.commits == 1
    assert bd.ejecutado("SET estado_renovacion = 'No renueva'")
    assert "[No renueva - SAE]" in bd.ejecutado("UPDATE matricula SET observaciones")[0][1][0]
    assert not bd.ejecutado("SET estado =")


def test_no_renueva_rechaza_roles_estados_y_alumnos_que_no_se_van(bd):
    bd.matricula_fila = (10, EST, ANIO, "Por renovar", RUN)
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")
    for rol in ("Matriculador", "Docente_Jefe", "UATP"):
        with pytest.raises(HTTPException) as e:
            svc.marcar_no_renueva(300, usuario(rol))
        assert _codigo(e) == 403
    with pytest.raises(HTTPException) as e:
        svc.marcar_no_renueva(300, usuario("Colegio", est=99))
    assert _codigo(e) == 403
    bd.matricula_fila = (10, EST, ANIO, "Firmada", RUN)
    with pytest.raises(HTTPException) as e:
        svc.marcar_no_renueva(300, usuario("Colegio"))
    assert _codigo(e) == 409
    bd.matricula_fila = (10, EST, ANIO, "Por renovar", RUN)
    bd.resultados[RUN] = fila_resultado(RUN, "continua")
    with pytest.raises(HTTPException) as e:
        svc.marcar_no_renueva(300, usuario("Colegio"))
    assert _codigo(e) == 409
    bd.matricula_fila = None
    with pytest.raises(HTTPException) as e:
        svc.marcar_no_renueva(300, usuario("Colegio"))
    assert _codigo(e) == 404


# ---- evaluar por RUT y precarga ----
def test_evaluar_por_rut_no_devuelve_contactos(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "se_va")
    bd.contactos[RUN] = ("MARIA", "999", "m@x.cl")
    r = svc.evaluar_por_rut(usuario("Matriculador", alcance=frozenset()), RUN, ANIO, cod_tipo=310, cod_grado=1)
    assert r["accion"] == "bloquear" and r["estado_sae"] == "se_va"
    assert "999" not in str(r) and "m@x.cl" not in str(r)
    assert r["grado_sugerido"]["cod_grado"] == 1


def test_evaluar_sin_lista_es_permitir(bd):
    bd.lista = False
    r = svc.evaluar_por_rut(usuario(), RUN, ANIO)
    assert r["accion"] == "permitir" and r["lista_cargada"] is False and r["codigo"] == "lista_no_cargada"


def test_precarga_alumno_nuevo_trae_sugeridos_y_contactos(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo", nombre="ANA MARIA PEREZ SOTO")
    bd.contactos[RUN] = ("LUIS GOMEZ DIAZ", "+56911111111", "luis@x.cl")
    r = svc.precarga(usuario("Matriculador"), RUN, ANIO)
    assert r["aplica"] is True and r["ya_existe_en_rgm"] is False
    assert r["nombre_sugerido"] == {"nombres": "ANA MARIA", "apellido_paterno": "PEREZ", "apellido_materno": "SOTO"}
    assert r["apoderado"]["celular"] == "+56911111111" and r["apoderado"]["nombre_sugerido"]["apellido_materno"] == "DIAZ"
    assert r["origen"] == "sugerido desde SAE"


def test_precarga_no_sobrescribe_alumno_existente_ni_aplica_a_otros_estados(bd):
    bd.resultados[RUN] = fila_resultado(RUN, "nuevo")
    bd.contactos[RUN] = ("LUIS", "999", "l@x.cl")
    bd.estudiante_existe = True
    r = svc.precarga(usuario(), RUN, ANIO)
    assert r["ya_existe_en_rgm"] is True and "apoderado" not in r and "nombre_sugerido" not in r
    bd.resultados[RUN] = fila_resultado(RUN, "continua")
    assert svc.precarga(usuario(), RUN, ANIO)["aplica"] is False
    bd.lista = False
    assert svc.precarga(usuario(), RUN, ANIO) == {"lista_no_cargada": True, "aplica": False}


def test_precarga_permisos(bd):
    for u in (usuario("Visualizador_Colegio"), usuario("Docente_Jefe", alcance=frozenset())):
        with pytest.raises(HTTPException) as e:
            svc.precarga(u, RUN, ANIO)
        assert _codigo(e) == 403
