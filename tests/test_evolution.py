import base64

import pytest
import requests

from disparo.evolution import (
    ClienteEvolution,
    EnvioIncerto,
    ErroEvolution,
    NumeroWhatsApp,
)
from disparo.mensagem import Imagem


class Resposta:
    def __init__(self, status=200, corpo=None):
        self.status_code = status
        self._corpo = corpo
        self.text = str(corpo)

    def json(self):
        if self._corpo is None:
            raise ValueError("sem JSON")
        return self._corpo


class Sessao:
    def __init__(self, resultado):
        self.resultado = resultado
        self.chamadas = []

    def request(self, metodo, url, headers=None, json=None, timeout=None):
        self.chamadas.append((metodo, url, headers, json, timeout))
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado


def cliente(resultado, instancia="disparo"):
    sessao = Sessao(resultado)
    return ClienteEvolution("http://api:8080/", "chave", instancia, session=sessao), sessao


def test_estado_conexao():
    c, s = cliente(Resposta(200, {"instance": {"instanceName": "disparo", "state": "open"}}))
    assert c.estado_conexao() == "open"
    assert s.chamadas == [
        ("GET", "http://api:8080/instance/connectionState/disparo",
         {"apikey": "chave"}, None, 30)
    ]


@pytest.mark.parametrize(
    "resultado",
    [
        Resposta(404, {"error": "Not Found"}),
        Resposta(200, {"instance": {"instanceName": "disparo"}}),
        Resposta(200, None),
        requests.ConnectionError("recusada"),
    ],
)
def test_estado_indisponivel(resultado):
    c, _ = cliente(resultado)
    assert c.estado_conexao() == "indisponivel"


def test_verificar_numero():
    corpo = [{"jid": "551187654321@s.whatsapp.net", "exists": True, "number": "5511987654321"}]
    c, s = cliente(Resposta(200, corpo))
    assert c.verificar_numero("5511987654321") == NumeroWhatsApp(
        True, "551187654321@s.whatsapp.net")
    metodo, url, headers, json, _ = s.chamadas[0]
    assert (metodo, url) == ("POST", "http://api:8080/chat/whatsappNumbers/disparo")
    assert headers == {"apikey": "chave"}
    assert json == {"numbers": ["5511987654321"]}


@pytest.mark.parametrize(
    "resultado",
    [
        Resposta(200, []),
        Resposta(200, [{"number": "1"}]),
        Resposta(500, {"error": "x"}),
        requests.ReadTimeout("demorou"),
    ],
)
def test_verificar_numero_com_erro(resultado):
    c, _ = cliente(resultado)
    with pytest.raises(ErroEvolution):
        c.verificar_numero("1")


def test_enviar_texto():
    c, s = cliente(Resposta(201, {"key": {"id": "x"}}))
    c.enviar_texto("j@s.whatsapp.net", "Oi")
    metodo, url, headers, json, timeout = s.chamadas[0]
    assert (metodo, url) == ("POST", "http://api:8080/message/sendText/disparo")
    assert headers == {"apikey": "chave"}
    assert json == {"number": "j@s.whatsapp.net", "text": "Oi"}
    assert len(s.chamadas) == 1


@pytest.mark.parametrize(
    "resultado,erro",
    [
        # A API devolve 400 também para erros que acontecem depois de enviar.
        (Resposta(400, {"response": {"message": ["Error: Connection Closed"]}}), EnvioIncerto),
        (Resposta(400, {"error": "x"}), EnvioIncerto),
        (Resposta(400, None), EnvioIncerto),
        (Resposta(429, {"error": "x"}), EnvioIncerto),
        # Rejeições que acontecem com certeza antes do envio.
        (Resposta(400, {"response": {"message": [{"jid": "j", "exists": False}]}}), ErroEvolution),
        (Resposta(401, {"error": "x"}), ErroEvolution),
        (Resposta(403, {"error": "x"}), ErroEvolution),
        (Resposta(404, {"error": "x"}), ErroEvolution),
        (Resposta(413, None), ErroEvolution),
        (requests.ConnectTimeout("sem conexão"), ErroEvolution),
        (Resposta(500, {"error": "x"}), EnvioIncerto),
        (Resposta(302, {}), EnvioIncerto),
        (requests.ReadTimeout("demorou"), EnvioIncerto),
        (requests.ConnectionError("caiu"), EnvioIncerto),
    ],
)
def test_erros_de_envio(resultado, erro):
    c, s = cliente(resultado)
    with pytest.raises(erro):
        c.enviar_texto("j", "Oi")
    assert len(s.chamadas) == 1


@pytest.mark.parametrize("legenda,extra", [("Oi", {"caption": "Oi"}), ("", {})])
def test_enviar_imagem(legenda, extra):
    c, s = cliente(Resposta(201, {}))
    c.enviar_imagem("j", Imagem("01.png", b"\x89PNG"), legenda)
    metodo, url, headers, json, timeout = s.chamadas[0]
    assert (metodo, url) == ("POST", "http://api:8080/message/sendMedia/disparo")
    assert headers == {"apikey": "chave"}
    assert json == {
        "number": "j",
        "mediatype": "image",
        "media": base64.b64encode(b"\x89PNG").decode(),
        **extra,
    }
    assert timeout == 60


def test_instancia_codificada_na_url():
    c, s = cliente(Resposta(201, {}), instancia="meu disparo")
    c.enviar_texto("j", "Oi")
    assert s.chamadas[0][1] == "http://api:8080/message/sendText/meu%20disparo"
