import pytest

from disparo.contatos import ContatosError, ler_contatos, normalizar_numero


@pytest.mark.parametrize(
    "bruto,esperado",
    [
        ("(11) 98765-4321", "5511987654321"),
        ("1133334444", "551133334444"),
        ("+55 11 98765-4321", "5511987654321"),
        ("011987654321", "5511987654321"),
        ("5511987654321.0", "5511987654321"),
        ("551187654321", "551187654321"),
        ("(55) 99999-8888", "5555999998888"),
        ("11987654321.00", "5511987654321"),
        # Nunca transformar um número estragado em outro número.
        ("+1 415 555 2671", None),
        ("+51 98765-4321", None),
        ("0 21 11 98765-4321", None),
        ("015 11 98765-4321", None),
        ("11 98765-43210", None),
        ("55 011 98765-4321", None),
        ("11 88765-4321", None),
        ("1033334444", None),
        ("5,51199E+12", None),
        ("11 98765-4321 / 11 91234-5678", None),
        ("987654321", None),
        ("", None),
    ],
)
def test_normalizar(bruto, esperado):
    assert normalizar_numero(bruto) == esperado


def test_ler_com_ponto_e_virgula_cp1252(tmp_path):
    p = tmp_path / "c.csv"
    p.write_bytes(
        "Número;Nome\n11987654321;João\n(11) 98765-4321;Repetido\nabc;Ruim\n".encode("cp1252")
    )
    r = ler_contatos(p)
    assert [c.campos for c in r.contatos] == [{"numero": "5511987654321", "nome": "João"}]
    assert r.duplicados == 1
    assert [(i.linha, i.valor) for i in r.invalidos] == [(4, "abc")]
    assert r.colunas == {"numero", "nome"}


def test_ler_com_virgula_e_bom(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("numero, Nome \n11987654321, Ana \n", encoding="utf-8-sig")
    r = ler_contatos(p)
    assert [(c.numero, c.campos["nome"]) for c in r.contatos] == [("5511987654321", "Ana")]


def test_linhas_vazias_sao_ignoradas(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("numero;nome\n;\n\n11987654321;Ana\n;\n", encoding="utf-8")
    r = ler_contatos(p)
    assert len(r.contatos) == 1
    assert r.invalidos == []


def test_colunas_a_mais_invalidam_a_linha(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("numero\n11987654321,11912345678\n", encoding="utf-8")
    r = ler_contatos(p)
    assert r.contatos == []
    assert [i.linha for i in r.invalidos] == [2]


def test_sem_coluna_numero(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("11987654321\n11912345678\n", encoding="utf-8")
    with pytest.raises(ContatosError, match="numero"):
        ler_contatos(p)


def test_arquivo_ausente(tmp_path):
    with pytest.raises(ContatosError, match="contatos.csv"):
        ler_contatos(tmp_path / "contatos.csv")
