"""CRM: fonte da verdade dos clientes, compras e actividades."""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

from ..models import Contact, Draft, Milestone, Purchase


class CRM(Protocol):
    def list_contacts(self, limit: int | None = None) -> list[Contact]: ...

    def get_contact(self, contact_id: str) -> Contact: ...

    def find_by_phone(self, phone: str) -> Contact | None: ...

    def purchases_for(self, contact_id: str) -> list[Purchase]: ...

    def last_store_contact_at(self, contact_id: str) -> date | None: ...

    def log_sent(
        self, *, contact: Contact, milestone: Milestone, draft: Draft, at: datetime
    ) -> None: ...

    def add_note(self, contact_id: str, text: str) -> None: ...

    def mark_opt_out(self, contact_id: str) -> None: ...


class CRMError(RuntimeError):
    """Falha ao falar com o CRM."""
