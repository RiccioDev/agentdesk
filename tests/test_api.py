import hashlib
import hmac
import json
from datetime import date

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from agentdesk.api.app import create_app  # noqa: E402


def assinar(segredo: str, corpo: bytes) -> str:
    return "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()


@pytest.fixture()
def app(engine):
    return create_app(engine, verify_token="token-verificacao", app_secret="segredo-app")


def test_healthz(app):
    with TestClient(app) as client:
        resposta = client.get("/healthz")
        assert resposta.status_code == 200
        assert resposta.json() == {"ok": True, "tenant": "teste"}


def test_verificacao_do_webhook(app):
    with TestClient(app) as client:
        ok = client.get(
            "/webhook/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "token-verificacao",
                "hub.challenge": "12345",
            },
        )
        assert ok.status_code == 200
        assert ok.text == "12345"

        recusado = client.get(
            "/webhook/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "errado",
                "hub.challenge": "12345",
            },
        )
        assert recusado.status_code == 403


def test_webhook_sem_assinatura_valida_e_recusado(app):
    with TestClient(app) as client:
        resposta = client.post("/webhook/whatsapp", json={"entry": []})
        assert resposta.status_code == 401


def test_webhook_autentico_registra_entrada(app, engine):
    corpo = json.dumps(
        {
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
                                        "text": {"body": "quero sair"},
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
    ).encode("utf-8")

    with TestClient(app) as client:
        resposta = client.post(
            "/webhook/whatsapp",
            content=corpo,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": assinar("segredo-app", corpo),
            },
        )
        assert resposta.status_code == 200
        assert resposta.json()["recebidas"] == 1
        assert resposta.json()["tratamento"] == ["opt_out"]

    assert engine.crm.get_contact("2").opted_out


def test_fila_de_aprovacao(app, engine):
    plano = engine.plan(today=date(2026, 3, 10))
    draft = engine.draft(next(i for i in plano if i.contact.id == "2"))

    with TestClient(app) as client:
        pendentes = client.get("/drafts", params={"status": "pending"}).json()
        assert [d["id"] for d in pendentes] == [draft.id]

        assert client.post(f"/drafts/{draft.id}/send").status_code == 409
        assert client.post(f"/drafts/{draft.id}/approve").status_code == 200
        envio = client.post(f"/drafts/{draft.id}/send")
        assert envio.status_code == 200
        assert envio.json()["ok"] is True

        assert client.post("/drafts/nao-existe/approve").status_code == 404
