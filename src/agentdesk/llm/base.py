"""Fornecedores de LLM. O motor nao sabe qual e: so pede bolhas."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..config import Playbook, Voice


@dataclass(frozen=True, slots=True)
class ComposeRequest:
    contact_name: str
    kind: str
    label: str
    language: str
    voice: Voice
    is_first_contact: bool
    context: dict[str, Any] = field(default_factory=dict)
    feedback: tuple[str, ...] = ()
    playbook: Playbook | None = None


class LLMProvider(Protocol):
    def compose(self, request: ComposeRequest) -> list[str]: ...


class LLMError(RuntimeError):
    """Falha ao obter uma mensagem utilizavel do modelo."""


def first_name(full_name: str) -> str:
    parts = [p for p in full_name.strip().split() if p]
    return parts[0] if parts else full_name


def _first_names_parts(request: ComposeRequest) -> str:
    return first_name(request.contact_name)
def _blocos_da_empresa(request: ComposeRequest) -> list[str]:
    """O manual do cliente: o que ele vende, como fala, o que quer dizer aqui."""
    pb = request.playbook
    if pb is None:
        return []
    blocos: list[str] = []
    if pb.company:
        blocos.append(f"Empresa: {pb.company}")
    if pb.products:
        blocos.append("O que a empresa vende: " + "; ".join(pb.products))
    guia = pb.guide_for(request.kind)
    if guia.guide:
        blocos.append(f"Orientacao para este marco: {guia.guide}")
    if guia.examples:
        exemplos = "\n".join(f"  {i}. {e}" for i, e in enumerate(guia.examples, start=1))
        blocos.append("Mensagens que a propria empresa aprovou:\n" + exemplos)
    if pb.dos:
        blocos.append("Sempre: " + "; ".join(pb.dos))
    if pb.donts:
        blocos.append("Nunca: " + "; ".join(pb.donts))
    if pb.faq:
        blocos.append("Perguntas frequentes:\n" + "\n".join(f"  - {f}" for f in pb.faq))
    return blocos


def build_messages(request: ComposeRequest) -> list[dict[str, str]]:
    """Prompt do sistema + pedido. Separado para poder ser testado sozinho."""
    voice = request.voice
    regras = [
        f"lingua: {request.language}",
        f"maximo de bolhas: {voice.max_bubbles}",
        f"maximo de caracteres por bolha: {voice.max_chars_per_bubble}",
        f"maximo de emojis por bolha: {voice.max_emojis_per_bubble}",
    ]
    if voice.forbidden_chars:
        regras.append(
            "nunca usar os caracteres: " + " ".join(repr(c) for c in voice.forbidden_chars)
        )
    if voice.forbidden_terms:
        regras.append("nunca usar as expressoes: " + ", ".join(voice.forbidden_terms))
    if voice.question_alone_last:
        regras.append("a pergunta, se existir, fica sozinha na ultima bolha")
    if voice.self_name:
        regras.append(f"nunca escrever o nome {voice.self_name}")

    contexto = "\n".join(f"{k}: {v}" for k, v in request.context.items() if v)
    empresa = "\n".join(_blocos_da_empresa(request))
    user = (
        f"Cliente: {request.contact_name}\n"
        f"Marco da jornada: {request.label or request.kind}\n"
        f"Primeiro contacto: {'sim' if request.is_first_contact else 'nao'}\n"
        f"{contexto}\n"
    )
    if empresa:
        user += f"\nManual desta empresa:\n{empresa}\n"
    user += (
        "\nEscreve a mensagem seguindo o manual da empresa. Responde apenas JSON: "
        '{"bubbles": ["primeira bolha", "segunda bolha"]}'
    )
    if request.feedback:
        user += "\n\nA versao anterior foi rejeitada por: " + "; ".join(request.feedback)
    return [
        {
            "role": "system",
            "content": (
                "Escreves mensagens de pos-venda por WhatsApp para clientes reais. "
                "Tom humano, directo, sem cliches de marketing. Quando houver um "
                "manual da empresa, ele manda sobre o teu estilo. Regras obrigatorias:\n- "
                + "\n- ".join(regras)
            ),
        },
        {"role": "user", "content": user},
    ]


def parse_bubbles(raw: str) -> list[str]:
    """Aceita JSON {"bubbles": [...]} ou uma lista solta, mesmo com texto a volta."""
    texto = raw.strip()
    if texto.startswith("```"):
        texto = texto.strip("`")
        if texto.lower().startswith("json"):
            texto = texto[4:]
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio != -1 and fim > inicio:
        try:
            data = json.loads(texto[inicio : fim + 1])
            bolhas = data.get("bubbles") or data.get("bubbles".upper())
            if isinstance(bolhas, list):
                return [str(b).strip() for b in bolhas if str(b).strip()]
        except json.JSONDecodeError:
            pass
    inicio, fim = texto.find("["), texto.rfind("]")
    if inicio != -1 and fim > inicio:
        try:
            data = json.loads(texto[inicio : fim + 1])
            if isinstance(data, list):
                return [str(b).strip() for b in data if str(b).strip()]
        except json.JSONDecodeError:
            pass
    raise LLMError(f"resposta sem lista de bolhas: {raw[:200]!r}")
