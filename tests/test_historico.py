from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from disparo.historico import Historico, Status

T = datetime(2026, 11, 27, 10, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))


@pytest.fixture
def historico(tmp_path):
    h = Historico(tmp_path / "envios.db")
    yield h
    h.fechar()


def test_persiste(tmp_path):
    h = Historico(tmp_path / "envios.db")
    h.gravar("5511987654321", Status.ENVIADO, T, jid="j@s.whatsapp.net", detalhe="ok")
    h.fechar()
    r = Historico(tmp_path / "envios.db").obter("5511987654321")
    assert (r.status, r.jid, r.detalhe, r.atualizado_em) == (
        Status.ENVIADO, "j@s.whatsapp.net", "ok", T)


def test_regravar_sem_jid_mantem_o_anterior(historico):
    historico.gravar("1", Status.ENVIANDO, T, jid="j")
    historico.gravar("1", Status.ENVIADO, T)
    assert historico.obter("1").jid == "j"
    assert len(historico.todos()) == 1


def test_pode_enviar(historico):
    assert historico.pode_enviar("novo") is True
    historico.gravar("falha", Status.FALHOU, T)
    assert historico.pode_enviar("falha") is False
    assert historico.pode_enviar("falha", retentar_falhas=True) is True
    for status in (Status.ENVIANDO, Status.ENVIADO, Status.INCERTO, Status.SEM_WHATSAPP):
        historico.gravar(status.value, status, T)
        assert historico.pode_enviar(status.value, retentar_falhas=True) is False


def test_contagem_do_dia(historico):
    for status in Status:
        historico.gravar(status.value, status, T)
    historico.gravar("ontem", Status.ENVIADO, T - timedelta(days=1))
    assert historico.enviados_no_dia(T.date()) == 3


def test_jid_ja_contatado(historico):
    historico.gravar("1", Status.ENVIADO, T, jid="a")
    historico.gravar("2", Status.FALHOU, T, jid="b")
    assert historico.jid_ja_contatado("a") is True
    assert historico.jid_ja_contatado("b") is False


def test_ultima_atividade(historico):
    assert historico.ultima_atividade() is None
    historico.gravar("1", Status.ENVIADO, T + timedelta(minutes=5))
    historico.gravar("2", Status.ENVIADO, T)
    assert historico.ultima_atividade() == T + timedelta(minutes=5)


def test_marcar_interrompidos(historico):
    historico.gravar("1", Status.ENVIANDO, T)
    historico.gravar("2", Status.ENVIADO, T)
    assert historico.marcar_interrompidos() == 1
    assert historico.obter("1").status == Status.INCERTO
    assert historico.obter("1").atualizado_em == T
    assert historico.obter("2").status == Status.ENVIADO
