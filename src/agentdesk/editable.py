"""O que o cliente pode mudar sozinho, e como.

Regra do produto: o cliente edita um subconjunto pequeno, sempre validado pelo
mesmo `parse_config` que o programador usa. Nunca YAML cru. O que ele mudar vai
para um ficheiro `*.overrides.yaml` ao lado da configuração base, para se poder
ver o que foi o cliente, comparar e desfazer.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any


class EditError(ValueError):
    """Alteracao recusada: campo nao editavel ou valor fora dos limites."""


@dataclass(frozen=True, slots=True)
class FieldSpec:
    path: str
    label: str
    group: str
    kind: str  # time_range | int | choice | text | text_list | multiline
    help: str = ""
    minimum: int | None = None
    maximum: int | None = None
    choices: tuple[str, ...] = ()
    dynamic: bool = False


EDITABLE_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec(
        path="business.quiet_hours",
        label="Horario de envio",
        group="Horario",
        kind="time_range",
        help="Entre que horas o agente pode falar com clientes, no fuso da empresa.",
        minimum=0,
        maximum=24,
    ),
    FieldSpec(
        path="business.min_business_days_between",
        label="Dias uteis entre contactos",
        group="Ritmo",
        kind="int",
        help="Tempo minimo antes de falar outra vez com o mesmo cliente.",
        minimum=0,
        maximum=15,
    ),
    FieldSpec(
        path="business.max_messages_per_month",
        label="Maximo de mensagens por mes, por cliente",
        group="Ritmo",
        kind="int",
        minimum=1,
        maximum=15,
    ),
    FieldSpec(
        path="autonomy.mode",
        label="Quem liberta as mensagens",
        group="Autonomia",
        kind="choice",
        choices=("approval", "auto"),
        help="approval: alguem aprova antes de enviar. auto: o agente envia sozinho, com travoes.",
    ),
    FieldSpec(
        path="autonomy.max_messages_per_day",
        label="Limite de mensagens por dia",
        group="Autonomia",
        kind="int",
        help="So se aplica no modo automatico.",
        minimum=1,
        maximum=200,
    ),
    FieldSpec(
        path="voice.max_bubbles",
        label="Maximo de bolhas por mensagem",
        group="Tom",
        kind="int",
        minimum=1,
        maximum=5,
    ),
    FieldSpec(
        path="voice.max_emojis_per_bubble",
        label="Maximo de emojis por bolha",
        group="Tom",
        kind="int",
        minimum=0,
        maximum=3,
    ),
    FieldSpec(
        path="voice.self_name",
        label="Nome que nunca deve ser escrito",
        group="Tom",
        kind="text",
        help="Deixar vazio se nao houver.",
    ),
    FieldSpec(
        path="playbook.company",
        label="A empresa em uma frase",
        group="Manual da empresa",
        kind="text",
    ),
    FieldSpec(
        path="playbook.dos",
        label="Sempre fazer",
        group="Manual da empresa",
        kind="text_list",
        help="Uma regra por linha.",
    ),
    FieldSpec(
        path="playbook.donts",
        label="Nunca fazer",
        group="Manual da empresa",
        kind="text_list",
        help="Uma regra por linha.",
    ),
)

DYNAMIC_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec(
        path="playbook.milestones.{kind}.guide",
        label="O que dizer neste momento",
        group="Exemplos por momento",
        kind="multiline",
        dynamic=True,
    ),
    FieldSpec(
        path="playbook.milestones.{kind}.examples",
        label="Mensagens que ja usamos",
        group="Exemplos por momento",
        kind="text_list",
        help="Uma mensagem por linha. Para duas bolhas, separar com \\n.",
        dynamic=True,
    ),
)

_LIMITE_TEXTO = 600
_LIMITE_LISTA = 30
_LIMITE_ITEM = 500


def allowed_paths(config_dict: dict[str, Any]) -> set[str]:
    """Todos os caminhos que o cliente pode tocar, ja com os marcos reais."""
    caminhos = {f.path for f in EDITABLE_FIELDS}
    marcos = [
        r.get("kind")
        for r in ((config_dict.get("cadence") or {}).get("rules") or [])
        if isinstance(r, dict) and r.get("kind")
    ]
    for spec in DYNAMIC_FIELDS:
        for kind in marcos:
            caminhos.add(spec.path.format(kind=kind))
    return caminhos


def spec_for(path: str, config_dict: dict[str, Any]) -> FieldSpec:
    if path not in allowed_paths(config_dict):
        raise EditError(f"campo nao editavel: {path}")
    for spec in EDITABLE_FIELDS:
        if spec.path == path:
            return spec
    for spec in DYNAMIC_FIELDS:
        prefixo, _, resto = spec.path.partition("{kind}")
        if path.startswith(prefixo) and path.endswith(resto):
            return spec
    raise EditError(f"campo nao editavel: {path}")  # pragma: no cover


def _validar_valor(spec: FieldSpec, valor: Any) -> Any:
    tipo = spec.kind

    if tipo == "int":
        if isinstance(valor, bool) or not isinstance(valor, int):
            raise EditError(f"{spec.path}: esperado numero inteiro")
        if spec.minimum is not None and valor < spec.minimum:
            raise EditError(f"{spec.path}: minimo {spec.minimum}")
        if spec.maximum is not None and valor > spec.maximum:
            raise EditError(f"{spec.path}: maximo {spec.maximum}")
        return valor

    if tipo == "time_range":
        if not isinstance(valor, (list, tuple)) or len(valor) != 2:
            raise EditError(f"{spec.path}: esperado [inicio, fim]")
        try:
            inicio, fim = int(valor[0]), int(valor[1])
        except (TypeError, ValueError) as exc:
            raise EditError(f"{spec.path}: horas tem de ser numeros") from exc
        if not 0 <= inicio < fim <= 24:
            raise EditError(f"{spec.path}: tem de ser 0 <= inicio < fim <= 24")
        return [inicio, fim]

    if tipo == "choice":
        texto = str(valor)
        if texto not in spec.choices:
            raise EditError(f"{spec.path}: usar um de {spec.choices}")
        return texto

    if tipo in ("text", "multiline"):
        if valor is None:
            return None
        if not isinstance(valor, str):
            raise EditError(f"{spec.path}: esperado texto")
        texto = valor.strip()
        if len(texto) > _LIMITE_TEXTO:
            raise EditError(f"{spec.path}: maximo {_LIMITE_TEXTO} caracteres")
        return texto or None

    if tipo == "text_list":
        if isinstance(valor, str):
            valor = [linha for linha in valor.splitlines() if linha.strip()]
        if not isinstance(valor, (list, tuple)):
            raise EditError(f"{spec.path}: esperado lista de linhas")
        itens = [str(i).strip() for i in valor if str(i).strip()]
        if len(itens) > _LIMITE_LISTA:
            raise EditError(f"{spec.path}: maximo {_LIMITE_LISTA} linhas")
        for item in itens:
            if len(item) > _LIMITE_ITEM:
                raise EditError(f"{spec.path}: cada linha ate {_LIMITE_ITEM} caracteres")
        return itens

    raise EditError(f"{spec.path}: tipo desconhecido {tipo}")  # pragma: no cover


def _definir(no: dict[str, Any], caminho: str, valor: Any) -> None:
    partes = caminho.split(".")
    atual = no
    for parte in partes[:-1]:
        proximo = atual.get(parte)
        if not isinstance(proximo, dict):
            proximo = {}
            atual[parte] = proximo
        atual = proximo
    atual[partes[-1]] = valor


def edits_to_nested(edits: dict[str, Any], config_dict: dict[str, Any]) -> dict[str, Any]:
    """Valida cada alteracao e devolve-a em arvore YAML (so o que mudou)."""
    if not isinstance(edits, dict):
        raise EditError("esperado um dicionario de alteracoes")
    ninho: dict[str, Any] = {}
    for caminho, valor in edits.items():
        spec = spec_for(caminho, config_dict)
        _definir(ninho, caminho, _validar_valor(spec, valor))
    return ninho


def merge_overrides(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Junta a configuracao base com as alteracoes do cliente (o cliente ganha)."""
    resultado = copy.deepcopy(base)
    for chave, valor in (overrides or {}).items():
        atual = resultado.get(chave)
        if isinstance(valor, dict) and isinstance(atual, dict):
            resultado[chave] = merge_overrides(atual, valor)
        else:
            resultado[chave] = copy.deepcopy(valor)
    return resultado


def _folhas(no: Any, prefixo: str = "") -> dict[str, Any]:
    if isinstance(no, dict):
        saida: dict[str, Any] = {}
        for chave, valor in no.items():
            saida.update(_folhas(valor, f"{prefixo}.{chave}" if prefixo else chave))
        return saida
    return {prefixo: no}


def changed_paths(base: dict[str, Any], overrides: dict[str, Any]) -> list[dict[str, Any]]:
    """O que o cliente mudou, em lista, para mostrar antes e depois."""
    base_folhas = _folhas(base)
    mudadas: list[dict[str, Any]] = []
    for caminho, valor in _folhas(overrides).items():
        anterior = base_folhas.get(caminho)
        if anterior != valor:
            mudadas.append({"path": caminho, "from": anterior, "to": valor})
    return sorted(mudadas, key=lambda d: d["path"])
