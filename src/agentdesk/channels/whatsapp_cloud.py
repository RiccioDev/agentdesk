"""Canal oficial: WhatsApp Cloud API (Meta).

E o canal que um cliente novo usa: API documentada, webhook assinado, sem
automacao de browser. Duas responsabilidades: enviar texto e validar o que a
Meta nos manda de volta.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime
from typing import Any

import httpx

from ..models import InboundMessage, SendResult
from .base import ChannelError

GRAPH = "https://graph.facebook.com"


class WhatsAppCloudChannel:
    name = "whatsapp_cloud"

    def __init__(
        self,
        *,
        phone_number_id: str,
        token: str,
        api_version: str = "v21.0",
        timeout: float = 15.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not phone_number_id or not token:
            raise ChannelError(
                "whatsapp_cloud precisa de phone_number_id e token "
                "(definir WHATSAPP_PHONE_NUMBER_ID e WHATSAPP_TOKEN)"
            )
        self.phone_number_id = phone_number_id
        self.token = token
        self.api_version = api_version
        self.timeout = timeout
        self._client = client

    def send_text(self, phone: str, text: str) -> SendResult:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone,
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        client = self._client or httpx.Client(timeout=self.timeout)
        try:
            response = client.post(
                f"{GRAPH}/{self.api_version}/{self.phone_number_id}/messages",
                json=payload,
                headers=headers,
            )
            if response.status_code >= 400:
                return SendResult(
                    ok=False,
                    error=f"HTTP {response.status_code}: {response.text[:300]}",
                )
            data: dict[str, Any] = response.json()
            mensagens = data.get("messages") or []
            provider_id = mensagens[0].get("id") if mensagens else None
            return SendResult(ok=True, provider_id=provider_id)
        except httpx.HTTPError as exc:
            return SendResult(ok=False, error=f"falha de rede: {exc}")
        finally:
            if self._client is None:
                client.close()


def verify_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """Confere X-Hub-Signature-256. Sem isto, qualquer um forja um webhook."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


def parse_webhook(payload: dict[str, Any]) -> list[InboundMessage]:
    """Extrai mensagens de texto do payload da Cloud API. Ignora status."""
    recebidas: list[InboundMessage] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for mensagem in value.get("messages") or []:
                if mensagem.get("type") != "text":
                    continue
                corpo = (mensagem.get("text") or {}).get("body", "")
                timestamp = mensagem.get("timestamp")
                when = (
                    datetime.fromtimestamp(int(timestamp), tz=UTC)
                    if timestamp
                    else datetime.now(tz=UTC)
                )
                recebidas.append(
                    InboundMessage(
                        contact_phone=str(mensagem.get("from", "")),
                        text=corpo,
                        received_at=when,
                        provider_id=mensagem.get("id"),
                    )
                )
    return recebidas
