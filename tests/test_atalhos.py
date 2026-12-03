import pytest

from app.conversa.atalhos import atalho


@pytest.mark.parametrize("fala,periodo", [
    ("fechamento", "hoje"), ("Fechamento do caixa", "hoje"), ("fecha o caixa", "hoje"), ("fechar o caixa!", "hoje"),
    ("me manda o fechamento", "hoje"), ("fechamento de hoje", "hoje"), ("fechamento de ontem", "ontem"),
    ("Manda o fechamento do caixa.", "hoje"), ("como foi o caixa hoje?", "hoje"),
])
def test_fechamento_sem_ia(fala, periodo):
    (op,) = atalho(fala).operacoes
    assert (op.tipo.value, op.assunto, op.periodo, op.formato) == ("consulta", "caixa", periodo, "lista")


@pytest.mark.parametrize("fala", [
    "me manda o fechamento todo dia às 8 da noite", "para de mandar o fechamento", "fechamento do mês",
    "vendi 2 kg de arroz", "caixa de leite", "quanto tem de arroz?", "", None, "não quero o fechamento",
])
def test_resto_vai_para_a_ia(fala):
    assert atalho(fala) is None


@pytest.mark.parametrize("fala", ["oi", "Olá!", "bom dia", "menu", "ajuda", "o que você faz?"])
def test_saudacao_e_menu_sem_ia(fala):
    (op,) = atalho(fala).operacoes
    assert op.tipo.value == "conversa"


@pytest.mark.parametrize("fala,formato", [
    ("quais itens estão acabando?", "baixo"),
    ("tem algum item com pouco estoque?", "baixo"),
    ("qual o valor total do estoque?", "valor"),
    ("qual o valor do estoque?", "valor"),
])
def test_consultas_estoque_sem_ia(fala, formato):
    (op,) = atalho(fala).operacoes
    assert (op.tipo.value, op.assunto, op.formato) == ("consulta", "estoque", formato)


@pytest.mark.parametrize("fala,produto", [
    ("tem manga no estoque?", "manga"),
    ("tem arroz?", "arroz"),
    ("você tem café?", "cafe"),
])
def test_tem_produto_sem_ia(fala, produto):
    (op,) = atalho(fala).operacoes
    assert (op.tipo.value, op.assunto) == ("consulta", "estoque")
    assert [i.produto for i in op.itens] == [produto]
