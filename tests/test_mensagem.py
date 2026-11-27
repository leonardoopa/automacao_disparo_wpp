import random

import pytest

from disparo.mensagem import (
    Imagem,
    MensagemError,
    escolher,
    ler_imagens,
    ler_variacoes,
    validar,
)

PNG = b"\x89PNG\r\n\x1a\n-dados"
JPG = b"\xff\xd8\xff-dados"


def test_variacoes(tmp_path):
    p = tmp_path / "m.txt"
    p.write_text("Oi {nome}\n\nTudo bem?\n---\nOlá {Nome}!\n---\n", encoding="utf-8")
    assert ler_variacoes(p) == ["Oi {nome}\n\nTudo bem?", "Olá {Nome}!"]


def test_quebras_de_linha_do_windows_e_emoji(tmp_path):
    p = tmp_path / "m.txt"
    p.write_bytes("VOLTOU!\U0001f525\r\n\r\n11 E 12\r\n---\r\nOi\r\n".encode("utf-8"))
    assert ler_variacoes(p) == ["VOLTOU!\U0001f525\n\n11 E 12", "Oi"]


@pytest.mark.parametrize("conteudo", [None, "", "\n---\n  \n"])
def test_mensagem_vazia_ou_ausente(tmp_path, conteudo):
    p = tmp_path / "mensagem.txt"
    if conteudo is not None:
        p.write_text(conteudo, encoding="utf-8")
    with pytest.raises(MensagemError, match="mensagem.txt"):
        ler_variacoes(p)


def test_marcador_desconhecido():
    with pytest.raises(MensagemError, match="nmoe"):
        validar(["Oi {nmoe}"], {"numero", "nome"})


def test_marcador_conhecido_sem_diferenciar_maiusculas():
    validar(["Oi {NOME}"], {"numero", "nome"})


def test_preenche_e_preserva_chaves():
    assert escolher(["Olá {Nome} {}"], {"nome": "Ana"}, random.Random(1)) == "Olá Ana {}"


def test_so_usa_variacao_preenchivel():
    for semente in range(10):
        assert escolher(["Oi {nome}", "Oi!"], {"nome": " "}, random.Random(semente)) == "Oi!"


def test_sorteia_entre_variacoes():
    rng = random.Random(1)
    assert {escolher(["a", "b"], {}, rng) for _ in range(50)} == {"a", "b"}


def test_nenhuma_serve():
    assert escolher(["Oi {nome}"], {"nome": ""}, random.Random(1)) is None


def test_imagens_em_ordem(tmp_path):
    (tmp_path / "02.png").write_bytes(PNG)
    (tmp_path / "01.JPG").write_bytes(JPG)
    (tmp_path / ".DS_Store").write_bytes(b"x")
    assert ler_imagens(tmp_path) == [Imagem("01.JPG", JPG), Imagem("02.png", PNG)]


def test_sem_pasta(tmp_path):
    assert ler_imagens(tmp_path / "imagens") == []


@pytest.mark.parametrize(
    "nome,dados",
    [
        ("arte.heic", b"x"),
        ("renomeada.jpg", b"\x00\x00\x00\x18ftypheic"),
        ("vazia.png", b""),
        ("grande.jpg", JPG + b"x" * (16 * 1024 * 1024)),
    ],
    ids=["formato", "conteudo", "vazia", "grande"],
)
def test_imagem_recusada(tmp_path, nome, dados):
    (tmp_path / nome).write_bytes(dados)
    with pytest.raises(MensagemError, match=nome):
        ler_imagens(tmp_path)


def test_aceita_webp(tmp_path):
    (tmp_path / "a.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
    assert [i.nome for i in ler_imagens(tmp_path)] == ["a.webp"]
