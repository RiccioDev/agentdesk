"""Adaptador Odoo por JSON-RPC (API oficial, sem automatizar o browser).

O mapeamento de campos muda de instalacao para instalacao, por isso ele vive
na configuracao do tenant (`crm.options.mapping`), nao no codigo. Um cliente
com `res.partner` + `sale.order` funciona sem tocar em Python.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import httpx

from ..models import Contact, Draft, Milestone, Purchase
from .base import CRMError

MAPA_PADRAO: dict[str, str | None] = {
    "id": "id",
    "name": "name",
    "phone": "phone",
    "birthday": "birthday",
    "sold_on": "date_order",
    "product": None,
    "store": None,
    "amount": None,
    "partner": "partner_id",
    "opt_out": None,
}

# Campos que pertencem a cada modelo: pedir "sale_date" a res.partner da erro no Odoo.
_CAMPOS_CONTACTO = ("id", "name", "phone", "birthday", "opt_out")
_CAMPOS_COMPRA = ("id", "sold_on", "product", "store", "amount", "partner")


def _as_date(value: Any) -> date | None:
    if not value or value is False:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    texto = str(value)
    try:
        return date.fromisoformat(texto[:10])
    except ValueError:
        return None


class OdooCRM:
    """Fala com Odoo por /jsonrpc. Autentica uma vez e reaproveita o uid."""

    def __init__(
        self,
        *,
        url: str,
        db: str,
        login: str,
        password: str,
        contact_model: str = "res.partner",
        purchase_model: str = "sale.order",
        contact_domain: list | None = None,
        mapping: dict[str, str | None] | None = None,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not (url and db and login and password):
            raise CRMError(
                "odoo precisa de url, db, login e password "
                "(definir ODOO_URL, ODOO_DB, ODOO_LOGIN, ODOO_PASSWORD)"
            )
        self.url = url.rstrip("/")
        self.db = db
        self.login = login
        self._password = password
        self.contact_model = contact_model
        self.purchase_model = purchase_model
        self.contact_domain = contact_domain or []
        self.mapping = {**MAPA_PADRAO, **(mapping or {})}
        self.timeout = timeout
        self._client = client
        self._uid: int | None = None

    # -- transporte --------------------------------------------------------
    def _post(self, service: str, method: str, args: list) -> Any:
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {"service": service, "method": method, "args": args},
        }
        client = self._client or httpx.Client(timeout=self.timeout)
        try:
            response = client.post(f"{self.url}/jsonrpc", json=payload)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            raise CRMError(f"falha de rede no Odoo: {exc}") from exc
        finally:
            if self._client is None:
                client.close()
        if "error" in data:
            erro = data["error"]
            mensagem = erro.get("data", {}).get("message") or erro.get("message", "erro no Odoo")
            raise CRMError(f"Odoo: {mensagem}")
        return data.get("result")

    def authenticate(self) -> int:
        uid = self._post("common", "login", [self.db, self.login, self._password])
        if not uid:
            raise CRMError("credenciais do Odoo recusadas")
        self._uid = int(uid)
        return self._uid

    def execute_kw(self, model: str, method: str, args: list, kwargs: dict | None = None) -> Any:
        if self._uid is None:
            self.authenticate()
        try:
            return self._post(
                "object",
                "execute_kw",
                [self.db, self._uid, self._password, model, method, args, kwargs or {}],
            )
        except CRMError as exc:
            if "session" in str(exc).lower() and "expired" in str(exc).lower():
                self.authenticate()
                return self._post(
                    "object",
                    "execute_kw",
                    [self.db, self._uid, self._password, model, method, args, kwargs or {}],
                )
            raise

    # -- mapeamento --------------------------------------------------------
    def _campos(self, quais: tuple[str, ...]) -> list[str]:
        return sorted({self.mapping[k] for k in quais if self.mapping.get(k)})

    def _campos_contacto(self) -> list[str]:
        return self._campos(_CAMPOS_CONTACTO)

    def _campos_compra(self) -> list[str]:
        return self._campos(_CAMPOS_COMPRA)

    def _to_contact(self, row: dict[str, Any]) -> Contact:
        bruto_aniversario = row.get(self.mapping["birthday"] or "")
        return Contact(
            id=str(row.get(self.mapping["id"] or "id")),
            name=str(row.get(self.mapping["name"] or "name") or "").strip(),
            phone=str(row.get(self.mapping["phone"] or "phone") or "").strip(),
            birthday=_as_date(bruto_aniversario),
            opted_out=bool(row.get(self.mapping["opt_out"] or "", False)),
        )

    def _to_purchase(self, row: dict[str, Any], contact_id: str) -> Purchase:
        produto = row.get(self.mapping["product"] or "", "") if self.mapping["product"] else ""
        loja = row.get(self.mapping["store"] or "", "") if self.mapping["store"] else ""
        return Purchase(
            contact_id=contact_id,
            sold_on=_as_date(row.get(self.mapping["sold_on"] or "date_order")) or date.today(),
            product=str(produto or ""),
            store=str(loja or ""),
        )

    # -- API do CRM --------------------------------------------------------
    def list_contacts(self, limit: int | None = None) -> list[Contact]:
        kwargs: dict[str, Any] = {"fields": self._campos_contacto()}
        if limit:
            kwargs["limit"] = limit
        rows = self.execute_kw(
            self.contact_model,
            "search_read",
            [self.contact_domain],
            kwargs,
        )
        return [self._to_contact(r) for r in rows]

    def get_contact(self, contact_id: str) -> Contact:
        rows = self.execute_kw(
            self.contact_model,
            "read",
            [[int(contact_id)]],
            {"fields": self._campos_contacto()},
        )
        if not rows:
            raise CRMError(f"contacto {contact_id} nao existe no Odoo")
        return self._to_contact(rows[0])

    def find_by_phone(self, phone: str) -> Contact | None:
        campo = self.mapping["phone"] or "phone"
        domain = [[campo, "like", phone.lstrip("+")]]
        rows = self.execute_kw(
            self.contact_model,
            "search_read",
            [domain],
            {"fields": self._campos_contacto(), "limit": 1},
        )
        return self._to_contact(rows[0]) if rows else None

    def purchases_for(self, contact_id: str) -> list[Purchase]:
        campo = self.mapping["partner"] or "partner_id"
        domain = [[campo, "=", int(contact_id)]]
        rows = self.execute_kw(
            self.purchase_model,
            "search_read",
            [domain],
            {"fields": self._campos_compra()},
        )
        return [self._to_purchase(r, contact_id) for r in rows]

    def last_store_contact_at(self, contact_id: str) -> date | None:
        """Ponto de extensao.

        Cada empresa tem a sua ideia de 'a loja ja falou com este cliente'
        (canal de WhatsApp, chamada registada, campo no cartao). Sem uma regra
        configurada, devolve None e a politica nao bloqueia nada.
        """
        return None

    def log_sent(
        self, *, contact: Contact, milestone: Milestone, draft: Draft, at: datetime
    ) -> None:
        corpo = (
            f"Mensagem enviada ({milestone.label or milestone.kind}) "
            f"em {at.date().isoformat()}: {draft.text}"
        )
        self.add_note(contact.id, corpo)

    def add_note(self, contact_id: str, text: str) -> None:
        self.execute_kw(
            self.contact_model,
            "message_post",
            [[int(contact_id)]],
            {"body": text, "subtype_xmlid": "mail.mt_note"},
        )

    def mark_opt_out(self, contact_id: str) -> None:
        campo = self.mapping["opt_out"]
        if not campo:
            self.add_note(contact_id, "Cliente pediu para sair da lista (opt-out) via WhatsApp.")
            return
        self.execute_kw(self.contact_model, "write", [[int(contact_id)], {campo: True}])
