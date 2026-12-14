from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from agentdesk.channels.base import EchoChannel
from agentdesk.config import parse_config
from agentdesk.crm.memory import InMemoryCRM
from agentdesk.engine import Engine
from agentdesk.llm.fake import FakeProvider
from agentdesk.models import Contact, Draft, Purchase
from agentdesk.store import InMemoryStore

TZ = ZoneInfo("America/Bahia")
HOJE = date(2026, 3, 10)  # terca-feira
AGORA = datetime(2026, 3, 10, 10, 0, tzinfo=TZ)  # 10h na Bahia, dentro da janela


def config_dict() -> dict:
    return {
        "tenant": {"id": "teste", "name": "Loja Teste"},
        "business": {
            "timezone": "America/Bahia",
            "quiet_hours": [8, 18],
            "business_days_only": True,
            "min_business_days_between": 3,
            "recent_store_contact_days": 60,
            "max_messages_per_month": 4,
            "require_approval": True,
            "thread_active_hours": 24,
        },
        "voice": {
            "language": "pt-BR",
            "max_bubbles": 2,
            "max_chars_per_bubble": 420,
            "max_emojis_per_bubble": 2,
            "forbidden_chars": ["-", "\u2014", "\u2013"],
            "question_alone_last": True,
            "self_name": "Joao",
            "forbid_product_mention_on_first_contact": True,
        },
        "cadence": {
            "rules": [
                {
                    "kind": "primeiro_contato",
                    "label": "Primeiro contacto",
                    "after_days": 0,
                    "grace_days": 400,
                    "requires_first_contact": False,
                },
                {
                    "kind": "primeiro_giro",
                    "label": "Primeiro giro",
                    "after_days": 90,
                    "grace_days": 30,
                },
                {
                    "kind": "aniversario",
                    "label": "Aniversario",
                    "birthday": True,
                    "grace_days": 1,
                    "missing_kind": "pedir_aniversario",
                    "missing_after_days": 30,
                },
                {
                    "kind": "dois_anos",
                    "label": "2 anos",
                    "after_years": 2,
                    "grace_days": 30,
                },
            ]
        },
        "channel": {"type": "echo"},
        "crm": {"type": "memory"},
    }


@pytest.fixture()
def config():
    return parse_config(config_dict())


def contactos() -> list[Contact]:
    return [
        Contact(id="1", name="Ana Souza", phone="+5571999990001", birthday=date(1990, 3, 10)),
        Contact(id="2", name="Bruno Lima", phone="+5571999990002"),
        Contact(id="3", name="Carla Dias", phone="+5571999990003"),
        Contact(id="4", name="Diego Alves", phone="+5571999990004", opted_out=True),
    ]


def compras() -> list[Purchase]:
    return [
        Purchase(contact_id="1", sold_on=HOJE - timedelta(days=100), store="Loja Sul"),
        Purchase(contact_id="2", sold_on=HOJE - timedelta(days=10), store="Loja Sul"),
        Purchase(contact_id="3", sold_on=date(2024, 3, 1), store="Loja Norte"),
        Purchase(contact_id="4", sold_on=HOJE - timedelta(days=100), store="Loja Sul"),
    ]


@pytest.fixture()
def crm() -> InMemoryCRM:
    return InMemoryCRM(contactos(), compras())


@pytest.fixture()
def store() -> InMemoryStore:
    store = InMemoryStore()
    semente = Draft(
        id="semente",
        contact_id="4",
        milestone_key="4:primeiro_contato:2025-01-01",
        kind="primeiro_contato",
        bubbles=["semente"],
        created_at=AGORA,
    )
    store.mark_sent(semente, at=AGORA - timedelta(days=40), provider_id="semente")

    # A Carla ja foi contactada ha 300 dias: interessa o marco de 2 anos, nao o primeiro contacto.
    anterior = Draft(
        id="anterior",
        contact_id="3",
        milestone_key="3:primeiro_contato:2025-01-01",
        kind="primeiro_contato",
        bubbles=["anterior"],
        created_at=AGORA,
    )
    store.mark_sent(anterior, at=AGORA - timedelta(days=300), provider_id="anterior")
    return store


@pytest.fixture()
def channel() -> EchoChannel:
    return EchoChannel()


@pytest.fixture()
def engine(config, crm, store, channel) -> Engine:
    return Engine(
        config,
        crm=crm,
        channel=channel,
        llm=FakeProvider(store_name="Loja Teste"),
        store=store,
        clock=lambda: AGORA,
    )
