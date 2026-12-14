"""CRM em ficheiro JSON: ensaio completo sem depender de um CRM a serio.

Serve para o cliente experimentar o produto, para testes e para importar uma lista
pequena de clientes sem montar Odoo. Nao substitui o Odoo em producao.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..models import Contact, Draft, Milestone, Purchase
from .base import CRMError


def _data(valor: Any) -> date | None:
    if not valor:
        return None
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    if isinstance(valor, datetime):
        return valor.date()
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


class JsonCRM:
    """Le contactos e compras de um JSON; grava opt-out e notas no disco."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.exists():
            raise CRMError(f"ficheiro de clientes nao encontrado: {self.path}")
        self._dados = json.loads(self.path.read_text(encoding="utf-8"))
        self._contactos: dict[str, Contact] = {}
        for bruto in self._dados.get("contacts") or []:
            contacto = Contact(
                id=str(bruto["id"]),
                name=str(bruto.get("name", "")),
                phone=str(bruto.get("phone", "")),
                birthday=_data(bruto.get("birthday")),
                opted_out=bool(bruto.get("opted_out", False)),
            )
            self._contactos[contacto.id] = contacto
        self._compras: dict[str, list[Purchase]] = {}
        for bruto in self._dados.get("purchases") or []:
            compra = Purchase(
                contact_id=str(bruto["contact_id"]),
                sold_on=_data(bruto.get("sold_on")) or date.today(),
                product=str(bruto.get("product", "")),
                store=str(bruto.get("store", "")),
            )
            self._compras.setdefault(compra.contact_id, []).append(compra)
        self._loja: dict[str, date] = {}
        for chave, valor in (self._dados.get("store_contacts") or {}).items():
            quando = _data(valor)
            if quando:
                self._loja[str(chave)] = quando
        self.notas_path = self.path.with_name(f"{self.path.stem}.notas.md")

    # -- leitura -----------------------------------------------------------
    def list_contacts(self, limit: int | None = None) -> list[Contact]:
        contactos = list(self._contactos.values())
        return contactos[:limit] if limit else contactos

    def get_contact(self, contact_id: str) -> Contact:
        if contact_id not in self._contactos:
            raise CRMError(f"contacto {contact_id} nao existe em {self.path.name}")
        return self._contactos[contact_id]

    def find_by_phone(self, phone: str) -> Contact | None:
        alvo = phone.lstrip("+")
        return next((c for c in self._contactos.values() if c.phone.lstrip("+") == alvo), None)

    def purchases_for(self, contact_id: str) -> list[Purchase]:
        return list(self._compras.get(contact_id, []))

    def last_store_contact_at(self, contact_id: str) -> date | None:
        return self._loja.get(contact_id)

    # -- escrita -----------------------------------------------------------
    def _escrever_nota(self, texto: str) -> None:
        with self.notas_path.open("a", encoding="utf-8") as ficheiro:
            ficheiro.write(f"- {date.today().isoformat()} — {texto}\n")

    def log_sent(
        self, *, contact: Contact, milestone: Milestone, draft: Draft, at: datetime
    ) -> None:
        self._escrever_nota(
            f"[{contact.name}] {milestone.label or milestone.kind}: {draft.text}"
        )

    def add_note(self, contact_id: str, text: str) -> None:
        self._escrever_nota(f"[{contact_id}] {text}")

    def mark_opt_out(self, contact_id: str) -> None:
        if contact_id not in self._contactos:
            return
        self._contactos[contact_id] = replace(self._contactos[contact_id], opted_out=True)
        for bruto in self._dados.get("contacts") or []:
            if str(bruto.get("id")) == contact_id:
                bruto["opted_out"] = True
        self.path.write_text(
            json.dumps(self._dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        self._escrever_nota(f"[{contact_id}] pediu para sair da lista (opt-out)")

    # -- conveniencias -----------------------------------------------------
    def set_store_contact(self, contact_id: str, when: date) -> None:
        self._loja[contact_id] = when
