# -*- coding: utf-8 -*-
"""Si un resultado está abierto en Excel (bloqueado), el ETL no debe fallar: guarda una copia."""
import builtins

from etl.informe import abrir_escritura


def test_archivo_bloqueado_se_guarda_con_otro_nombre(tmp_path, monkeypatch, capsys):
    destino = tmp_path / "resumen_global.csv"
    abrir_real = builtins.open

    def abrir_falso(ruta, *a, **kw):
        if str(ruta) == str(destino):
            raise PermissionError(13, "Permission denied")
        return abrir_real(ruta, *a, **kw)

    monkeypatch.setattr(builtins, "open", abrir_falso)
    with abrir_escritura(destino, encoding="utf-8") as fh:
        fh.write("hola")
    copias = [p for p in tmp_path.iterdir() if p.name.startswith("resumen_global_")]
    assert len(copias) == 1 and copias[0].read_text(encoding="utf-8") == "hola"
    assert "está abierto en otro programa" in capsys.readouterr().out


def test_archivo_normal_se_escribe_donde_corresponde(tmp_path):
    destino = tmp_path / "x.csv"
    with abrir_escritura(destino, encoding="utf-8") as fh:
        fh.write("ok")
    assert destino.read_text(encoding="utf-8") == "ok"
