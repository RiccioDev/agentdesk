"""Fornecedor deterministico. Usado nos testes, na demo e sem chave de API."""

from __future__ import annotations

from .base import ComposeRequest, first_name


class FakeProvider:
    """Escreve mensagens simples que respeitam a voz configurada.

    Nao tem inteligencia nenhuma de proposito: existe para o pipeline poder
    correr inteiro (plano, rascunho, lint, aprovacao, envio) sem depender de
    rede nem de credenciais.
    """

    name = "fake"

    def __init__(self, store_name: str = "loja") -> None:
        self.store_name = store_name

    def _do_playbook(self, request: ComposeRequest) -> list[str] | None:
        if request.playbook is None:
            return None
        exemplos = request.playbook.guide_for(request.kind).examples
        if not exemplos:
            return None
        bolhas = [linha.strip() for linha in exemplos[0].split("\n") if linha.strip()]
        return bolhas or None

    def compose(self, request: ComposeRequest) -> list[str]:
        exemplo = self._do_playbook(request)
        if exemplo:
            return exemplo

        nome = first_name(request.contact_name)
        loja = str(request.context.get("loja") or self.store_name)
        kind = request.kind

        if kind.startswith("aniversario"):
            return [
                f"Parabens, {nome}!",
                "Que o novo ano traga noites tranquilas?",
            ]

        if request.is_first_contact:
            return [
                f"Oi, {nome}! Aqui e do atendimento da {loja}.",
                "Queria saber como voce esta desde a compra?",
            ]

        if kind.startswith("pedir_aniversario"):
            return [
                f"Oi, {nome}! Queria deixar uma data guardada aqui.",
                "Me conta o dia e o mes do seu aniversario?",
            ]

        rotulo = request.label or kind
        return [
            f"Oi, {nome}! Passando por aqui sobre {rotulo.lower()}.",
            "Como voce esta se sentindo com a compra?",
        ]
