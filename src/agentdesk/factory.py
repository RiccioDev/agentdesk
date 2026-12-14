"""Construcao dos adaptadores a partir da configuracao do tenant.

Este e o unico sitio que sabe quais implementacoes existem. O motor recebe
objectos ja prontos.
"""

from __future__ import annotations

import os

from .channels.base import ChannelError, EchoChannel
from .channels.legacy_command import LegacyCommandChannel
from .channels.whatsapp_cloud import WhatsAppCloudChannel
from .config import Config, ConfigError
from .crm.memory import InMemoryCRM
from .crm.odoo import OdooCRM
from .llm.base import LLMProvider
from .llm.fake import FakeProvider
from .llm.openai_compat import OpenAICompatibleProvider


def build_crm(config: Config):
    tipo = config.crm.type
    opcoes = dict(config.crm.options)
    if tipo == "memory":
        return InMemoryCRM()
    if tipo == "json":
        from .crm.json_crm import JsonCRM

        return JsonCRM(str(opcoes.get("path", "clientes.json")))
    if tipo == "odoo":
        return OdooCRM(
            url=str(opcoes.get("url", "")),
            db=str(opcoes.get("db", "")),
            login=str(opcoes.get("login", "")),
            password=str(opcoes.get("password", "")),
            contact_model=str(opcoes.get("contact_model", "res.partner")),
            purchase_model=str(opcoes.get("purchase_model", "sale.order")),
            contact_domain=opcoes.get("contact_domain"),
            mapping=opcoes.get("mapping"),
        )
    raise ConfigError(f"crm.type desconhecido: {tipo!r} (use 'odoo' ou 'memory')")


def build_channel(config: Config):
    tipo = config.channel.type
    opcoes = dict(config.channel.options)
    if tipo == "echo":
        return EchoChannel()
    if tipo == "whatsapp_cloud":
        return WhatsAppCloudChannel(
            phone_number_id=str(opcoes.get("phone_number_id", "")),
            token=str(opcoes.get("token", "")),
            api_version=str(opcoes.get("api_version", "v21.0")),
        )
    if tipo == "legacy_command":
        return LegacyCommandChannel(opcoes.get("command", []))
    raise ChannelError(f"channel.type desconhecido: {tipo!r}")


def build_llm(config: Config) -> LLMProvider:
    """LLM por variavel de ambiente: uma chave serve qualquer fornecedor.

    Sem AGENTDESK_LLM_API_KEY definida, usa o FakeProvider (nao gasta nada e
    nao precisa de rede).
    """
    chave = os.environ.get("AGENTDESK_LLM_API_KEY", "")
    if not chave:
        return FakeProvider(store_name=config.tenant_name)
    return OpenAICompatibleProvider(
        base_url=os.environ.get("AGENTDESK_LLM_BASE_URL", "https://api.openai.com/v1"),
        api_key=chave,
        model=os.environ.get("AGENTDESK_LLM_MODEL", "gpt-4o-mini"),
    )


def build_engine(config: Config, *, store=None, llm: LLMProvider | None = None):
    """Monta o motor completo. `store` e `llm` podem ser injectados (testes)."""
    from .engine import Engine
    from .store import SqliteStore

    return Engine(
        config,
        crm=build_crm(config),
        channel=build_channel(config),
        llm=llm or build_llm(config),
        store=store if store is not None else SqliteStore(f"data/{config.tenant_id}.sqlite"),
    )
