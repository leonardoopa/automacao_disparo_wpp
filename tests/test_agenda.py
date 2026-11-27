import random
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from disparo.agenda import segundos_ate_liberar, sortear_intervalo
from disparo.config import Config

SP = ZoneInfo("America/Sao_Paulo")
CONFIG = Config(api_url="http://api", api_key="k", instancia="i")


@pytest.mark.parametrize(
    "hora,minuto,enviados,esperado",
    [
        (10, 0, 0, 0),
        (8, 0, 0, 3600),
        (20, 0, 0, 46800),
        (19, 59, 99, 0),
        (10, 0, 100, 82800),
        (8, 0, 100, 90000),
    ],
)
def test_segundos_ate_liberar(hora, minuto, enviados, esperado):
    agora = datetime(2026, 11, 27, hora, minuto, tzinfo=SP)
    assert segundos_ate_liberar(agora, enviados, CONFIG) == esperado


def test_converte_para_o_fuso_configurado():
    meio_dia_utc = datetime(2026, 11, 27, 11, 0, tzinfo=timezone.utc)  # 08:00 em São Paulo
    assert segundos_ate_liberar(meio_dia_utc, 0, CONFIG) == 3600


def test_intervalo_dentro_da_faixa():
    rng = random.Random(1)
    sorteios = [sortear_intervalo(CONFIG, rng) for _ in range(200)]
    assert all(45 <= s <= 60 for s in sorteios)
    assert max(sorteios) - min(sorteios) > 5
