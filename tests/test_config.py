from datetime import time
from pathlib import Path

import pytest

from disparo.config import ConfigError, carregar_config

BASE = {
    "EVOLUTION_URL": "http://api:8080",
    "EVOLUTION_API_KEY": "chave-teste",
    "EVOLUTION_INSTANCE": "disparo",
}


def test_padroes():
    c = carregar_config(BASE)
    assert (c.api_url, c.api_key, c.instancia) == ("http://api:8080", "chave-teste", "disparo")
    assert (c.intervalo_min, c.intervalo_max, c.limite_diario) == (45, 60, 100)
    assert (c.janela_inicio, c.janela_fim) == (time(9, 0), time(20, 0))
    assert str(c.fuso) == "America/Sao_Paulo"
    assert c.data_dir == Path("/app/data")


def test_valores_do_ambiente():
    c = carregar_config(
        {**BASE, "INTERVALO_MIN": "30", "INTERVALO_MAX": "90", "LIMITE_DIARIO": "20",
         "JANELA_INICIO": "08:30", "JANELA_FIM": "18:00", "DATA_DIR": "/tmp/x"}
    )
    assert (c.intervalo_min, c.intervalo_max, c.limite_diario) == (30, 90, 20)
    assert (c.janela_inicio, c.janela_fim) == (time(8, 30), time(18, 0))
    assert c.data_dir == Path("/tmp/x")


@pytest.mark.parametrize(
    "extra,variavel",
    [
        ({"INTERVALO_MIN": "29"}, "INTERVALO_MIN"),
        ({"INTERVALO_MIN": "61"}, "INTERVALO_MAX"),
        ({"LIMITE_DIARIO": "0"}, "LIMITE_DIARIO"),
        ({"LIMITE_DIARIO": "cem"}, "LIMITE_DIARIO"),
        ({"JANELA_INICIO": "20:00", "JANELA_FIM": "09:00"}, "JANELA_FIM"),
        ({"JANELA_INICIO": "9h"}, "JANELA_INICIO"),
        ({"EVOLUTION_API_KEY": ""}, "EVOLUTION_API_KEY"),
    ],
)
def test_recusa(extra, variavel):
    with pytest.raises(ConfigError, match=variavel):
        carregar_config({**BASE, **extra})
