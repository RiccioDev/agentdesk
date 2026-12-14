"""Autonomia: o cliente decide se quer aprovar ou se quer o agente solto."""

from datetime import date

import pytest

from agentdesk.config import parse_config
from agentdesk.engine import Engine
from agentdesk.llm.fake import FakeProvider
from agentdesk.models import InboundMessage
from conftest import AGORA, compras, config_dict, contactos


def crm_novo():
    from agentdesk.crm.memory import InMemoryCRM

    return InMemoryCRM(contactos(), compras())


def motor(crm, store, channel, **autonomy):
    dados = config_dict()
    dados["autonomy"] = {"mode": "auto", **autonomy}
    return Engine(
        parse_config(dados),
        crm=crm,
        channel=channel,
        llm=FakeProvider(store_name="Loja Teste"),
        store=store,
        clock=lambda: AGORA,
    )


class LLMRuim:
    """Devolve texto que o linter tem de rejeitar (travessao)."""

    name = "ruim"

    def compose(self, request):  # noqa: ANN001 - teste
        return ["Oi, Ana \u2014 tudo bem?", "Como voce esta?"]


def test_modo_auto_envia_sem_aprovacao(store, channel):
    from agentdesk.store import InMemoryStore

    crm = crm_novo()
    engine = motor(crm, InMemoryStore(), channel, max_messages_per_day=10)
    resultados = engine.run(today=date(2026, 3, 10), limit=2)

    enviados = [r for r in resultados if r.result and r.result.ok]
    assert enviados, "em modo auto o envio tem de acontecer"
    assert len(channel.sent) >= 2
    assert all(r.draft.status.value == "sent" for r in enviados)
    assert any(e["kind"] == "auto_approved" for e in engine.store.events())


def test_modo_auto_nao_envia_o_que_falha_no_linter(channel):
    from agentdesk.store import InMemoryStore

    crm = crm_novo()
    loja = InMemoryStore()
    dados = config_dict()
    dados["autonomy"] = {"mode": "auto"}
    engine = Engine(
        parse_config(dados),
        crm=crm,
        channel=channel,
        llm=LLMRuim(),
        store=loja,
        clock=lambda: AGORA,
    )
    resultados = engine.run(today=date(2026, 3, 10))
    assert channel.sent == []
    assert all(r.result is None for r in resultados)
    pendentes = [r for r in resultados if r.draft is not None]
    notas = " ".join(" ".join(p.draft.notes) for p in pendentes if p.draft is not None)
    assert pendentes and "forbidden_char" in notas


def test_limite_diario_trava_o_modo_auto(channel):
    from agentdesk.store import InMemoryStore

    crm = crm_novo()
    engine = motor(crm, InMemoryStore(), channel, max_messages_per_day=1)
    resultados = engine.run(today=date(2026, 3, 10))

    enviados = [r for r in resultados if r.result and r.result.ok]
    bloqueados = [r for r in resultados if r.result and not r.result.ok]
    assert len(enviados) == 1
    assert any("limite diario" in (r.result.error or "") for r in bloqueados)


def test_reclamacao_pausa_o_cliente(channel):
    from agentdesk.store import InMemoryStore

    crm = crm_novo()
    loja = InMemoryStore()
    engine = motor(crm, loja, channel)

    mensagem = InboundMessage(
        contact_phone="+5571999990002",
        text="quero o reembolso, isso e um desrespeito",
        received_at=AGORA,
    )
    assert engine.handle_inbound(mensagem) == "escalar"

    decisao = engine.decide(crm.get_contact("2"))
    assert not decisao.allowed
    assert "reclamacao" in decisao.reason

    resultados = [r for r in engine.run(today=date(2026, 3, 10)) if r.item.contact.id == "2"]
    assert resultados and all(r.result is None for r in resultados)


def test_amostragem_para_revisao(channel):
    from agentdesk.store import InMemoryStore

    crm = crm_novo()
    engine = motor(crm, InMemoryStore(), channel, review_rate=1.0)
    resultados = engine.run(today=date(2026, 3, 10), limit=1)

    assert resultados[0].draft is not None
    assert resultados[0].draft.status.value == "pending"
    assert any("amostra" in nota for nota in resultados[0].draft.notes)
    assert channel.sent == []


def test_modo_aprovacao_para_nos_rascunhos(engine, channel):
    resultados = engine.run(today=date(2026, 3, 10))
    assert channel.sent == []
    assert all(r.result is None for r in resultados)
    pendentes = [r for r in resultados if r.draft is not None]
    assert pendentes and all(r.draft.status.value == "pending" for r in pendentes)


def test_chave_antiga_ainda_funciona():
    dados = config_dict()
    dados["business"]["require_approval"] = False
    assert parse_config(dados).autonomy.mode == "auto"

    dados["business"]["require_approval"] = True
    assert parse_config(dados).autonomy.mode == "approval"


def test_modo_invalido_falha():
    from agentdesk.config import ConfigError

    dados = config_dict()
    dados["autonomy"] = {"mode": "yolo"}
    with pytest.raises(ConfigError, match="autonomy.mode"):
        parse_config(dados)
