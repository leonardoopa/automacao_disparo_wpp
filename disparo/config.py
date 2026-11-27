"""Configuração lida de variáveis de ambiente."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

INTERVALO_PISO = 30


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    api_url: str
    api_key: str
    instancia: str
    intervalo_min: int = 45
    intervalo_max: int = 60
    limite_diario: int = 100
    janela_inicio: time = time(9, 0)
    janela_fim: time = time(20, 0)
    fuso: ZoneInfo = ZoneInfo("America/Sao_Paulo")
    data_dir: Path = Path("/app/data")


def _obrigatoria(env: Mapping[str, str], nome: str) -> str:
    valor = env.get(nome, "").strip()
    if not valor:
        raise ConfigError(f"Defina a variável {nome} no arquivo .env.")
    return valor


def _inteiro(env: Mapping[str, str], nome: str, padrao: int) -> int:
    valor = env.get(nome, "").strip()
    if not valor:
        return padrao
    try:
        return int(valor)
    except ValueError:
        raise ConfigError(f"{nome} deve ser um número inteiro, não '{valor}'.") from None


def _horario(env: Mapping[str, str], nome: str, padrao: time) -> time:
    valor = env.get(nome, "").strip()
    if not valor:
        return padrao
    try:
        return datetime.strptime(valor, "%H:%M").time()
    except ValueError:
        raise ConfigError(f"{nome} deve estar no formato HH:MM, não '{valor}'.") from None


def carregar_config(env: Mapping[str, str]) -> Config:
    config = Config(
        api_url=_obrigatoria(env, "EVOLUTION_URL").rstrip("/"),
        api_key=_obrigatoria(env, "EVOLUTION_API_KEY"),
        instancia=_obrigatoria(env, "EVOLUTION_INSTANCE"),
        intervalo_min=_inteiro(env, "INTERVALO_MIN", Config.intervalo_min),
        intervalo_max=_inteiro(env, "INTERVALO_MAX", Config.intervalo_max),
        limite_diario=_inteiro(env, "LIMITE_DIARIO", Config.limite_diario),
        janela_inicio=_horario(env, "JANELA_INICIO", Config.janela_inicio),
        janela_fim=_horario(env, "JANELA_FIM", Config.janela_fim),
        data_dir=Path(env.get("DATA_DIR", "").strip() or Config.data_dir),
    )
    if config.intervalo_min < INTERVALO_PISO:
        raise ConfigError(f"INTERVALO_MIN não pode ser menor que {INTERVALO_PISO} segundos.")
    if config.intervalo_max < config.intervalo_min:
        raise ConfigError("INTERVALO_MAX não pode ser menor que INTERVALO_MIN.")
    if config.limite_diario < 1:
        raise ConfigError("LIMITE_DIARIO deve ser pelo menos 1.")
    if config.janela_fim <= config.janela_inicio:
        raise ConfigError("JANELA_FIM deve ser depois de JANELA_INICIO.")
    return config
