"""Lista SAE en CSV (carga masiva), carga por carpeta, colegios sin SAE (script 26) y no bloqueo sin lista. Sin BD ni red."""
import importlib.util
import re
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

from services import sae_parser, sae_service as svc
from tests.test_sae_datos import ARCHIVO, COLEGIO, bd  # noqa: F401  (fixture)

CAB = "rbd;ens;grado;curso;run;nombre;estado;apoderado;celular;email;contactos_raw;sede"
G7 = "7° básico - mañana tarde - no definido"
NOMBRE = "lista_admision_1502_2026-12-09 (2).csv"


def _csv(filas, cab=CAB, rbd="1502"):
    lineas = [cab]
    for run, estado, extra in filas:
        celular, email = extra if extra else ("98765432", "a@b.cl")
        lineas.append(f"{rbd};110;7;{G7};{run};JUAN PEREZ SOTO;{estado};MARIA SOTO;{celular};{email};raw;")
    return ("\ufeff" + "\n".join(lineas) + "\n").encode("utf-8")


def _validos():
    return [("24550424-1", "ALUMNO NUEVO", None), ("24584542-1 (100447713-4)", "ALUMNO CONTINUA", ("", "No ingresado")),
            ("24596053-0", "ALUMNO SE VA", None)]


def test_csv_lee_alumnos_estados_grado_y_contactos():
    r = sae_parser.leer_lista_sae(_csv(_validos()), NOMBRE, 2027)
    assert (r["rbd"], r["anio"]) == ("1502", 2027)
    assert r["resumen"]["total"] == 3 and (r["resumen"]["nuevo"], r["resumen"]["continua"], r["resumen"]["se_va"]) == (1, 1, 1)
    a, b, c = r["filas"]
    assert a["run"] == "24550424-1" and a["estado_sae"] == "nuevo" and a["cod_tipo_ensenanza"] == 110 and a["cod_grado"] == 7
    assert a["jornada"] == "mañana tarde" and a["apoderado_celular"] == "98765432" and a["apoderado_email"] == "a@b.cl"
    assert b["run"] == "24584542-1" and b["apoderado_celular"] is None and b["apoderado_email"] is None
    assert c["estado_sae"] == "se_va"


def test_csv_anio_es_el_parametro_no_el_del_nombre():
    assert sae_parser.leer_lista_sae(_csv(_validos()), NOMBRE)["anio"] is None
    assert sae_parser.leer_lista_sae(_csv(_validos()), NOMBRE, 2027)["anio"] == 2027


def test_csv_invalidas_duplicadas_y_estado_desconocido():
    filas = _validos() + [("11111111-2", "ALUMNO NUEVO", None), ("24550424-1", "ALUMNO NUEVO", None), ("24550424-2", "", None),
                          ("24611470-9", "LISTA DE ESPERA", None)]
    r = sae_parser.leer_lista_sae(_csv(filas), NOMBRE, 2027)
    assert r["resumen"]["invalidas"] >= 2
    motivos = {i["motivo"] for i in r["invalidas"]}
    assert "RUT duplicado en el archivo" in motivos and "RUT no valido o vacio" in motivos
    assert all("run" in i for i in r["invalidas"])


def test_csv_rbd_del_contenido_debe_calzar_con_el_nombre():
    with pytest.raises(HTTPException) as e:
        sae_parser.leer_lista_sae(_csv(_validos(), rbd="1506"), NOMBRE, 2027)
    assert e.value.status_code == 422
    assert sae_parser.leer_lista_sae(_csv(_validos(), rbd="1506"), "otro.csv", 2027)["rbd"] == "1506"


def test_csv_encabezado_incompleto_y_vacio():
    with pytest.raises(HTTPException) as e:
        sae_parser.leer_lista_sae(b"a;b\n1;2\n", NOMBRE, 2027)
    assert e.value.status_code == 422
    with pytest.raises(HTTPException):
        sae_parser.leer_lista_sae(b"", NOMBRE, 2027)


def test_csv_latin1_y_xlsx_siguen_funcionando():
    contenido = _csv(_validos()).decode("utf-8").lstrip("\ufeff").encode("latin-1")
    assert sae_parser.leer_lista_sae(contenido, NOMBRE, 2027)["resumen"]["total"] == 3
    r = sae_parser.leer_lista_sae(ARCHIVO, "ListaResultadoAdmision1520_Año_2027 (6).xlsx")
    assert (r["rbd"], r["anio"], r["resumen"]["total"]) == ("1520", 2027, 3)


def test_cargar_lista_csv_exige_anio_y_aplica(bd):  # noqa: F811
    b = bd(rbd="1502")
    with pytest.raises(HTTPException) as e:
        svc.cargar_lista(COLEGIO, 17, _csv(_validos()), NOMBRE, False)
    assert e.value.status_code == 422
    r = svc.cargar_lista(COLEGIO, 17, _csv(_validos()), NOMBRE, True, anio=2027)
    assert r["aplicado"] and r["anio"] == 2027 and r["rbd"] == "1502"
    assert b.commits == 1 and len(b.insertados) == 3


# --- una lista cargada pasa el paso SAE de 'no_aplica' a 'cargada' ---
class _CurProceso:
    def __init__(self, rowcount):
        self.rowcount, self.sqls = rowcount, []

    def execute(self, sql, params=None):
        self.sqls.append(" ".join(sql.split()))


def test_cargar_lista_pasa_no_aplica_a_cargada_y_registra_evento(monkeypatch):
    monkeypatch.setattr(svc, "existe_tabla", lambda cur, t: True)
    cur = _CurProceso(rowcount=1)
    svc._marcar_proceso_sae_cargada(cur, 2027, 17, 5)
    assert "SET sae_estado = 'cargada'" in cur.sqls[0] and "sae_estado = 'no_aplica'" in cur.sqls[0]
    assert "proceso_anual_evento" in cur.sqls[1] and "'sae_cargada'" in cur.sqls[1]
    assert not re.search(r"SET .*\bestado = ", cur.sqls[0])


def test_cargar_lista_sin_fila_o_sin_tabla_no_registra_nada(monkeypatch):
    monkeypatch.setattr(svc, "existe_tabla", lambda cur, t: True)
    cur = _CurProceso(rowcount=0)
    svc._marcar_proceso_sae_cargada(cur, 2027, 17, 5)
    assert len(cur.sqls) == 1
    monkeypatch.setattr(svc, "existe_tabla", lambda cur, t: False)
    cur = _CurProceso(rowcount=1)
    svc._marcar_proceso_sae_cargada(cur, 2027, 17, 5)
    assert cur.sqls == []


def test_escribir_carga_llama_al_cambio_del_proceso(bd):  # noqa: F811
    b = bd()
    parsed = sae_parser.leer_lista_sae(ARCHIVO, "ListaResultadoAdmision1520_Año_2027 (6).xlsx")
    from tests.test_sae_datos import Cur
    svc.escribir_carga(Cur(b), 2027, 17, "a.xlsx", "x", parsed, 5)
    assert any("UPDATE matriculas.proceso_anual SET sae_estado = 'cargada'" in s for s in b.sqls)


# --- sin lista, las reglas defensivas de matricula no bloquean ---
def test_sin_lista_vigente_no_bloquea_ni_exige_excepcion(bd):  # noqa: F811
    from tests.test_sae_datos import Cur
    b = bd()  # tablas existen, sin carga vigente
    for run in ("24550424-1", "99999999-9", None):
        ev = svc.exigir_permiso_matricula(Cur(b), COLEGIO, 2027, 17, run=run)
        assert ev["accion"] == "permitir" and ev["codigo"] == "lista_no_cargada" and ev["lista_cargada"] is False


# --- script 26 ---
RUTA26 = Path(__file__).resolve().parent.parent / "produccion" / "26_sae_no_aplica.py"
_spec = importlib.util.spec_from_file_location("sae_no_aplica", RUTA26)
s26 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s26)


def test_decidir_por_colegio():
    assert s26.decidir("1502", None) == "crear"
    assert s26.decidir("1502", {"estado": "en_configuracion", "sae_estado": "pendiente"}) == "actualizar"
    assert s26.decidir("1502", {"estado": "no_iniciado", "sae_estado": "pendiente"}) == "actualizar"
    assert s26.decidir("1502", {"estado": "activo", "sae_estado": "no_aplica"}).startswith("omitir")
    assert s26.decidir("1502", {"estado": "activo", "sae_estado": "cargada"}).startswith("omitir")
    assert s26.decidir("1502", {"estado": "cerrado", "sae_estado": "pendiente"}).startswith("omitir")
    assert s26.decidir("1520", None).startswith("omitir")


def test_motivo_cumple_el_minimo_del_proceso_anual():
    import reglas_proceso_anual as rpa
    assert s26.motivo(2027) == "El establecimiento no participa del Sistema de Admisión Escolar 2027 (sin lista de resultados)."
    assert rpa.MOTIVO_MIN <= len(s26.motivo(2027)) <= rpa.MOTIVO_MAX


def test_aplicar_colegio_no_cambia_el_estado_y_deja_evento():
    cur = _CurProceso(rowcount=1)
    cur.params = []
    original = cur.execute
    cur.execute = lambda sql, params=None: (original(sql, params), cur.params.append(params))
    s26.aplicar_colegio(cur, 8, 2027, "crear")
    assert "INSERT INTO matriculas.proceso_anual (id_establecimiento, anio, sae_estado, sae_motivo_no_aplica)" in cur.sqls[0]
    assert "estado)" not in cur.sqls[0].replace("sae_estado", "")
    assert cur.params[0] == (8, 2027, s26.motivo(2027))
    assert "proceso_anual_evento" in cur.sqls[1] and cur.params[1][2] == "sae_no_aplica_automatico"
    cur2 = _CurProceso(rowcount=1)
    s26.aplicar_colegio(cur2, 8, 2027, "actualizar")
    assert cur2.sqls[0].startswith("UPDATE matriculas.proceso_anual SET sae_estado = 'no_aplica'")
    assert not re.search(r"SET .*\bestado = ", cur2.sqls[0]) and "sae_estado = 'pendiente'" in cur2.sqls[0]


def test_seleccionar_excluye_colegios_con_lista_vigente():
    class C:
        def __init__(self):
            self.sql = ""

        def execute(self, sql, params=None):
            self.sql = " ".join(sql.split())

        def fetchone(self):
            return None

        def fetchall(self):
            return [(8, "1502 ", "Escuela X", None, None), (9, "1520", "Liceo", "activo", "no_aplica")]
    c = C()
    r = s26.seleccionar(c, 2027)
    assert "NOT EXISTS (SELECT 1 FROM matriculas.sae_carga" in c.sql and "c.estado = 'vigente'" in c.sql
    assert r[0] == (8, "1502", "Escuela X", None) and r[1][3] == {"estado": "activo", "sae_estado": "no_aplica"}


# --- script 19: carpeta ---
RUTA19 = Path(__file__).resolve().parent.parent / "produccion" / "19_cargar_lista_sae.py"
_spec19 = importlib.util.spec_from_file_location("cargar_lista_sae", RUTA19)
s19 = importlib.util.module_from_spec(_spec19)
_spec19.loader.exec_module(s19)


def test_script_19_carpeta_solo_parser_no_imprime_datos_personales(tmp_path, monkeypatch, capsys):
    (tmp_path / "lista_admision_1502_2026-12-09 (2).csv").write_bytes(_csv(_validos()))
    (tmp_path / "lista_admision_1506_2026-12-09.csv").write_bytes(_csv(_validos(), rbd="1507"))  # RBD no calza: error
    (tmp_path / "notas.txt").write_text("x")
    monkeypatch.setattr(sys, "argv", ["19", "--carpeta", str(tmp_path), "--anio", "2027", "--solo-parser"])
    assert s19.main() == 1
    salida = capsys.readouterr().out
    assert "RBD: 1502  Anio: 2027" in salida and "Alumnos: 3" in salida and "no coincide" in salida
    for dato in ("24550424", "JUAN", "MARIA", "98765432", "a@b.cl"):
        assert dato not in salida
    assert [f.name for f in s19._archivos(str(tmp_path))] == ["lista_admision_1502_2026-12-09 (2).csv", "lista_admision_1506_2026-12-09.csv"]


def test_script_19_resumen_por_colegio(capsys):
    s19._resumen_final([
        {"archivo": "a.csv", "rbd": "1502", "estado": "cargada", "total": 3, "continua": 1, "nuevo": 1, "se_va": 1, "desconocido": 0, "invalidas": 0},
        {"archivo": "b.csv", "rbd": "9999", "estado": "RBD no encontrado", "total": 2, "continua": 2, "nuevo": 0, "se_va": 0, "desconocido": 0, "invalidas": 1},
    ], True)
    salida = capsys.readouterr().out
    assert "1502" in salida and "RBD no encontrado" in salida and "con problema: 1" in salida
