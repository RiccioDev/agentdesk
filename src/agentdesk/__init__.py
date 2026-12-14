"""agentdesk: agente de pos-venda replicavel.

O nucleo (config, cadence, policy, style, engine) nao conhece nenhum
fornecedor. Os adaptadores (crm, channels, llm) sao ligados na factory.
"""

from .config import Config, ConfigError, load_config, parse_config
from .engine import Engine, PlanItem
from .models import (
    Contact,
    Decision,
    Draft,
    DraftStatus,
    InboundMessage,
    Milestone,
    Purchase,
    SendResult,
)
from .policy import Policy
from .style import Violation, lint

__version__ = "0.1.0"

__all__ = [
    "Config",
    "ConfigError",
    "Contact",
    "Decision",
    "Draft",
    "DraftStatus",
    "Engine",
    "InboundMessage",
    "Milestone",
    "PlanItem",
    "Policy",
    "Purchase",
    "SendResult",
    "Violation",
    "lint",
    "load_config",
    "parse_config",
]
