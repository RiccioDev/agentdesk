import hashlib
import hmac

from agentdesk.channels.whatsapp_cloud import (
    WhatsAppCloudChannel,
    parse_webhook,
    verify_signature,
)


class FakeResponse:
    def __init__(self, status_code: int = 200, payload: dict | None = None) -> None:
        self.status_code = status_code
        self._payload = payload or {}
        self.text = str(payload)

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        return None


class FakeClient:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple] = []

    def post(self, url: str, json=None, headers=None, **kwargs):
        self.calls.append((url, json, headers))
        return self.response


def payload_webhook(texto: str = "oi, tudo bem") -> dict:
    return {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "5571999990002",
                                    "id": "wamid.1",
                                    "timestamp": "1773144000",
                                    "type": "text",
                                    "text": {"body": texto},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }


def test_assinatura_valida():
    segredo = "app-secret"
    corpo = b'{"entry": []}'
    digest = hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
    assert verify_signature(segredo, corpo, f"sha256={digest}")


def test_assinatura_invalida():
    assert not verify_signature("app-secret", b"{}", "sha256=deadbeef")
    assert not verify_signature("app-secret", b"{}", None)
    assert not verify_signature("", b"{}", "sha256=abc")


def test_parse_webhook_extrai_texto():
    mensagens = parse_webhook(payload_webhook())
    assert len(mensagens) == 1
    assert mensagens[0].contact_phone == "5571999990002"
    assert mensagens[0].text == "oi, tudo bem"
    assert mensagens[0].received_at.tzinfo is not None


def test_parse_webhook_ignora_status():
    payload = {"entry": [{"changes": [{"value": {"statuses": [{"id": "x"}]}}]}]}
    assert parse_webhook(payload) == []


def test_envio_de_texto():
    client = FakeClient(FakeResponse(200, {"messages": [{"id": "wamid.abc"}]}))
    canal = WhatsAppCloudChannel(
        phone_number_id="123", token="token", api_version="v21.0", client=client
    )
    resultado = canal.send_text("5571999990002", "Oi!")

    assert resultado.ok
    assert resultado.provider_id == "wamid.abc"
    url, corpo, headers = client.calls[0]
    assert url == "https://graph.facebook.com/v21.0/123/messages"
    assert corpo["text"]["body"] == "Oi!"
    assert corpo["to"] == "5571999990002"
    assert headers["Authorization"] == "Bearer token"


def test_envio_com_erro_da_api():
    client = FakeClient(FakeResponse(400, {"error": {"message": "numero invalido"}}))
    canal = WhatsAppCloudChannel(phone_number_id="123", token="token", client=client)
    resultado = canal.send_text("000", "Oi!")

    assert not resultado.ok
    assert "400" in resultado.error
