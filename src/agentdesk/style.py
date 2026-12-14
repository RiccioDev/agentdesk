"""Linter de estilo: a voz da empresa como regra executavel.

Foi o que mais custou no projeto real. Uma mensagem tecnicamente correcta que
usa travessao, escreve o nome do vendedor ou mete tres perguntas nao passa.
Aqui isso deixa de depender de memoria e passa a ser verificavel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .config import Voice

# Faixas mais usadas em WhatsApp: simbolos e pictogramas, bandeiras e emojis de texto.
_EMOJI = re.compile(
    "[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f1e6-\U0001f1ff\u2728\u2764\ufe0f]"
)
_QUESTION = "?"


@dataclass(frozen=True, slots=True)
class Violation:
    code: str
    message: str
    bubble: int | None = None

    def __str__(self) -> str:
        onde = f" (bolha {self.bubble + 1})" if self.bubble is not None else ""
        return f"{self.code}{onde}: {self.message}"


def count_emojis(text: str) -> int:
    return len(_EMOJI.findall(text))


def lint(
    bubbles: list[str],
    voice: Voice,
    *,
    is_first_contact: bool = False,
    product: str | None = None,
) -> list[Violation]:
    """Devolve todas as violacoes. Lista vazia = pode ser enviada."""
    problems: list[Violation] = []

    if not bubbles or any(not b.strip() for b in bubbles):
        problems.append(Violation("empty_bubble", "nenhuma bolha pode estar vazia"))

    if len(bubbles) > voice.max_bubbles:
        problems.append(
            Violation(
                "too_many_bubbles",
                f"{len(bubbles)} bolhas, maximo {voice.max_bubbles}",
            )
        )

    for index, bubble in enumerate(bubbles):
        if len(bubble) > voice.max_chars_per_bubble:
            problems.append(
                Violation(
                    "bubble_too_long",
                    f"{len(bubble)} caracteres, maximo {voice.max_chars_per_bubble}",
                    index,
                )
            )
        for char in voice.forbidden_chars:
            if char in bubble:
                problems.append(
                    Violation("forbidden_char", f"caractere proibido {char!r}", index)
                )
        for term in voice.forbidden_terms:
            if term.lower() in bubble.lower():
                problems.append(Violation("forbidden_term", f"expressao proibida {term!r}", index))
        emojis = count_emojis(bubble)
        if emojis > voice.max_emojis_per_bubble:
            problems.append(
                Violation(
                    "too_many_emojis",
                    f"{emojis} emojis, maximo {voice.max_emojis_per_bubble}",
                    index,
                )
            )
        if voice.self_name and voice.self_name.lower() in bubble.lower():
            problems.append(
                Violation("self_name", f"o nome {voice.self_name!r} nao se escreve", index)
            )

    if voice.question_alone_last and bubbles:
        last = bubbles[-1]
        tem_pergunta = any(_QUESTION in b for b in bubbles)
        if tem_pergunta and _QUESTION not in last:
            problems.append(
                Violation("question_not_last", "a pergunta tem de ficar na ultima bolha")
            )
        elif _QUESTION in last:
            if last.count(_QUESTION) > 1:
                problems.append(
                    Violation("question_crowded", "uma pergunta por mensagem", len(bubbles) - 1)
                )
            after = last.split(_QUESTION)[-1].strip(" .!\u2026\ufe0f")
            after = _EMOJI.sub("", after).strip()
            if after:
                problems.append(
                    Violation(
                        "question_not_isolated",
                        "depois da pergunta nao vai mais nada",
                        len(bubbles) - 1,
                    )
                )

    if (
        is_first_contact
        and voice.forbid_product_mention_on_first_contact
        and product
        and any(product.lower() in b.lower() for b in bubbles)
    ):
        problems.append(
            Violation("product_on_first_contact", "produto nao se cita no primeiro contacto")
        )

    return problems
