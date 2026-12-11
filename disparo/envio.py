"""Laço de envio: um contato por vez, com todas as proteções."""

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from disparo.agenda import segundos_ate_liberar, sortear_intervalo
from disparo.config import Config
from disparo.contatos import Contato
from disparo.evolution import ClienteEvolution, EnvioIncerto, ErroEvolution
from disparo.historico import Historico, Status
from disparo.mensagem import Imagem, escolher

FALHAS_SEGUIDAS_MAXIMAS = 3
FATIA_DE_ESPERA = 60
PAUSA_ENTRE_PARTES = (3, 6)


@dataclass
class Resumo:
    enviados: int = 0
    falhas: int = 0
    incertos: int = 0
    sem_whatsapp: int = 0
    pulados: int = 0


class ParadaDeSeguranca(Exception):
    pass


def _esperar(config, historico, proximo, agora, dormir, log) -> None:
    """Dorme em fatias e confere o relógio a cada uma (o computador pode suspender)."""
    avisado = False
    while True:
        instante = agora()
        hoje = instante.astimezone(config.fuso).date()
        janela = segundos_ate_liberar(instante, historico.enviados_no_dia(hoje), config)
        espera = max(janela, (proximo - instante).total_seconds())
        if espera <= 0:
            return
        if espera > FATIA_DE_ESPERA and not avisado:
            retomada = instante + timedelta(seconds=espera)
            log(f"Fora da janela ou no limite diário. Retomo em {retomada:%d/%m às %H:%M}.")
            avisado = True
        dormir(max(min(espera, FATIA_DE_ESPERA), 0.001))


def _entregar(cliente, jid, texto, imagens, dormir, rng) -> tuple[Status, str]:
    """Envia a mensagem e diz em que estado o contato ficou.

    Uma imagem só leva o texto como legenda. Com duas ou mais, o texto vai antes.
    """
    if len(imagens) == 1:
        partes = [lambda: cliente.enviar_imagem(jid, imagens[0], texto)]
    else:
        partes = [lambda: cliente.enviar_texto(jid, texto)]
        partes += [lambda imagem=imagem: cliente.enviar_imagem(jid, imagem) for imagem in imagens]
    entregues = 0
    try:
        for enviar in partes:
            if entregues:
                dormir(rng.uniform(*PAUSA_ENTRE_PARTES))
            enviar()
            entregues += 1
    except (ErroEvolution, EnvioIncerto) as erro:
        if entregues:
            return Status.INCERTO, f"envio parcial: {entregues} de {len(partes)}. {erro}"
        status = Status.INCERTO if isinstance(erro, EnvioIncerto) else Status.FALHOU
        return status, str(erro)
    return Status.ENVIADO, ""


def disparar(
    config: Config,
    contatos: list[Contato],
    variacoes: list[str],
    historico: Historico,
    cliente: ClienteEvolution,
    *,
    agora: Callable[[], datetime],
    dormir: Callable[[float], None],
    rng: random.Random,
    imagens: Sequence[Imagem] = (),
    retentar_falhas: bool = False,
    log: Callable[[str], None] = print,
) -> Resumo:
    resumo = Resumo()
    historico.marcar_interrompidos()

    def sortear_proximo() -> datetime:
        return agora() + timedelta(seconds=sortear_intervalo(config, rng))

    ultima = historico.ultima_atividade()
    proximo = (
        ultima + timedelta(seconds=sortear_intervalo(config, rng)) if ultima else agora()
    )
    falhas_seguidas = 0
    pendentes = [c for c in contatos if historico.pode_enviar(c.numero, retentar_falhas)]
    log(f"{len(pendentes)} contatos pendentes.")

    for posicao, contato in enumerate(pendentes, 1):
        prefixo = f"[{posicao}/{len(pendentes)}] {contato.numero}:"
        texto = escolher(variacoes, contato.campos, rng)
        if texto is None:
            resumo.pulados += 1
            log(f"{prefixo} pulado, falta um campo usado na mensagem.")
            continue

        _esperar(config, historico, proximo, agora, dormir, log)
        estado = cliente.estado_conexao()
        if estado != "open":
            raise ParadaDeSeguranca(
                f"O WhatsApp não está conectado (estado: {estado}). "
                "Conecte a instância no manager e rode de novo."
            )

        jid = None
        try:
            numero = cliente.verificar_numero(contato.numero)
        except ErroEvolution as erro:
            status, detalhe = Status.FALHOU, str(erro)
        else:
            jid = numero.jid
            if not numero.existe:
                status, detalhe = Status.SEM_WHATSAPP, ""
            elif historico.jid_ja_contatado(jid):
                resumo.pulados += 1
                log(f"{prefixo} pulado, essa conta já recebeu por outro número.")
                proximo = sortear_proximo()
                continue
            else:
                historico.gravar(contato.numero, Status.ENVIANDO, agora(), jid=jid)
                status, detalhe = _entregar(cliente, jid, texto, imagens, dormir, rng)

        historico.gravar(contato.numero, status, agora(), jid=jid, detalhe=detalhe)
        proximo = sortear_proximo()
        log(f"{prefixo} {status.value}. {detalhe}".rstrip())

        if status == Status.ENVIADO:
            resumo.enviados += 1
            falhas_seguidas = 0
        elif status == Status.SEM_WHATSAPP:
            resumo.sem_whatsapp += 1
        else:
            if status == Status.INCERTO:
                resumo.incertos += 1
            else:
                resumo.falhas += 1
            falhas_seguidas += 1
            if falhas_seguidas >= FALHAS_SEGUIDAS_MAXIMAS:
                raise ParadaDeSeguranca(
                    f"{falhas_seguidas} falhas seguidas. "
                    "Confira o WhatsApp antes de continuar."
                )

    return resumo
