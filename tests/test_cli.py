import csv
import fcntl
from datetime import datetime

import pytest

from disparo.__main__ import main
from disparo.config import Config
from disparo.evolution import ClienteEvolution, NumeroWhatsApp
from disparo.historico import Historico, Status

A, B, C = "5511987650001", "5511987650002", "5511987650003"
PNG = b"\x89PNG\r\n\x1a\n-dados"


@pytest.fixture
def env(tmp_path):
    (tmp_path / "contatos.csv").write_text(
        f"numero;nome\n{A};Ana\n{B};Bia\n{C};\nabc;Ruim\n", encoding="utf-8"
    )
    (tmp_path / "mensagem.txt").write_text("Oi {nome}!\n", encoding="utf-8")
    return {
        "EVOLUTION_URL": "http://api.invalid:8080",
        "EVOLUTION_API_KEY": "chave-teste",
        "EVOLUTION_INSTANCE": "disparo",
        "DATA_DIR": str(tmp_path),
    }


def registros(tmp_path):
    historico = Historico(tmp_path / "envios.db")
    try:
        return {r.numero: r.status for r in historico.todos()}
    finally:
        historico.fechar()


def test_simular(env, tmp_path, capsys):
    (tmp_path / "imagens").mkdir()
    (tmp_path / "imagens" / "02-b.png").write_bytes(PNG)
    (tmp_path / "imagens" / "01-a.png").write_bytes(PNG)
    assert main(["simular"], env) == 0
    saida = capsys.readouterr().out
    assert "Oi Ana!" in saida
    assert "abc" in saida
    assert "texto, 01-a.png, 02-b.png" in saida
    assert "falta um campo" in saida
    assert "1 dia" in saida
    assert registros(tmp_path) == {}


def test_marcador_errado(env, tmp_path, capsys):
    (tmp_path / "mensagem.txt").write_text("Oi {nmoe}", encoding="utf-8")
    assert main(["disparar"], env) == 1
    saida = capsys.readouterr()
    assert "nmoe" in saida.out
    assert "Traceback" not in saida.out + saida.err


def test_sem_arquivo(env, tmp_path, capsys):
    (tmp_path / "contatos.csv").unlink()
    assert main(["simular"], env) == 1
    assert "contatos.csv" in capsys.readouterr().out


def test_sem_configuracao(env, capsys):
    del env["EVOLUTION_API_KEY"]
    assert main(["simular"], env) == 1
    assert "EVOLUTION_API_KEY" in capsys.readouterr().out


def test_disparo_concorrente(env, tmp_path, capsys):
    with open(tmp_path / "disparo.lock", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert main(["disparar"], env) == 3
    assert "em andamento" in capsys.readouterr().out


def test_parada_segura(env, monkeypatch, capsys):
    monkeypatch.setattr(ClienteEvolution, "estado_conexao", lambda self: "close")
    monkeypatch.setattr("disparo.envio.segundos_ate_liberar", lambda *a: 0)
    assert main(["disparar"], env) == 2
    assert "close" in capsys.readouterr().out


def test_disparar_envia_imagens(env, tmp_path, monkeypatch):
    (tmp_path / "contatos.csv").write_text(f"numero;nome\n{A};Ana\n", encoding="utf-8")
    (tmp_path / "imagens").mkdir()
    (tmp_path / "imagens" / "01.png").write_bytes(PNG)
    (tmp_path / "imagens" / "02.png").write_bytes(PNG)
    envios = []
    monkeypatch.setattr(ClienteEvolution, "estado_conexao", lambda self: "open")
    monkeypatch.setattr(
        ClienteEvolution, "verificar_numero", lambda self, n: NumeroWhatsApp(True, n))
    monkeypatch.setattr(
        ClienteEvolution, "enviar_texto", lambda self, destino, texto: envios.append(texto))
    monkeypatch.setattr(
        ClienteEvolution, "enviar_imagem",
        lambda self, destino, imagem, legenda="": envios.append((imagem.nome, legenda)))
    monkeypatch.setattr("disparo.envio.segundos_ate_liberar", lambda *a: 0)
    monkeypatch.setattr("time.sleep", lambda segundos: None)
    assert main(["disparar"], env) == 0
    assert envios == ["Oi Ana!", ("01.png", ""), ("02.png", "")]
    assert registros(tmp_path) == {A: Status.ENVIADO}


def test_relatorio(env, tmp_path):
    historico = Historico(tmp_path / "envios.db")
    historico.gravar(A, Status.ENVIADO, datetime.now(Config.fuso))
    historico.fechar()
    assert main(["relatorio"], env) == 0
    destino = tmp_path / "relatorio.csv"
    assert destino.read_bytes().startswith(b"\xef\xbb\xbf")
    with destino.open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    assert list(linhas[0]) == ["numero", "nome", "status", "detalhe", "atualizado_em"]
    assert [(l["numero"], l["status"]) for l in linhas] == [
        (A, "enviado"), (B, "pendente"), (C, "pulado"), ("abc", "invalido")]


def test_simular_com_uma_imagem_mostra_legenda(env, tmp_path, capsys):
    (tmp_path / "imagens").mkdir()
    (tmp_path / "imagens" / "arte.png").write_bytes(PNG)
    assert main(["simular"], env) == 0
    assert "arte.png, com o texto como legenda" in capsys.readouterr().out
