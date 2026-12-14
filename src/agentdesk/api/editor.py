"""Editor de configuracao: a pagina que o cliente usa.

O cliente mexe num subconjunto de campos. Tudo passa por `parse_config`, o mesmo
validador do programador, e o resultado vai para `tenant.overrides.yaml`.

Sem autenticacao propria: protege-se com `AGENTDESK_EDITOR_TOKEN` (cabecalho
`X-Editor-Token`) e, em producao, com o proxy/VPN do cliente.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse

from ..config import Config, ConfigError, _expand, _read_yaml, overrides_path_for, parse_config
from ..editable import (
    DYNAMIC_FIELDS,
    EDITABLE_FIELDS,
    EditError,
    allowed_paths,
    changed_paths,
    edits_to_nested,
    merge_overrides,
)

_PAGINA = Path(__file__).with_name("editor.html")


def resumo(config: Config) -> dict[str, Any]:
    b = config.business
    return {
        "tenant": config.tenant_id,
        "name": config.tenant_name,
        "timezone": b.timezone,
        "quiet_hours": list(b.quiet_hours),
        "min_business_days_between": b.min_business_days_between,
        "max_messages_per_month": b.max_messages_per_month,
        "mode": config.autonomy.mode,
        "max_messages_per_day": config.autonomy.max_messages_per_day,
        "rules": [r.kind for r in config.rules],
        "playbook_milestones": sorted(config.playbook.milestones),
    }


def _valor(no: dict[str, Any], caminho: str) -> Any:
    atual: Any = no
    for parte in caminho.split("."):
        if not isinstance(atual, dict) or parte not in atual:
            return None
        atual = atual[parte]
    return atual


def campos(config_dict: dict[str, Any]) -> list[dict[str, Any]]:
    """Lista de campos para o formulario, com valor actual e limites."""
    merged = config_dict
    saida: list[dict[str, Any]] = []
    for spec in EDITABLE_FIELDS:
        saida.append(
            {
                "path": spec.path,
                "label": spec.label,
                "group": spec.group,
                "kind": spec.kind,
                "help": spec.help,
                "minimum": spec.minimum,
                "maximum": spec.maximum,
                "choices": list(spec.choices),
                "value": _valor(merged, spec.path),
            }
        )
    regras = (merged.get("cadence") or {}).get("rules") or []
    marcos = [r.get("kind") for r in regras if isinstance(r, dict) and r.get("kind")]
    for kind in marcos:
        for spec in DYNAMIC_FIELDS:
            caminho = spec.path.format(kind=kind)
            saida.append(
                {
                    "path": caminho,
                    "label": f"{spec.label} ({kind})",
                    "group": spec.group,
                    "kind": spec.kind,
                    "help": spec.help,
                    "minimum": spec.minimum,
                    "maximum": spec.maximum,
                    "choices": list(spec.choices),
                    "value": _valor(merged, caminho),
                }
            )
    return saida


def escrever_overrides(caminho: Path, overrides: dict[str, Any], autor: str = "editor") -> None:
    cabecalho = (
        f"# Alteracoes feitas no editor por {autor} em {date.today().isoformat()}.\n"
        "# A configuracao base nao foi tocada. Apagar este ficheiro repoe tudo.\n"
    )
    corpo = yaml.safe_dump(overrides, allow_unicode=True, sort_keys=False)
    caminho.write_text(cabecalho + corpo, encoding="utf-8")


def create_editor_router(config_path: str | Path, *, token: str = "") -> APIRouter:
    base_path = Path(config_path)
    router = APIRouter(prefix="/api")

    def _proteger(chave: str | None) -> None:
        if token and chave != token:
            raise HTTPException(status_code=401, detail="token do editor invalido")

    def _dados() -> tuple[dict[str, Any], dict[str, Any], Config]:
        base = _read_yaml(base_path)
        over_path = overrides_path_for(base_path)
        overrides = _read_yaml(over_path) if over_path.exists() else {}
        merged = merge_overrides(base, overrides)
        try:
            config = parse_config(_expand(merged))
        except ConfigError as exc:
            raise HTTPException(status_code=400, detail=f"configuracao invalida: {exc}") from exc
        return merged, overrides, config

    @router.get("/config")
    def ler_config(x_editor_token: str | None = Header(default=None)) -> dict[str, Any]:
        _proteger(x_editor_token)
        merged, overrides, config = _dados()
        return {
            "summary": resumo(config),
            "fields": campos(merged),
            "changed": changed_paths(_read_yaml(base_path), overrides),
            "overrides_file": overrides_path_for(base_path).name,
            "editable_paths": sorted(allowed_paths(merged)),
        }

    @router.put("/config")
    def gravar_config(
        corpo: dict[str, Any], x_editor_token: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _proteger(x_editor_token)
        base = _read_yaml(base_path)
        over_path = overrides_path_for(base_path)
        overrides = _read_yaml(over_path) if over_path.exists() else {}
        edits = (corpo or {}).get("edits") or {}
        if not edits:
            raise HTTPException(status_code=400, detail="nenhuma alteracao enviada")

        try:
            novos = edits_to_nested(edits, merge_overrides(base, overrides))
        except EditError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        total = merge_overrides(overrides, novos)
        try:
            config = parse_config(_expand(merge_overrides(base, total)))
        except ConfigError as exc:
            raise HTTPException(status_code=400, detail=f"configuracao invalida: {exc}") from exc

        escrever_overrides(over_path, total)
        return {
            "ok": True,
            "summary": resumo(config),
            "changed": changed_paths(base, total),
            "overrides_file": over_path.name,
        }

    @router.post("/config/reset")
    def repor_config(x_editor_token: str | None = Header(default=None)) -> dict[str, Any]:
        _proteger(x_editor_token)
        over_path = overrides_path_for(base_path)
        existia = over_path.exists()
        if existia:
            over_path.unlink()
        _, _, config = _dados()
        return {"ok": True, "removido": existia, "summary": resumo(config)}

    @router.post("/preview")
    def prever(x_editor_token: str | None = Header(default=None)) -> dict[str, Any]:
        """Quantas mensagens isto muda, sem enviar nada."""
        _proteger(x_editor_token)
        from ..config import load_tenant
        from ..factory import build_engine

        try:
            config = load_tenant(base_path)
            motor = build_engine(config)
            plano = motor.plan()
        except Exception as exc:  # noqa: BLE001 - o editor mostra o erro, nao rebenta
            return {"ok": False, "error": str(exc), "due": 0, "by_kind": {}, "blocked": {}}

        por_tipo: dict[str, int] = {}
        bloqueios: dict[str, int] = {}
        for item in plano:
            if item.decision.allowed:
                por_tipo[item.milestone.kind] = por_tipo.get(item.milestone.kind, 0) + 1
            else:
                bloqueios[item.decision.reason] = bloqueios.get(item.decision.reason, 0) + 1
        return {
            "ok": True,
            "error": None,
            "due": sum(por_tipo.values()),
            "by_kind": por_tipo,
            "blocked": bloqueios,
        }

    @router.get("/", response_class=HTMLResponse)
    def pagina() -> str:
        return _PAGINA.read_text(encoding="utf-8")

    return router


def editor_token_from_env() -> str:
    return os.environ.get("AGENTDESK_EDITOR_TOKEN", "")
