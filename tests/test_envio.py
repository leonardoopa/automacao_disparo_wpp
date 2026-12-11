import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from disparo.config import Config
from disparo.contatos import Contato
from disparo.envio import ParadaDeSeguranca, disparar
from disparo.evolution import EnvioIncerto, ErroEvolution, NumeroWhatsApp
from disparo.historico import Historico, Status
from disparo.mensagem import Imagem

T = datetime(2026, 11, 27, 10, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
A, B, C, D, E = (f"551198765000{i}" for i in range(5))
IMAGENS = [Imagem("01.png", b"1"), Imagem("02.png", b"2")]


class Relogio:
    def __init__(self, inicio):
        self.instante = inicio
        self.saltos = []

    def agora(self):
        return self.instante

    def dormir(self, segundos):
        if self.saltos:
            segundos = self.saltos.pop(0)
        self.instante += timedelta(seconds=segundos)


class ClienteFalso:
    def __init__(self, relogio):
        self.relogio = relogio
        self.estado = "open"
        self.numeros = {}
        self.erros = []  # um item por parte enviada: None ou a exceção
        self.envios = []
        self.chamadas = 0

    def estado_conexao(self):
        self.chamadas += 1
        return self.estado

    def verificar_numero(self, numero):
        self.chamadas += 1
        resposta = self.numeros.get(numero, NumeroWhatsApp(True, f"{numero}@s.whatsapp.net"))
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    def enviar_texto(self, destino, texto):
        self._enviar(destino, texto)

    def enviar_imagem(self, destino, imagem, legenda=""):
        self._enviar(destino, (imagem.nome, legenda))

    def _enviar(self, destino, conteudo):
        self.chamadas += 1
        erro = self.erros.pop(0) if self.erros else None
        if erro:
            raise erro
        self.envios.append((self.relogio.agora(), destino, conteudo))


class Cenario:
    def __init__(self, pasta, inicio=T, **config):
        self.config = Config(api_url="u", api_key="k", instancia="i", **config)
        self.relogio = Relogio(inicio)
        self.cliente = ClienteFalso(self.relogio)
        self.historico = Historico(pasta / "envios.db")

    def rodar(self, *numeros, variacoes=("Oi",), **opcoes):
        contatos = [Contato(n, {"numero": n, "nome": ""}) for n in numeros]
        return disparar(
            self.config, contatos, list(variacoes), self.historico, self.cliente,
            agora=self.relogio.agora, dormir=self.relogio.dormir,
            rng=random.Random(1), log=lambda _: None, **opcoes,
        )

    def status(self, numero):
        return self.historico.obter(numero).status


@pytest.fixture
def cenario(tmp_path):
    return Cenario(tmp_path)


def test_envia_com_intervalo(cenario):
    assert cenario.rodar(A, B).enviados == 2
    primeiro, segundo = cenario.cliente.envios
    assert 45 <= (segundo[0] - primeiro[0]).total_seconds() <= 60
    assert primeiro[1:] == (f"{A}@s.whatsapp.net", "Oi")
    assert cenario.status(A) == cenario.status(B) == Status.ENVIADO


def test_nao_reenvia(cenario):
    cenario.rodar(A, B)
    assert cenario.rodar(A, B).enviados == 0
    assert len(cenario.cliente.envios) == 2


def test_mesmo_jid_uma_vez(cenario):
    jid = NumeroWhatsApp(True, "551187654321@s.whatsapp.net")
    cenario.cliente.numeros = {"5511987654321": jid, "551187654321": jid}
    resumo = cenario.rodar("5511987654321", "551187654321")
    assert (resumo.enviados, resumo.pulados) == (1, 1)
    assert len(cenario.cliente.envios) == 1


def test_reinicio_respeita_intervalo(cenario):
    anterior = T - timedelta(seconds=5)
    cenario.historico.gravar("outro", Status.ENVIADO, anterior)
    cenario.rodar(A)
    assert (cenario.cliente.envios[0][0] - anterior).total_seconds() >= 45


def test_acorda_fora_da_janela(tmp_path):
    cenario = Cenario(tmp_path, inicio=T.replace(hour=8, minute=59))
    cenario.relogio.saltos = [12 * 3600]  # o computador dormiu durante a espera
    cenario.rodar(A, B)
    for quando, *_ in cenario.cliente.envios:
        assert quando.date() == T.date() + timedelta(days=1)
        assert time(9, 0) <= quando.time() < time(20, 0)


def test_limite_diario(tmp_path):
    cenario = Cenario(tmp_path, limite_diario=2)
    cenario.rodar(A, B, C)
    terceiro = cenario.cliente.envios[2][0]
    assert terceiro.date() == T.date() + timedelta(days=1)
    assert terceiro.time() >= time(9, 0)


def test_desconectado(cenario):
    cenario.cliente.estado = "close"
    with pytest.raises(ParadaDeSeguranca, match="close"):
        cenario.rodar(A, B)
    assert cenario.cliente.envios == []
    assert cenario.historico.todos() == []


def test_tres_falhas(cenario):
    cenario.cliente.erros = [ErroEvolution("x")] * 5
    with pytest.raises(ParadaDeSeguranca):
        cenario.rodar(A, B, C, D, E)
    assert [r.status for r in cenario.historico.todos()] == [Status.FALHOU] * 3


def test_falha_na_verificacao(cenario):
    cenario.cliente.numeros = {A: ErroEvolution("x")}
    assert cenario.rodar(A).falhas == 1
    assert cenario.status(A) == Status.FALHOU


def test_sucesso_zera_contador(cenario):
    erro = ErroEvolution("x")
    cenario.cliente.erros = [erro, erro, None, erro, erro]
    resumo = cenario.rodar(A, B, C, D, E)
    assert (resumo.enviados, resumo.falhas) == (1, 4)


def test_incerto_nao_reenvia(cenario):
    cenario.cliente.erros = [EnvioIncerto("x")]
    assert cenario.rodar(A).incertos == 1
    assert cenario.status(A) == Status.INCERTO
    cenario.rodar(A, retentar_falhas=True)
    assert cenario.cliente.envios == []


def test_estado_gravado_antes_do_envio(cenario):
    cenario.cliente.erros = [RuntimeError("queda no meio do envio")]
    with pytest.raises(RuntimeError):
        cenario.rodar(A)
    assert cenario.status(A) == Status.ENVIANDO
    cenario.rodar(A)
    assert cenario.status(A) == Status.INCERTO
    assert cenario.cliente.envios == []


def test_retenta_falha(cenario):
    cenario.cliente.erros = [ErroEvolution("x")]
    cenario.rodar(A)
    cenario.rodar(A)
    assert cenario.status(A) == Status.FALHOU
    cenario.rodar(A, retentar_falhas=True)
    assert cenario.status(A) == Status.ENVIADO


def test_sem_whatsapp(cenario):
    cenario.cliente.numeros = {A: NumeroWhatsApp(False, "x")}
    assert cenario.rodar(A).sem_whatsapp == 1
    assert cenario.status(A) == Status.SEM_WHATSAPP
    assert cenario.cliente.envios == []


def test_sem_campo(cenario):
    assert cenario.rodar(A, variacoes=("Oi {nome}",)).pulados == 1
    assert cenario.cliente.chamadas == 0


def test_texto_primeiro_e_depois_as_imagens(cenario):
    assert cenario.rodar(A, imagens=IMAGENS).enviados == 1
    envios = cenario.cliente.envios
    assert [e[2] for e in envios] == ["Oi", ("01.png", ""), ("02.png", "")]
    for anterior, seguinte in zip(envios, envios[1:]):
        assert 3 <= (seguinte[0] - anterior[0]).total_seconds() <= 6


def test_falha_no_texto(cenario):
    cenario.cliente.erros = [ErroEvolution("x")]
    cenario.rodar(A, imagens=IMAGENS)
    assert cenario.status(A) == Status.FALHOU
    assert cenario.cliente.envios == []


def test_falha_na_imagem_depois_do_texto(cenario):
    cenario.cliente.erros = [None, ErroEvolution("x")]
    assert cenario.rodar(A, imagens=IMAGENS).incertos == 1
    registro = cenario.historico.obter(A)
    assert registro.status == Status.INCERTO
    assert registro.detalhe.startswith("envio parcial: 1 de 3")


def test_uma_imagem_leva_o_texto_como_legenda(cenario):
    assert cenario.rodar(A, imagens=IMAGENS[:1]).enviados == 1
    assert [e[2] for e in cenario.cliente.envios] == [("01.png", "Oi")]


def test_falha_na_imagem_unica_e_falha(cenario):
    cenario.cliente.erros = [ErroEvolution("x")]
    cenario.rodar(A, imagens=IMAGENS[:1])
    assert cenario.status(A) == Status.FALHOU
