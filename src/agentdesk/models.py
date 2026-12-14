"""Tipos de dominio do agentdesk.

Todos os modulos falam nestes tipos. Nenhum deles conhece HTTP, Odoo, um
fornecedor de WhatsApp ou um LLM: e isso que permite trocar de fornecedor sem
tocar no nucleo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum


class DraftStatus(StrEnum):
    """Estados de um rascunho. Unico caminho possivel: pending -> approved -> sent."""

    PENDING = "pending"
    APPROVED = "approved"
    SENT = "sent"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class Contact:
    """Cliente final. Nao guarda historico: isso vive no CRM e no Store."""

    id: str
    name: str
    phone: str
    timezone: str | None = None
    birthday: date | None = None
    opted_out: bool = False
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Purchase:
    """Uma compra. A data de venda e a origem de toda a cadencia."""

    contact_id: str
    sold_on: date
    product: str = ""
    store: str = ""
    delivered_on: date | None = None
    amount: float | None = None


@dataclass(frozen=True, slots=True)
class Milestone:
    """Um marco da jornada que venceu (ou esta a vencer) para um cliente."""

    contact_id: str
    kind: str
    due_on: date
    label: str = ""

    @property
    def key(self) -> str:
        """Chave idempotente: impede enviar o mesmo marco duas vezes."""
        return f"{self.contact_id}:{self.kind}:{self.due_on.isoformat()}"


@dataclass(frozen=True, slots=True)
class Decision:
    """Resposta da politica: pode? se nao, por que e ate quando."""

    allowed: bool
    reason: str
    deferred_until: date | None = None

    def __str__(self) -> str:
        if self.allowed:
            return "liberado"
        when = f" ate {self.deferred_until.isoformat()}" if self.deferred_until else ""
        return f"bloqueado: {self.reason}{when}"


@dataclass(slots=True)
class Draft:
    """Rascunho de mensagem. `bubbles` sao as bolhas enviadas em sequencia."""

    id: str
    contact_id: str
    milestone_key: str
    kind: str
    bubbles: list[str]
    status: DraftStatus = DraftStatus.PENDING
    created_at: datetime | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(self.bubbles)


@dataclass(frozen=True, slots=True)
class SendResult:
    ok: bool
    provider_id: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class InboundMessage:
    """Mensagem que chegou do cliente. Alimenta o modo 'conversa ativa'."""

    contact_phone: str
    text: str
    received_at: datetime
    provider_id: str | None = None
