"""Cliente HTTP da Evolution API (v2.3.8)."""

import base64
from dataclasses import dataclass
from urllib.parse import quote

import requests

from disparo.mensagem import Imagem

TIMEOUT_IMAGEM = 60
# Respostas dadas antes de a API tentar enviar.
STATUS_ANTES_DO_ENVIO = (401, 403, 404, 413)


class ErroEvolution(Exception):
    """A chamada falhou e, com certeza, nada foi enviado."""


class EnvioIncerto(Exception):
    """Não dá para saber se a mensagem saiu."""


@dataclass(frozen=True)
class NumeroWhatsApp:
    existe: bool
    jid: str


def _numero_recusado(resposta) -> bool:
    """A API devolve 400 tanto antes quanto depois de enviar (v2.3.8).

    Só a recusa de um número sem WhatsApp garante que nada saiu.
    """
    if resposta.status_code != 400:
        return False
    try:
        mensagens = resposta.json()["response"]["message"]
        return any(isinstance(m, dict) and m.get("exists") is False for m in mensagens)
    except (ValueError, KeyError, TypeError):
        return False


class ClienteEvolution:
    def __init__(
        self,
        url: str,
        api_key: str,
        instancia: str,
        session: requests.Session | None = None,
        timeout: float = 30,
    ):
        self._url = url.rstrip("/")
        self._cabecalhos = {"apikey": api_key}
        self._instancia = quote(instancia, safe="")
        self._sessao = session or requests.Session()
        self._timeout = timeout

    def _chamar(self, metodo: str, rota: str, corpo: dict | None = None,
                timeout: float | None = None):
        return self._sessao.request(
            metodo,
            f"{self._url}/{rota}/{self._instancia}",
            headers=self._cabecalhos,
            json=corpo,
            timeout=timeout or self._timeout,
        )

    def estado_conexao(self) -> str:
        try:
            resposta = self._chamar("GET", "instance/connectionState")
            if resposta.status_code != 200:
                return "indisponivel"
            return resposta.json()["instance"]["state"] or "indisponivel"
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return "indisponivel"

    def verificar_numero(self, numero: str) -> NumeroWhatsApp:
        try:
            resposta = self._chamar("POST", "chat/whatsappNumbers", {"numbers": [numero]})
            if resposta.status_code not in (200, 201):
                raise ErroEvolution(f"HTTP {resposta.status_code}: {resposta.text[:200]}")
            item = resposta.json()[0]
            existe, jid = item["exists"], item["jid"]
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as erro:
            raise ErroEvolution(f"Falha ao verificar o número: {erro!r}") from erro
        if not isinstance(existe, bool) or not isinstance(jid, str):
            raise ErroEvolution(f"Resposta inesperada ao verificar o número: {item!r}")
        return NumeroWhatsApp(existe, jid)

    def enviar_texto(self, destino: str, texto: str) -> None:
        self._enviar("message/sendText", {"number": destino, "text": texto})

    def enviar_imagem(self, destino: str, imagem: Imagem, legenda: str = "") -> None:
        corpo = {
            "number": destino,
            "mediatype": "image",
            "media": base64.b64encode(imagem.dados).decode("ascii"),
        }
        if legenda:
            corpo["caption"] = legenda
        self._enviar("message/sendMedia", corpo, TIMEOUT_IMAGEM)

    def _enviar(self, rota: str, corpo: dict, timeout: float | None = None) -> None:
        try:
            resposta = self._chamar("POST", rota, corpo, timeout)
        except requests.ConnectTimeout as erro:
            raise ErroEvolution(f"Sem conexão com a API: {erro}") from erro
        except requests.RequestException as erro:
            raise EnvioIncerto(f"A API não respondeu: {erro}") from erro
        if resposta.status_code in (200, 201):
            return
        detalhe = f"HTTP {resposta.status_code}: {resposta.text[:200]}"
        if resposta.status_code in STATUS_ANTES_DO_ENVIO or _numero_recusado(resposta):
            raise ErroEvolution(detalhe)
        raise EnvioIncerto(detalhe)
