"""Relatório em CSV, no formato que o Excel em português abre direto."""

import csv
import random
from collections import Counter
from pathlib import Path

from disparo.contatos import ListaContatos
from disparo.historico import Historico
from disparo.mensagem import escolher

COLUNAS = ["numero", "nome", "status", "detalhe", "atualizado_em"]


def gerar_relatorio(
    lista: ListaContatos, variacoes: list[str], historico: Historico, destino: Path
) -> Counter[str]:
    linhas = []
    for contato in lista.contatos:
        registro = historico.obter(contato.numero)
        if registro:
            status, detalhe = registro.status.value, registro.detalhe
            quando = registro.atualizado_em.isoformat(sep=" ", timespec="seconds")
        else:
            preenchivel = escolher(variacoes, contato.campos, random.Random()) is not None
            status = "pendente" if preenchivel else "pulado"
            detalhe = "" if preenchivel else "falta um campo usado na mensagem"
            quando = ""
        nome = contato.campos.get("nome", "")
        linhas.append([contato.numero, nome, status, detalhe, quando])
    for invalido in lista.invalidos:
        detalhe = f"{invalido.motivo} (linha {invalido.linha})"
        linhas.append([invalido.valor, "", "invalido", detalhe, ""])

    with destino.open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(COLUNAS)
        escritor.writerows(linhas)
    return Counter(linha[2] for linha in linhas)
