"""Leitura da lista de contatos e tratamento dos números."""

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

CARACTERES_VALIDOS = re.compile(r"[0-9 +\-().]+")
CODIFICACOES = ("utf-8-sig", "cp1252")
# 55, DDD sem zeros e então celular (9 e mais 8 dígitos) ou número de 8 dígitos.
NUMERO_BRASILEIRO = re.compile(r"55[1-9]{2}(9\d{8}|[2-9]\d{7})")


class ContatosError(ValueError):
    pass


@dataclass(frozen=True)
class Contato:
    numero: str
    campos: dict[str, str]


@dataclass(frozen=True)
class Invalido:
    linha: int
    valor: str
    motivo: str


@dataclass(frozen=True)
class ListaContatos:
    contatos: list[Contato]
    invalidos: list[Invalido]
    duplicados: int
    colunas: set[str]


def ler_texto(caminho: Path) -> str:
    """Lê um arquivo em UTF-8 ou, se não for, na codificação do Excel no Windows."""
    dados = caminho.read_bytes()
    for codificacao in CODIFICACOES:
        try:
            return dados.decode(codificacao)
        except UnicodeDecodeError:
            continue
    raise UnicodeError(f"Não foi possível ler {caminho.name}. Salve o arquivo em UTF-8.")


def normalizar_numero(bruto: str) -> str | None:
    texto = bruto.strip()
    if not CARACTERES_VALIDOS.fullmatch(texto):
        return None
    texto = re.sub(r"\.0{1,2}$", "", texto)
    digitos = re.sub(r"\D", "", texto)
    if not texto.startswith("+"):
        digitos = digitos.lstrip("0")
        if len(digitos) in (10, 11):
            digitos = "55" + digitos
    # Só aceita o formato exato: na dúvida, não envia para um número que pode ser de outra pessoa.
    return digitos if NUMERO_BRASILEIRO.fullmatch(digitos) else None


def _nome_coluna(cabecalho: str) -> str:
    nome = cabecalho.strip().lower()
    return "numero" if nome == "número" else nome


def ler_contatos(caminho: Path) -> ListaContatos:
    try:
        texto = ler_texto(caminho)
    except FileNotFoundError:
        raise ContatosError(f"Arquivo não encontrado: {caminho}") from None
    except (OSError, UnicodeError) as erro:
        raise ContatosError(str(erro)) from None

    primeira_linha = texto.split("\n", 1)[0]
    separador = ";" if primeira_linha.count(";") > primeira_linha.count(",") else ","
    leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=separador)
    cabecalho = [_nome_coluna(c) for c in next(leitor, [])]
    if "numero" not in cabecalho:
        raise ContatosError(
            f"A primeira linha de {caminho.name} precisa ter a coluna 'numero'."
        )

    contatos: list[Contato] = []
    invalidos: list[Invalido] = []
    vistos: set[str] = set()
    duplicados = 0
    for valores in leitor:
        valores = [v.strip() for v in valores]
        if not any(valores):
            continue
        valores += [""] * (len(cabecalho) - len(valores))
        campos = dict(zip(cabecalho, valores))
        bruto = campos["numero"]
        if any(valores[len(cabecalho):]):
            invalidos.append(
                Invalido(leitor.line_num, separador.join(valores), "linha com colunas a mais")
            )
            continue
        numero = normalizar_numero(bruto)
        if numero is None:
            invalidos.append(Invalido(leitor.line_num, bruto, "não é um número do Brasil com DDD"))
        elif numero in vistos:
            duplicados += 1
        else:
            vistos.add(numero)
            contatos.append(Contato(numero, {**campos, "numero": numero}))
    colunas = {c for c in cabecalho if c}
    return ListaContatos(contatos, invalidos, duplicados, colunas)
