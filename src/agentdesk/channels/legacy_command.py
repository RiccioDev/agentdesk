"""Adaptador legado: plataformas sem API de envio (ex. plataforma por automacao).

Nao ha magia aqui. O canal legado nao fala o protocolo do fornecedor: delega
num comando externo que ja sabe enviar (um script, um bridge, um worker). O
contrato e simples e testavel:

    stdin  -> {"phone": "+55...", "text": "..."}
    stdout -> {"ok": true, "provider_id": "..."}  ou  {"ok": false, "error": "..."}

Exemplo de configuracao:

    channel:
      type: legacy_command
      command: ["python", "scripts/enviar_plataforma.py", "--json"]

Este adaptador existe para manter um cliente antigo a funcionar enquanto ele
migra para a API oficial. Nao e o caminho recomendado para clientes novos.
"""

from __future__ import annotations

import json
import shlex
import subprocess  # noqa: S404 - comando de confianca, vem da configuracao

from ..models import SendResult
from .base import ChannelError


class LegacyCommandChannel:
    name = "legacy_command"

    def __init__(self, command: list[str] | str, timeout: float = 60.0) -> None:
        self.command = shlex.split(command) if isinstance(command, str) else list(command)
        if not self.command:
            raise ChannelError("legacy_command precisa de um comando")
        self.timeout = timeout

    def send_text(self, phone: str, text: str) -> SendResult:
        entrada = json.dumps({"phone": phone, "text": text})
        try:
            processo = subprocess.run(  # noqa: S603
                self.command,
                input=entrada,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                encoding="utf-8",
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return SendResult(ok=False, error=f"falha ao correr o comando: {exc}")

        saida = (processo.stdout or "").strip()
        if not saida:
            return SendResult(
                ok=False,
                error=f"comando sem saida (exit {processo.returncode}): {processo.stderr[:200]}",
            )
        try:
            data = json.loads(saida.splitlines()[-1])
        except json.JSONDecodeError:
            return SendResult(ok=False, error=f"saida nao e JSON: {saida[:200]}")

        if data.get("ok"):
            return SendResult(ok=True, provider_id=data.get("provider_id"))
        return SendResult(ok=False, error=str(data.get("error", "erro desconhecido")))
