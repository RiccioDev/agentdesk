import threading
from datetime import UTC, datetime, timedelta

from agentdesk.models import Draft, DraftStatus
from agentdesk.store import SqliteStore

AGORA = datetime(2026, 3, 10, 13, 0, tzinfo=UTC)


def draft_para(key: str, contact_id: str = "1") -> Draft:
    return Draft(
        id=f"d-{key}",
        contact_id=contact_id,
        milestone_key=key,
        kind="giro",
        bubbles=["Oi!", "Tudo bem?"],
        created_at=AGORA,
    )


def test_guarda_e_actualiza_rascunho(tmp_path):
    store = SqliteStore(tmp_path / "estado.sqlite")
    draft = draft_para("1:giro:2026-03-10")
    store.save_draft(draft)

    lido = store.get_draft(draft.id)
    assert lido.bubbles == ["Oi!", "Tudo bem?"]
    assert lido.status is DraftStatus.PENDING

    lido.status = DraftStatus.APPROVED
    lido.notes.append("revisao manual")
    store.update_draft(lido)

    relido = store.get_draft(draft.id)
    assert relido.status is DraftStatus.APPROVED
    assert relido.notes == ["revisao manual"]
    store.close()


def test_envios_marcam_estado_e_contam_o_mes(tmp_path):
    store = SqliteStore(tmp_path / "estado.sqlite")
    draft = draft_para("1:giro:2026-03-10")
    store.save_draft(draft)

    assert not store.already_sent(draft.milestone_key)
    store.mark_sent(draft, at=AGORA, provider_id="provider-1")
    assert store.already_sent(draft.milestone_key)
    assert store.last_contact_at("1") == AGORA
    assert store.sent_this_month("1", 2026, 3) == 1
    assert store.sent_this_month("1", 2026, 4) == 0
    store.close()


def test_entrada_do_cliente_conta_como_ultimo_contacto(tmp_path):
    store = SqliteStore(tmp_path / "estado.sqlite")
    store.mark_sent(draft_para("1:giro:2026-03-10"), at=AGORA, provider_id=None)
    entrada = AGORA + timedelta(hours=5)
    store.record_event("1", "inbound", entrada, {"text": "oi"})

    assert store.last_inbound_at("1") == entrada
    assert store.last_contact_at("1") == entrada
    store.close()


def test_listar_por_estado(tmp_path):
    store = SqliteStore(tmp_path / "estado.sqlite")
    a = draft_para("1:giro:2026-03-10")
    b = draft_para("2:giro:2026-03-10", contact_id="2")
    store.save_draft(a)
    store.save_draft(b)
    b.status = DraftStatus.SENT
    store.update_draft(b)

    assert len(store.list_drafts()) == 2
    assert [d.id for d in store.list_drafts(DraftStatus.SENT)] == [b.id]
    store.close()


def test_uso_a_partir_de_outra_thread(tmp_path):
    """O FastAPI serve endpoints sincronos num threadpool; o store tem de aguentar."""
    store = SqliteStore(tmp_path / "estado.sqlite")
    resultado: dict = {}

    def tarefa() -> None:
        store.save_draft(draft_para("1:giro:2026-03-10"))
        store.record_event("1", "inbound", AGORA, {"text": "oi"})
        resultado["n"] = len(store.list_drafts())
        resultado["eventos"] = len(store.events())

    thread = threading.Thread(target=tarefa)
    thread.start()
    thread.join()

    assert resultado == {"n": 1, "eventos": 1}
    store.close()
