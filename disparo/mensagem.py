"""Texto da mensagem, variações, marcadores e imagens."""

import random
import re
from dataclasses import dataclass
from pathlib import Path

from disparo.contatos import ler_texto

MARCADOR = re.compile(r"\{(\w+)\}")
SEPARADOR = re.compile(r"^[ \t]*---[ \t]*$", re.MULTILINE)
EXTENSOES = {".jpg", ".jpeg", ".png", ".webp"}
TAMANHO_MAXIMO = 16 * 1024 * 1024


def _parece_imagem(dados: bytes) -> bool:
    """Confere a assinatura do arquivo: a extensão pode mentir (HEIC renomeado, por exemplo)."""
    jpeg = dados.startswith(b"\xff\xd8\xff")
    png = dados.startswith(b"\x89PNG\r\n\x1a\n")
    webp = dados.startswith(b"RIFF") and dados[8:12] == b"WEBP"
    return jpeg or png or webp


class MensagemError(ValueError):
    pass


@dataclass(frozen=True)
class Imagem:
    nome: str
    dados: bytes


def ler_variacoes(caminho: Path) -> list[str]:
    try:
        texto = ler_texto(caminho)
    except FileNotFoundError:
        raise MensagemError(f"Arquivo não encontrado: {caminho}") from None
    except (OSError, UnicodeError) as erro:
        raise MensagemError(str(erro)) from None
    texto = texto.replace("\r\n", "\n")
    variacoes = [parte.strip() for parte in SEPARADOR.split(texto)]
    variacoes = [v for v in variacoes if v]
    if not variacoes:
        raise MensagemError(f"O arquivo {caminho.name} está vazio.")
    return variacoes


def _marcadores(texto: str) -> set[str]:
    return {nome.lower() for nome in MARCADOR.findall(texto)}


def validar(variacoes: list[str], colunas: set[str]) -> None:
    desconhecidos = set().union(*map(_marcadores, variacoes)) - colunas
    if desconhecidos:
        lista = ", ".join(f"{{{nome}}}" for nome in sorted(desconhecidos))
        disponiveis = ", ".join(sorted(colunas))
        raise MensagemError(
            f"Marcador sem coluna no CSV: {lista}. Colunas disponíveis: {disponiveis}."
        )


def escolher(variacoes: list[str], campos: dict[str, str], rng: random.Random) -> str | None:
    """Sorteia uma variação que o contato consegue preencher e devolve o texto pronto."""
    preenchiveis = [
        v for v in variacoes if all(campos.get(m, "").strip() for m in _marcadores(v))
    ]
    if not preenchiveis:
        return None
    return MARCADOR.sub(
        lambda m: campos[m.group(1).lower()].strip(), rng.choice(preenchiveis)
    )


def ler_imagens(pasta: Path) -> list[Imagem]:
    if not pasta.exists():
        return []
    if not pasta.is_dir():
        raise MensagemError(f"{pasta.name} precisa ser uma pasta com as imagens.")
    imagens = []
    for arquivo in sorted(pasta.iterdir(), key=lambda p: p.name.lower()):
        if arquivo.name.startswith(".") or arquivo.is_dir():
            continue
        if arquivo.suffix.lower() not in EXTENSOES:
            raise MensagemError(
                f"Formato não suportado: {arquivo.name}. Use JPG, PNG ou WEBP."
            )
        dados = arquivo.read_bytes()
        if not dados or len(dados) > TAMANHO_MAXIMO:
            raise MensagemError(f"{arquivo.name} está vazia ou passa de 16 MB.")
        if not _parece_imagem(dados):
            raise MensagemError(
                f"{arquivo.name} não é uma imagem JPG, PNG ou WEBP. Exporte o arquivo de novo."
            )
        imagens.append(Imagem(arquivo.name, dados))
    return imagens
