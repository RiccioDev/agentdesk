from agentdesk.config import Voice
from agentdesk.style import count_emojis, lint


def voz(**kwargs) -> Voice:
    base = {
        "language": "pt-BR",
        "max_bubbles": 2,
        "max_chars_per_bubble": 420,
        "max_emojis_per_bubble": 2,
        "forbidden_chars": ("-", "\u2014"),
        "question_alone_last": True,
        "self_name": "Joao",
        "forbid_product_mention_on_first_contact": True,
    }
    base.update(kwargs)
    return Voice(**base)


def codigos(problemas) -> set[str]:
    return {p.code for p in problemas}


def test_mensagem_limpa_passa():
    bolhas = ["Oi, Ana! Aqui e do atendimento da loja.", "Como voce tem dormido desde a compra?"]
    assert lint(bolhas, voz()) == []


def test_travessao_e_hifen_sao_proibidos():
    problemas = lint(["Oi, Ana \u2014 tudo bem?", "Como voce esta?"], voz())
    assert "forbidden_char" in codigos(problemas)


def test_nome_do_vendedor_nao_se_escreve():
    problemas = lint(["Oi! Sou o Joao da loja.", "Tudo certo?"], voz())
    assert "self_name" in codigos(problemas)


def test_pergunta_tem_de_ficar_na_ultima_bolha():
    problemas = lint(["Tudo bem com voce?", "Estou aqui se precisar."], voz())
    assert "question_not_last" in codigos(problemas)


def test_depois_da_pergunta_nao_vai_mais_nada():
    problemas = lint(["Oi, Ana!", "Como voce esta? Depois me conta."], voz())
    assert "question_not_isolated" in codigos(problemas)


def test_duas_perguntas_na_mesma_bolha():
    problemas = lint(["Oi!", "Tudo bem? Como foi?"], voz())
    assert "question_crowded" in codigos(problemas)


def test_limite_de_bolhas():
    problemas = lint(["a", "b", "c"], voz())
    assert "too_many_bubbles" in codigos(problemas)


def test_bolha_longa():
    problemas = lint(["x" * 30, "y" * 500], voz())
    assert "bubble_too_long" in codigos(problemas)


def test_emojis_a_mais():
    problemas = lint(["Oi \U0001f600\U0001f601\U0001f602", "Tudo bem?"], voz())
    assert "too_many_emojis" in codigos(problemas)


def test_produto_no_primeiro_contacto():
    problemas = lint(
        ["Oi, Ana! Vi que comprou o colchao Aurora.", "Como esta dormindo?"],
        voz(),
        is_first_contact=True,
        product="colchao Aurora",
    )
    assert "product_on_first_contact" in codigos(problemas)


def test_produto_liberado_em_contacto_seguinte():
    problemas = lint(
        ["Oi, Ana! Vi que comprou o colchao Aurora.", "Como esta dormindo?"],
        voz(),
        is_first_contact=False,
        product="colchao Aurora",
    )
    assert "product_on_first_contact" not in codigos(problemas)


def test_contar_emojis():
    assert count_emojis("oi \U0001f600") == 1
    assert count_emojis("sem emoji") == 0
