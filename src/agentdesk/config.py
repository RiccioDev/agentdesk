"""Carregamento e validacao da configuracao de um tenant.

Um cliente = um ficheiro YAML. Nada de valores de negocio no codigo: se uma
regra so faz sentido para uma empresa, ela pertence ao YAML, nao ao Python.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_ENV = re.compile(r"\$\{([A-Z0-9_]+)\}")


class ConfigError(ValueError):
    """Configuracao invalida. A mensagem diz o que corrigir."""


@dataclass(frozen=True, slots=True)
class Business:
    timezone: str = "UTC"
    quiet_hours: tuple[int, int] = (8, 18)
    business_days_only: bool = True
    min_business_days_between: int = 3
    recent_store_contact_days: int = 60
    max_messages_per_month: int = 4
    require_approval: bool = True
    thread_active_hours: int = 24


@dataclass(frozen=True, slots=True)
class Voice:
    language: str = "pt-BR"
    max_bubbles: int = 3
    max_chars_per_bubble: int = 420
    max_emojis_per_bubble: int = 2
    forbidden_chars: tuple[str, ...] = ()
    forbidden_terms: tuple[str, ...] = ()
    question_alone_last: bool = True
    self_name: str | None = None
    forbid_product_mention_on_first_contact: bool = False


@dataclass(frozen=True, slots=True)
class Rule:
    """Uma regra de cadencia.

    Exatamente uma origem de data: `after_days`, `after_years`, `birthday` ou
    `on_month_day`. `grace_days` diz quao atrasado o marco ainda pode ser
    criado; passado isso, considera-se perdido e nao se inventa.
    """

    kind: str
    label: str = ""
    after_days: int | None = None
    after_years: int | None = None
    birthday: bool = False
    on_month_day: tuple[int, int] | None = None
    grace_days: int = 30
    lead_days: int = 0
    missing_kind: str | None = None
    missing_after_days: int = 30
    missing_grace_days: int = 30
    requires_first_contact: bool = True

    def __post_init__(self) -> None:
        origins = [
            self.after_days is not None,
            self.after_years is not None,
            self.birthday,
            self.on_month_day is not None,
        ]
        if sum(origins) != 1:
            raise ConfigError(
                f"regra '{self.kind}': indicar exatamente uma origem "
                "(after_days, after_years, birthday ou on_month_day)"
            )


_ESCALATE_PADRAO = (
    "reclamacao",
    "reclamação",
    "reembolso",
    "devolucao",
    "devolução",
    "procon",
    "advogado",
    "processo",
)


@dataclass(frozen=True, slots=True)
class Autonomy:
    """Quanta liberdade o agente tem. Decisao do cliente, nao do programador.

    - `approval`: tudo passa por um humano antes de sair.
    - `auto`: sai sozinho, com travões (falha de linter nunca sai, limite diario,
      palavras de escalada pausam o cliente).

    Ambas usam exactamente o mesmo motor: muda so quem carrega no botao.
    """

    mode: str = "approval"
    max_messages_per_day: int = 40
    escalate_keywords: tuple[str, ...] = _ESCALATE_PADRAO
    review_rate: float = 0.0


@dataclass(frozen=True, slots=True)
class MilestoneGuide:
    """O que a empresa quer dizer neste marco, com exemplos reais dela."""

    guide: str = ""
    examples: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Playbook:
    """O que o agente sabe sobre ESTA empresa.

    E o que substitui "treinar o bot": em vez de ajustar pesos de um modelo,
    damos-lhe o contexto certo (o que a empresa vende, como fala, o que quer
    dizer em cada marco e exemplos de mensagens que ela mesma aprovou).
    """

    company: str = ""
    products: tuple[str, ...] = ()
    dos: tuple[str, ...] = ()
    donts: tuple[str, ...] = ()
    faq: tuple[str, ...] = ()
    milestones: dict[str, MilestoneGuide] = field(default_factory=dict)

    def guide_for(self, kind: str) -> MilestoneGuide:
        if kind in self.milestones:
            return self.milestones[kind]
        base = kind.split("_")[0]
        for chave, guia in self.milestones.items():
            if chave and (chave == base or kind.startswith(chave)):
                return guia
        return MilestoneGuide()


@dataclass(frozen=True, slots=True)
class ChannelConfig:
    type: str
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CRMConfig:
    type: str
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Config:
    tenant_id: str
    tenant_name: str
    business: Business
    voice: Voice
    rules: tuple[Rule, ...]
    channel: ChannelConfig
    crm: CRMConfig
    description: str = ""
    autonomy: Autonomy = field(default_factory=Autonomy)
    playbook: Playbook = field(default_factory=Playbook)


def _expand(value: Any) -> Any:
    """Substitui ${VAR} pelo ambiente. Segredo nao se escreve no YAML."""
    if isinstance(value, str):
        return _ENV.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v) for v in value]
    return value


def _pair(value: Any, name: str) -> tuple[int, int]:
    try:
        start, end = value
        return int(start), int(end)
    except Exception as exc:  # noqa: BLE001 - queremos a mensagem amigavel
        raise ConfigError(f"{name}: esperado par [inicio, fim], veio {value!r}") from exc


def _rule(raw: dict[str, Any]) -> Rule:
    if "kind" not in raw:
        raise ConfigError(f"regra sem 'kind': {raw!r}")
    month_day = raw.get("on_month_day")
    return Rule(
        kind=str(raw["kind"]),
        label=str(raw.get("label", raw["kind"])),
        after_days=raw.get("after_days"),
        after_years=raw.get("after_years"),
        birthday=bool(raw.get("birthday", False)),
        on_month_day=tuple(month_day) if month_day else None,
        grace_days=int(raw.get("grace_days", 30)),
        lead_days=int(raw.get("lead_days", 0)),
        missing_kind=raw.get("missing_kind"),
        missing_after_days=int(raw.get("missing_after_days", 30)),
        missing_grace_days=int(raw.get("missing_grace_days", 30)),
        requires_first_contact=bool(raw.get("requires_first_contact", True)),
    )


def _autonomy(raw: dict[str, Any], business_raw: dict[str, Any]) -> Autonomy:
    """Le a autonomia. Aceita a chave antiga business.require_approval."""
    mode = raw.get("mode")
    if mode is None:
        legado = business_raw.get("require_approval")
        mode = "approval" if legado is None or legado else "auto"
    mode = str(mode).lower()
    if mode not in ("approval", "auto"):
        raise ConfigError(f"autonomy.mode invalido: {mode!r} (use 'approval' ou 'auto')")

    review_rate = float(raw.get("review_rate", 0.0))
    if not 0.0 <= review_rate <= 1.0:
        raise ConfigError("autonomy.review_rate tem de estar entre 0 e 1")

    limite = int(raw.get("max_messages_per_day", 40))
    if limite < 1:
        raise ConfigError("autonomy.max_messages_per_day tem de ser pelo menos 1")

    return Autonomy(
        mode=mode,
        max_messages_per_day=limite,
        escalate_keywords=tuple(raw.get("escalate_keywords") or _ESCALATE_PADRAO),
        review_rate=review_rate,
    )


def _playbook(raw: dict[str, Any]) -> Playbook:
    marcos: dict[str, MilestoneGuide] = {}
    for kind, valor in (raw.get("milestones") or {}).items():
        if isinstance(valor, str):
            marcos[str(kind)] = MilestoneGuide(guide=valor)
            continue
        if not isinstance(valor, dict):
            raise ConfigError(f"playbook.milestones.{kind} invalido")
        marcos[str(kind)] = MilestoneGuide(
            guide=str(valor.get("guide", "")),
            examples=tuple(str(e) for e in (valor.get("examples") or ())),
        )
    return Playbook(
        company=str(raw.get("company", "")),
        products=tuple(str(p) for p in (raw.get("products") or ())),
        dos=tuple(str(d) for d in (raw.get("dos") or ())),
        donts=tuple(str(d) for d in (raw.get("donts") or ())),
        faq=tuple(str(f) for f in (raw.get("faq") or ())),
        milestones=marcos,
    )


def parse_config(data: dict[str, Any]) -> Config:
    """Constroi um Config a partir de um dicionario ja expandido."""
    tenant = data.get("tenant") or {}
    if not tenant.get("id"):
        raise ConfigError("tenant.id e obrigatorio")

    business_raw = data.get("business") or {}
    voice_raw = data.get("voice") or {}
    cadence_raw = data.get("cadence") or {}
    channel_raw = data.get("channel") or {}
    crm_raw = data.get("crm") or {}

    rules_raw = cadence_raw.get("rules") or []
    if not rules_raw:
        raise ConfigError("cadence.rules nao pode estar vazio")

    kinds = [r["kind"] for r in rules_raw if isinstance(r, dict) and "kind" in r]
    repetidos = {k for k in kinds if kinds.count(k) > 1}
    if repetidos:
        raise ConfigError(f"regras duplicadas: {sorted(repetidos)}")

    business = Business(
        timezone=str(business_raw.get("timezone", "UTC")),
        quiet_hours=_pair(business_raw.get("quiet_hours", [8, 18]), "business.quiet_hours"),
        business_days_only=bool(business_raw.get("business_days_only", True)),
        min_business_days_between=int(business_raw.get("min_business_days_between", 3)),
        recent_store_contact_days=int(business_raw.get("recent_store_contact_days", 60)),
        max_messages_per_month=int(business_raw.get("max_messages_per_month", 4)),
        require_approval=bool(business_raw.get("require_approval", True)),
        thread_active_hours=int(business_raw.get("thread_active_hours", 24)),
    )
    start, end = business.quiet_hours
    if not (0 <= start < end <= 24):
        raise ConfigError(f"business.quiet_hours invalido: {business.quiet_hours}")

    voice = Voice(
        language=str(voice_raw.get("language", "pt-BR")),
        max_bubbles=int(voice_raw.get("max_bubbles", 3)),
        max_chars_per_bubble=int(voice_raw.get("max_chars_per_bubble", 420)),
        max_emojis_per_bubble=int(voice_raw.get("max_emojis_per_bubble", 2)),
        forbidden_chars=tuple(voice_raw.get("forbidden_chars") or ()),
        forbidden_terms=tuple(voice_raw.get("forbidden_terms") or ()),
        question_alone_last=bool(voice_raw.get("question_alone_last", True)),
        self_name=voice_raw.get("self_name") or None,
        forbid_product_mention_on_first_contact=bool(
            voice_raw.get("forbid_product_mention_on_first_contact", False)
        ),
    )

    if not channel_raw.get("type"):
        raise ConfigError("channel.type e obrigatorio")
    if not crm_raw.get("type"):
        raise ConfigError("crm.type e obrigatorio")

    autonomy = _autonomy(data.get("autonomy") or {}, business_raw)
    playbook = _playbook(data.get("playbook") or {})

    return Config(
        tenant_id=str(tenant["id"]),
        tenant_name=str(tenant.get("name", tenant["id"])),
        description=str(tenant.get("description", "")),
        business=business,
        voice=voice,
        rules=tuple(_rule(r) for r in rules_raw),
        channel=ChannelConfig(
            type=str(channel_raw["type"]),
            options={k: v for k, v in channel_raw.items() if k != "type"},
        ),
        crm=CRMConfig(
            type=str(crm_raw["type"]),
            options={k: v for k, v in crm_raw.items() if k != "type"},
        ),
        autonomy=autonomy,
        playbook=playbook,
    )


def _read_yaml(p: Path) -> dict[str, Any]:
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        marca = getattr(exc, "problem_mark", None)
        onde = f" (linha {marca.line + 1}, coluna {marca.column + 1})" if marca else ""
        problema = getattr(exc, "problem", None) or str(exc)
        dica = ""
        if "tab" in problema.lower() or "\\t" in problema:
            dica = " Indentacao com espacos, nunca com tab."
        elif "mapping values" in problema:
            dica = " Valor com dois pontos tem de ir entre aspas."
        raise ConfigError(f"YAML invalido em {p}{onde}: {problema}.{dica}") from exc


def overrides_path_for(path: str | Path) -> Path:
    """As alteracoes do cliente vivem ao lado da base: tenant.overrides.yaml."""
    p = Path(path)
    return p.with_name(f"{p.stem}.overrides.yaml")


def load_config(path: str | Path) -> Config:
    """Le o YAML, expande ${VAR} e valida. Falha cedo, com mensagem util."""
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"configuracao nao encontrada: {p}")
    return parse_config(_expand(_read_yaml(p)))


def load_tenant(path: str | Path) -> Config:
    """Base + alteracoes do cliente. O que o cliente editou ganha.

    A base fica intacta (com os comentarios que explicam as regras); as
    alteracoes do cliente ficam num ficheiro separado, para se ver o que foi
    ele, comparar e desfazer.
    """
    from .editable import merge_overrides

    p = Path(path)
    if not p.exists():
        raise ConfigError(f"configuracao nao encontrada: {p}")
    base = _read_yaml(p)
    over = overrides_path_for(p)
    if over.exists():
        base = merge_overrides(base, _read_yaml(over))
    return parse_config(_expand(base))
