"""Por defecto los tests corren con el SAE abierto y sin tolerancia de sobrecupo (comportamiento base); los tests del cierre
SAE y de la tolerancia fijan esos valores explicitamente."""
import pytest

import config


@pytest.fixture(autouse=True)
def _config_base(monkeypatch):
    monkeypatch.setattr(config, "SAE_CIERRE_FECHA", "")
    monkeypatch.setattr(config, "SOBRECUPO_TOLERANCIA", 0)
