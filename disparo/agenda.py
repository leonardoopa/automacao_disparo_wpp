"""Janela de envio, limite diário e intervalo entre envios."""

import random
from datetime import datetime, timedelta

from disparo.config import Config


def segundos_ate_liberar(agora: datetime, enviados_hoje: int, config: Config) -> float:
    """Zero se pode enviar agora; senão, quanto falta para a próxima abertura."""
    agora = agora.astimezone(config.fuso)
    tem_saldo = enviados_hoje < config.limite_diario
    if tem_saldo and config.janela_inicio <= agora.time() < config.janela_fim:
        return 0
    dia = agora.date()
    if not (tem_saldo and agora.time() < config.janela_inicio):
        dia += timedelta(days=1)
    abertura = datetime.combine(dia, config.janela_inicio, tzinfo=config.fuso)
    return abertura.timestamp() - agora.timestamp()


def sortear_intervalo(config: Config, rng: random.Random) -> float:
    return rng.uniform(config.intervalo_min, config.intervalo_max)
