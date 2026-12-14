"""Playbook: o que o agente sabe sobre a empresa, e como isso entra no prompt."""

from datetime import date

from agentdesk.config import MilestoneGuide, Playbook, parse_config
from agentdesk.engine import Engine
from agentdesk.llm.base import ComposeRequest, build_messages
from agentdesk.llm.fake import FakeProvider
from conftest import AGORA, compras, config_dict, contactos


def config_com_playbook() -> dict:
    dados = config_dict()
    dados["playbook"] = {
        "company": "Clinica Sorriso, odontologia em Salvador",
        "products": ["limpeza", "clareamento", "implante"],
        "dos": ["tratar por voce", "perguntar antes de sugerir"],
        "donts": ["falar de preco no primeiro contacto"],
        "faq": ["P: aceita convenio? R: sim, com lista propria"],
        "milestones": {
            "dois_anos": {
                "guide": "retorno semestral, sem falar de dinheiro",
                "examples": [
                    "Oi, Ana! Faz dois anos do seu tratamento.\nQuer marcar a revisao?"
                ],
            }
        },
    }
    return dados


def test_playbook_e_lido_da_configuracao():
    config = parse_config(config_com_playbook())
    assert config.playbook.company.startswith("Clinica Sorriso")
    assert "clareamento" in config.playbook.products
    guia = config.playbook.guide_for("dois_anos")
    assert "retorno semestral" in guia.guide
    assert len(guia.examples) == 1
    assert "\n" in guia.examples[0]


def test_marco_sem_guia_devolve_vazio():
    config = parse_config(config_com_playbook())
    assert config.playbook.guide_for("marco_inexistente") == MilestoneGuide()


def test_guia_por_prefixo():
    playbook = Playbook(
        milestones={"aniversario": MilestoneGuide(guide="parabens so no dia")}
    )
    assert playbook.guide_for("aniversario_2027").guide == "parabens so no dia"


def test_prompt_leva_o_manual_da_empresa():
    config = parse_config(config_com_playbook())
    pedido = ComposeRequest(
        contact_name="Ana Souza",
        kind="dois_anos",
        label="2 anos",
        language="pt-BR",
        voice=config.voice,
        is_first_contact=False,
        playbook=config.playbook,
    )
    system, user = build_messages(pedido)
    assert "manual da empresa" in system["content"].lower()
    assert "Clinica Sorriso" in user["content"]
    assert "retorno semestral" in user["content"]
    assert "Faz dois anos do seu tratamento" in user["content"]


def test_provedor_fake_usa_o_exemplo_da_empresa():
    config = parse_config(config_com_playbook())
    pedido = ComposeRequest(
        contact_name="Ana Souza",
        kind="dois_anos",
        label="2 anos",
        language="pt-BR",
        voice=config.voice,
        is_first_contact=False,
        playbook=config.playbook,
    )
    bolhas = FakeProvider().compose(pedido)
    assert bolhas[0] == "Oi, Ana! Faz dois anos do seu tratamento."
    assert bolhas[1] == "Quer marcar a revisao?"


def test_dois_tenants_diferentes_sem_mudar_codigo(channel, store):
    """A prova de que isto e produto e nao um script para uma empresa."""

    from agentdesk.crm.memory import InMemoryCRM

    clinica = parse_config(config_com_playbook())
    crm = InMemoryCRM(contactos(), compras())
    motor = Engine(
        clinica,
        crm=crm,
        channel=channel,
        llm=FakeProvider(),
        store=store,
        clock=lambda: AGORA,
    )
    resultado = motor.draft(
        next(i for i in motor.plan(today=date(2026, 3, 10)) if i.milestone.kind == "dois_anos")
    )
    assert resultado.bubbles[0] == "Oi, Ana! Faz dois anos do seu tratamento."
    assert resultado.bubbles[1] == "Quer marcar a revisao?"

    loja = parse_config(config_dict())
    motor_loja = Engine(
        loja,
        crm=InMemoryCRM(contactos(), compras()),
        channel=channel,
        llm=FakeProvider(),
        store=store,
        clock=lambda: AGORA,
    )
    outro = motor_loja.draft(
        next(i for i in motor_loja.plan(today=date(2026, 3, 10)) if i.milestone.kind == "dois_anos")
    )
    assert outro.bubbles != resultado.bubbles
