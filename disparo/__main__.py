"""Linha de comando: simular, disparar e relatorio."""

import argparse
import fcntl
import math
import os
import random
import time
from collections.abc import Mapping
from datetime import datetime

from disparo.config import Config, ConfigError, carregar_config
from disparo.contatos import ContatosError, ListaContatos, ler_contatos
from disparo.envio import ParadaDeSeguranca, disparar
from disparo.evolution import ClienteEvolution
from disparo.historico import Historico
from disparo.mensagem import (
    Imagem,
    MensagemError,
    escolher,
    ler_imagens,
    ler_variacoes,
    validar,
)
from disparo.relatorio import gerar_relatorio

SAIDA_ENTRADA_INVALIDA = 1
SAIDA_PARADA = 2
SAIDA_EM_ANDAMENTO = 3
SAIDA_INTERROMPIDO = 130


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="disparo")
    comandos = parser.add_subparsers(dest="comando", required=True)
    comandos.add_parser("simular", help="mostra o que seria enviado, sem enviar")
    envio = comandos.add_parser("disparar", help="envia para os contatos pendentes")
    envio.add_argument(
        "--retentar-falhas", action="store_true", help="reenvia para quem ficou 'falhou'"
    )
    comandos.add_parser("relatorio", help="gera data/relatorio.csv")
    return parser.parse_args(argv)


def _simular(
    config: Config, lista: ListaContatos, variacoes: list[str], imagens: list[Imagem]
) -> int:
    if len(imagens) == 1:
        print(f"Envio em uma mensagem: {imagens[0].nome}, com o texto como legenda.")
    elif imagens:
        print("Ordem de envio: texto, " + ", ".join(i.nome for i in imagens))
    else:
        print("Nenhuma imagem em data/imagens: o envio será só de texto.")
    rng = random.Random()
    preenchiveis = 0
    for contato in lista.contatos:
        texto = escolher(variacoes, contato.campos, rng)
        if texto is None:
            print(f"\n{contato.numero}: pulado, falta um campo usado na mensagem.")
        else:
            preenchiveis += 1
            print(f"\n{contato.numero}:\n{texto}")
    if lista.invalidos:
        print("\nLinhas inválidas:")
        for invalido in lista.invalidos:
            print(f"  linha {invalido.linha}: '{invalido.valor}' ({invalido.motivo})")
    dias = math.ceil(preenchiveis / config.limite_diario)
    print(
        f"\n{preenchiveis} contatos para enviar, "
        f"{len(lista.contatos) - preenchiveis} pulados, "
        f"{len(lista.invalidos)} inválidos, {lista.duplicados} duplicados."
    )
    print(f"Duração estimada: {dias} dia(s), com {config.limite_diario} contatos por dia.")
    return 0


def _disparar(
    config: Config,
    lista: ListaContatos,
    variacoes: list[str],
    imagens: list[Imagem],
    retentar_falhas: bool,
) -> int:
    config.data_dir.mkdir(parents=True, exist_ok=True)
    with open(config.data_dir / "disparo.lock", "w") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Já existe um disparo em andamento. Pare o outro antes de começar.")
            return SAIDA_EM_ANDAMENTO
        historico = Historico(config.data_dir / "envios.db")
        try:
            resumo = disparar(
                config,
                lista.contatos,
                variacoes,
                historico,
                ClienteEvolution(config.api_url, config.api_key, config.instancia),
                agora=lambda: datetime.now(config.fuso),
                dormir=time.sleep,
                rng=random.Random(),
                imagens=imagens,
                retentar_falhas=retentar_falhas,
            )
        except ParadaDeSeguranca as parada:
            print(f"PARADA DE SEGURANÇA: {parada}")
            return SAIDA_PARADA
        finally:
            historico.fechar()
    print(
        f"Fim. Enviados: {resumo.enviados}. Falhas: {resumo.falhas}. "
        f"Incertos: {resumo.incertos}. Sem WhatsApp: {resumo.sem_whatsapp}. "
        f"Pulados: {resumo.pulados}."
    )
    return 0


def _relatorio(config: Config, lista: ListaContatos, variacoes: list[str]) -> int:
    destino = config.data_dir / "relatorio.csv"
    historico = Historico(config.data_dir / "envios.db")
    try:
        totais = gerar_relatorio(lista, variacoes, historico, destino)
    finally:
        historico.fechar()
    resumo = ", ".join(f"{status}: {total}" for status, total in sorted(totais.items()))
    print(f"Relatório salvo em data/{destino.name}. {resumo}")
    return 0


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    args = _argumentos(argv)
    try:
        config = carregar_config(os.environ if env is None else env)
        lista = ler_contatos(config.data_dir / "contatos.csv")
        variacoes = ler_variacoes(config.data_dir / "mensagem.txt")
        validar(variacoes, lista.colunas)
        imagens = ler_imagens(config.data_dir / "imagens")
        if args.comando == "simular":
            return _simular(config, lista, variacoes, imagens)
        if args.comando == "disparar":
            return _disparar(config, lista, variacoes, imagens, args.retentar_falhas)
        return _relatorio(config, lista, variacoes)
    except (ConfigError, ContatosError, MensagemError) as erro:
        print(f"Erro: {erro}")
        return SAIDA_ENTRADA_INVALIDA
    except PermissionError as erro:
        print(f"Erro: sem permissão para acessar {erro.filename}. Feche o arquivo e tente de novo.")
        return SAIDA_ENTRADA_INVALIDA
    except KeyboardInterrupt:
        print("Interrompido.")
        return SAIDA_INTERROMPIDO


if __name__ == "__main__":
    raise SystemExit(main())
