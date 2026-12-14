"""CRM em memoria: testes, demo e importacao de uma lista de clientes."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

from ..models import Contact, Draft, Milestone, Purchase


class InMemoryCRM:
    def __init__(
        self,
        contacts: list[Contact] | None = None,
        purchases: list[Purchase] | None = None,
    ) -> None:
        self._contacts: dict[str, Contact] = {c.id: c for c in contacts or []}
        self._purchases: dict[str, list[Purchase]] = {}
        for purchase in purchases or []:
            self._purchases.setdefault(purchase.contact_id, []).append(purchase)
        self._store_contact: dict[str, date] = {}
        self.notes: list[tuple[str, str]] = []
        self.logged: list[tuple[str, str, datetime]] = []

    # -- leitura -----------------------------------------------------------
    def list_contacts(self, limit: int | None = None) -> list[Contact]:
        contactos = list(self._contacts.values())
        return contactos[:limit] if limit else contactos

    def get_contact(self, contact_id: str) -> Contact:
        return self._contacts[contact_id]

    def find_by_phone(self, phone: str) -> Contact | None:
        alvo = phone.lstrip("+")
        for contact in self._contacts.values():
            if contact.phone.lstrip("+") == alvo:
                return contact
        return None

    def purchases_for(self, contact_id: str) -> list[Purchase]:
        return list(self._purchases.get(contact_id, []))

    def last_store_contact_at(self, contact_id: str) -> date | None:
        return self._store_contact.get(contact_id)

    # -- escrita -----------------------------------------------------------
    def log_sent(
        self, *, contact: Contact, milestone: Milestone, draft: Draft, at: datetime
    ) -> None:
        self.logged.append((contact.id, milestone.key, at))

    def add_note(self, contact_id: str, text: str) -> None:
        self.notes.append((contact_id, text))

    def mark_opt_out(self, contact_id: str) -> None:
        atual = self._contacts[contact_id]
        self._contacts[contact_id] = replace(atual, opted_out=True)

    # -- conveniencias de teste/demo --------------------------------------
    def set_store_contact(self, contact_id: str, when: date) -> None:
        self._store_contact[contact_id] = when

    def add_purchase(self, purchase: Purchase) -> None:
        self._purchases.setdefault(purchase.contact_id, []).append(purchase)
