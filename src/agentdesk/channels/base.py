"""Canais de envio. Trocar de canal nao muda o motor."""

from __future__ import annotations

from typing import Protocol

from ..models import SendResult


class Channel(Protocol):
    name: str

    def send_text(self, phone: str, text: str) -> SendResult: ...


class ChannelError(RuntimeError):
    """Erro de configuracao ou de credenciais do canal."""


class EchoChannel:
    """Nao envia nada: registra. Para demo, testes e ensaio a seco."""

    name = "echo"

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send_text(self, phone: str, text: str) -> SendResult:
        self.sent.append((phone, text))
        return SendResult(ok=True, provider_id=f"echo-{len(self.sent)}")
