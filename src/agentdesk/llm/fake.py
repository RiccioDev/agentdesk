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

    def compose(self, request: ComposeRequest) -> list[str]:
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
                "Queria saber como voce tem dormido desde a compra?",
            ]

        if kind.startswith("pedir_aniversario"):
            return [
                f"Oi, {nome}! Queria deixar uma data guardada aqui.",
                "Me conta o dia e o mes do seu aniversario?",
            ]

        if kind.startswith("giro"):
            return [
                f"Oi, {nome}! Passando para lembrar do giro do colchao.",
                "Consegue virar o colchao esta semana?",
            ]

        rotulo = request.label or kind
        return [
            f"Oi, {nome}! {rotulo}.",
            "Como voce esta se sentindo com a compra?",
        ]
