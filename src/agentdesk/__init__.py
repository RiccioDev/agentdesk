"""agentdesk: agente de pos-venda replicavel.

O nucleo (config, cadence, policy, style, engine) nao conhece nenhum
fornecedor. Os adaptadores (crm, channels, llm) sao ligados na factory.
"""

from .config import Autonomy, Config, ConfigError, Playbook, load_config, parse_config
from .engine import Engine, PlanItem, RunResult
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
    "Autonomy",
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
    "Playbook",
    "Policy",
    "Purchase",
    "RunResult",
    "SendResult",
    "Violation",
    "lint",
    "load_config",
    "parse_config",
]
