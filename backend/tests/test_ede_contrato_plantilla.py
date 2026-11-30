"""Contrato contra la plantilla oficial del Mineduc: columnas existentes y llaves foráneas de catálogos válidas.
Se omite si no hay sqlcipher3 o no se encuentra la plantilla (variable EDE_PLANTILLA o carpeta 'csv pruebas')."""
import datetime
import os

import pytest

from ede_export import constantes as K
from ede_export import referencias
from ede_export.construccion import construir_tablas
from ede_fixtures import apo as _apo, datos_local as _datos, lectura as _lectura, mat as _mat

CLAVE = "BD en blanco solo con parámetros definidos por Enlaces-Mineduc"  # clave pública de la plantilla vacía
_RUTA_DEFECTO = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "csv pruebas", "libro-digital",
                                              "DockerEdeCode", "ede", "ede", "ceds-nds-v7_1_encryptedD3.db"))
_PRINCIPAL = r"C:/github/matricula/csv pruebas/libro-digital/DockerEdeCode/ede/ede/ceds-nds-v7_1_encryptedD3.db"


def test_catalogos_instantanea_carga():
    ref = referencias.ref_chile()
    assert len(ref["RefState"]) == 16 and len(ref["RefCounty"]) >= 340
    assert referencias.pais_por_iso("CL")["id"] == 45
    assert referencias.comuna_por_nombre("Valparaíso")["code"].startswith("05")
    assert len(referencias.lista_oficial("modalidadesList")) == 3
    assert "310.01:1º medio" in referencias.lista_oficial("gradoList")


@pytest.fixture(scope="module")
def plantilla():
    sqlcipher = pytest.importorskip("sqlcipher3.dbapi2", reason="sin sqlcipher3")
    ruta = next((r for r in (os.environ.get("EDE_PLANTILLA"), _RUTA_DEFECTO, _PRINCIPAL) if r and os.path.exists(r)), None)
    if ruta is None:
        pytest.skip("plantilla oficial no disponible")
    c = sqlcipher.connect(ruta)
    c.execute(f"PRAGMA key='{CLAVE}'")
    c.execute("PRAGMA cipher_compatibility = 3")
    yield c
    c.close()


def _tablas_sinteticas():
    mats = [_mat(1), _mat(2, estado="Retirada", fecha_retiro=datetime.date(2026, 6, 1), es_excedente=True,
                         es_alumno_practica=True, cod_tipo_ensenanza=110, cod_grado=8)]
    lectura = {**_lectura(mats, [_apo(101), _apo(102)]), "salud": {1: {"nee": "x"}}}
    tablas, _ = construir_tablas(lectura, _datos(), relleno=True, incluir_salud=True)
    return tablas

def test_columnas_existen_en_la_tabla_de_la_plantilla(plantilla):
    for tabla, columnas in K.COLUMNAS.items():
        reales = {r[1] for r in plantilla.execute(f'PRAGMA table_info("{tabla}")')}
        assert reales, f"la plantilla no tiene la tabla {tabla}"
        assert set(columnas) <= reales, (tabla, set(columnas) - reales)


def test_no_se_exportan_tablas_ref_ni_role():
    assert not any(t.startswith("Ref") or t in ("Role", "Document") for t in K.COLUMNAS)


def test_fk_de_catalogo_existen_en_su_ref(plantilla):
    tablas = _tablas_sinteticas()
    verificados = 0
    for tabla, filas in tablas.items():
        for fila in filas:
            for col, valor in fila.items():
                ref = K.FK_REF.get(col)
                if ref is None or valor is None:
                    continue
                existe = plantilla.execute(f'SELECT 1 FROM "{ref}" WHERE "{col}" = ?', (valor,)).fetchone()
                assert existe, f"{tabla}.{col}={valor} no existe en {ref}"
                verificados += 1
    assert verificados > 50


def test_roles_y_organizacion_de_plantilla(plantilla):
    tablas = _tablas_sinteticas()
    roles = {r[0] for r in plantilla.execute("SELECT RoleId FROM Role")}
    assert {f["RoleId"] for f in tablas["OrganizationPersonRole"]} <= roles
    assert plantilla.execute("SELECT 1 FROM Organization WHERE OrganizationId = 1").fetchone()
    assert 1 not in {o["OrganizationId"] for o in tablas["Organization"]}
