"""API HTTP: webhook do WhatsApp e fila de aprovacao.

O webhook e a unica porta de entrada de eventos. Tudo o que entra passa por
verificacao de assinatura antes de chegar ao motor.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from ..channels.whatsapp_cloud import parse_webhook, verify_signature
from ..engine import Engine
from ..models import DraftStatus


def create_app(
    engine: Engine,
    *,
    verify_token: str = "",
    app_secret: str = "",
    editor_config_path: str | None = None,
    editor_token: str = "",
) -> FastAPI:
    app = FastAPI(title="agentdesk", version="0.1.0")

    if editor_config_path:
        from .editor import create_editor_router

        app.include_router(create_editor_router(editor_config_path, token=editor_token))

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        return {"ok": True, "tenant": engine.config.tenant_id}

    @app.get("/webhook/whatsapp")
    def verify(
        hub_mode: str = Query("", alias="hub.mode"),
        hub_token: str = Query("", alias="hub.verify_token"),
        hub_challenge: str = Query("", alias="hub.challenge"),
    ):
        if hub_mode == "subscribe" and verify_token and hub_token == verify_token:
            return PlainTextResponse(hub_challenge)
        raise HTTPException(status_code=403, detail="verificacao recusada")

    @app.post("/webhook/whatsapp")
    async def receive(request: Request):
        corpo = await request.body()
        assinatura = request.headers.get("x-hub-signature-256")
        if app_secret and not verify_signature(app_secret, corpo, assinatura):
            raise HTTPException(status_code=401, detail="assinatura invalida")
        try:
            payload = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="json invalido") from exc

        mensagens = parse_webhook(payload)
        resultados = [engine.handle_inbound(m) for m in mensagens]
        return JSONResponse({"recebidas": len(mensagens), "tratamento": resultados})

    @app.get("/drafts")
    def drafts(status: str | None = None) -> list[dict[str, Any]]:
        filtro = DraftStatus(status) if status else None
        return [
            {
                "id": d.id,
                "contact_id": d.contact_id,
                "kind": d.kind,
                "status": d.status.value,
                "bubbles": d.bubbles,
                "notes": d.notes,
            }
            for d in engine.store.list_drafts(filtro)
        ]

    @app.post("/drafts/{draft_id}/approve")
    def approve(draft_id: str) -> dict[str, str]:
        try:
            draft = engine.approve(draft_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="rascunho inexistente") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"id": draft.id, "status": draft.status.value}

    @app.post("/drafts/{draft_id}/send")
    def send(draft_id: str) -> dict[str, Any]:
        try:
            resultado = engine.send(draft_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="rascunho inexistente") from exc
        if not resultado.ok:
            raise HTTPException(status_code=409, detail=resultado.error)
        return {"ok": True, "provider_id": resultado.provider_id}

    return app
