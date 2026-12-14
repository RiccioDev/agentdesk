from datetime import date

import pytest

from agentdesk.models import Draft, InboundMessage

TZ_INFO = "America/Bahia"


def test_plano_junta_marcos_e_respeita_quem_esta_fora(engine):
    plano = engine.plan(today=date(2026, 3, 10))
    por_contacto = {}
    for item in plano:
        por_contacto.setdefault(item.contact.id, []).append(item.milestone.kind)

    assert por_contacto["1"] == ["primeiro_contato", "aniversario"] or set(
        por_contacto["1"]
    ) == {"primeiro_contato", "aniversario"}
    assert por_contacto["2"] == ["primeiro_contato"]
    assert "dois_anos" in por_contacto["3"]

    bloqueados = {i.contact.id: i.decision.reason for i in plano if not i.decision.allowed}
    assert "4" in bloqueados
    assert "opt-out" in bloqueados["4"]


def test_rascunho_passa_pelo_linter(engine):
    plano = engine.plan(today=date(2026, 3, 10))
    item = next(i for i in plano if i.contact.id == "2")
    draft = engine.draft(item)

    assert draft.status.value == "pending"
    assert draft.notes == []
    assert len(draft.bubbles) == 2
    assert "?" in draft.bubbles[-1]
    assert engine.store.get_draft(draft.id).id == draft.id


def test_envio_exige_aprovacao(engine):
    plano = engine.plan(today=date(2026, 3, 10))
    draft = engine.draft(next(i for i in plano if i.contact.id == "2"))

    resultado = engine.send(draft.id)
    assert not resultado.ok
    assert "aprovacao" in resultado.error
    assert engine.channel.sent == []


def test_fluxo_completo_grava_em_todos_os_sitios(engine, crm, store):
    plano = engine.plan(today=date(2026, 3, 10))
    item = next(i for i in plano if i.contact.id == "2")
    draft = engine.draft(item)

    engine.approve(draft.id)
    resultado = engine.send(draft.id)

    assert resultado.ok
    assert len(engine.channel.sent) == 2
    assert engine.channel.sent[0][0] == "+5571999990002"
    assert store.already_sent(item.milestone.key)
    assert len(crm.logged) == 1
    assert any(e["kind"] == "sent" for e in store.events("2"))

    # o marco nao volta ao plano
    novo = [i for i in engine.plan(today=date(2026, 3, 10)) if i.contact.id == "2"]
    assert novo == []


def test_idempotencia_bloqueia_segundo_envio(engine):
    plano = engine.plan(today=date(2026, 3, 10))
    item = next(i for i in plano if i.contact.id == "2")
    draft = engine.draft(item)
    engine.approve(draft.id)
    assert engine.send(draft.id).ok

    outro = Draft(
        id="outro",
        contact_id="2",
        milestone_key=item.milestone.key,
        kind=item.milestone.kind,
        bubbles=["Oi, Bruno! Tudo bem?"],
        created_at=engine.now(),
    )
    engine.store.save_draft(outro)
    engine.approve("outro")
    resultado = engine.send("outro")
    assert not resultado.ok
    assert "ja foi enviado" in resultado.error


def test_cadencia_trava_duas_mensagens_no_mesmo_dia(engine):
    plano = engine.plan(today=date(2026, 3, 10))
    da_ana = [i for i in plano if i.contact.id == "1" and i.decision.allowed]
    assert len(da_ana) == 2

    primeiro = engine.draft(da_ana[0])
    engine.approve(primeiro.id)
    assert engine.send(primeiro.id).ok

    segundo = engine.draft(da_ana[1])
    engine.approve(segundo.id)
    resultado = engine.send(segundo.id)
    assert not resultado.ok
    assert "cadencia" in resultado.error


def test_cliente_pede_para_sair(engine, crm):
    mensagem = InboundMessage(
        contact_phone="+5571999990002",
        text="por favor, quero sair da lista",
        received_at=engine.now(),
    )
    assert engine.handle_inbound(mensagem) == "opt_out"
    assert crm.get_contact("2").opted_out


def test_mensagem_de_numero_desconhecido(engine):
    mensagem = InboundMessage(
        contact_phone="+5511000000000", text="oi", received_at=engine.now()
    )
    assert engine.handle_inbound(mensagem) == "desconhecido"


def test_resposta_do_cliente_abre_conversa_ativa(engine):
    mensagem = InboundMessage(
        contact_phone="+5571999990002", text="oi, tudo bem", received_at=engine.now()
    )
    assert engine.handle_inbound(mensagem) == "registado"
    assert engine.store.last_inbound_at("2") == engine.now()


def test_rejeitar_rascunho(engine):
    plano = engine.plan(today=date(2026, 3, 10))
    draft = engine.draft(next(i for i in plano if i.contact.id == "2"))
    engine.reject(draft.id, "texto fora do tom")
    assert engine.store.get_draft(draft.id).status.value == "skipped"
    with pytest.raises(ValueError):
        engine.approve(draft.id)
