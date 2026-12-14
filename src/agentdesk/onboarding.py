"""Cria um tenant novo a partir do modelo vazio, ja validado."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import ConfigError, _read_yaml, load_config, load_tenant, parse_config

_MODELO = Path(__file__).with_name("templates") / "tenant-vazio.yaml"


def criar_tenant(
    *,
    tenant_id: str,
    nome: str,
    fuso: str = "America/Sao_Paulo",
    destino: str | Path | None = None,
    forcar: bool = False,
) -> Path:
    """Escreve tenants/<id>.yaml e valida antes de devolver o caminho."""
    if not tenant_id or not tenant_id.replace("-", "").replace("_", "").isalnum():
        raise ConfigError(f"tenant.id invalido: {tenant_id!r} (use letras, numeros e hifens)")
    if not nome.strip():
        raise ConfigError("nome do tenant e obrigatorio")

    saida = Path(destino) if destino else Path("tenants") / f"{tenant_id}.yaml"
    if saida.exists() and not forcar:
        raise ConfigError(f"{saida} ja existe (use --forcar para substituir)")

    texto = _MODELO.read_text(encoding="utf-8")
    texto = texto.replace("{{id}}", tenant_id).replace("{{nome}}", nome).replace("{{fuso}}", fuso)

    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(texto, encoding="utf-8")

    # validar o que ficou escrito: se falhar, o ficheiro sai para nao deixar lixo
    try:
        parse_config(_read_yaml(saida))
        load_config(saida)
    except ConfigError:
        saida.unlink(missing_ok=True)
        raise

    return saida


@dataclass(frozen=True, slots=True)
class Check:
    status: str  # ok | aviso | falta
    nome: str
    detalhe: str


def verificar_prontidao(config_path: str | Path) -> list[Check]:
    """O que falta para este tenant poder ligar. Nao envia nada nem altera nada."""
    import os
    import shutil

    from .config import overrides_path_for
    from .factory import build_channel, build_crm, build_llm
    from .store import SqliteStore

    checks: list[Check] = []

    try:
        config = load_tenant(config_path)
    except ConfigError as exc:
        return [Check("falta", "configuracao", str(exc))]

    exemplos = sum(len(g.examples) for g in config.playbook.milestones.values())
    rotulo_exemplos = "exemplo" if exemplos == 1 else "exemplos"
    checks.append(
        Check(
            "ok",
            "configuracao",
            f"{len(config.rules)} marcos, {len(config.playbook.products)} produtos, "
            f"{exemplos} {rotulo_exemplos} no playbook",
        )
    )
    if exemplos == 0:
        checks.append(
            Check("aviso", "playbook", "sem exemplos: as mensagens saem genericas")
        )

    over = overrides_path_for(config_path)
    checks.append(
        Check(
            "ok" if not over.exists() else "info",
            "alteracoes do cliente",
            over.name if over.exists() else "nenhuma (configuracao base)",
        )
    )

    # CRM
    crm_ok = True
    try:
        crm = build_crm(config)
        contactos = crm.list_contacts()
        com_compra = sum(1 for c in contactos if c.phone or c.name)
        checks.append(
            Check(
                "ok",
                "crm",
                f"{config.crm.type}: {len(contactos)} contactos ligados "
                f"({com_compra} legiveis)",
            )
        )
    except Exception as exc:  # noqa: BLE001 - o relatorio mostra o erro
        crm_ok = False
        checks.append(Check("falta", "crm", f"{config.crm.type}: {exc}"))

    # Canal
    try:
        canal = build_channel(config)
        detalhe = f"{getattr(canal, 'name', config.channel.type)}"
        if config.channel.type == "whatsapp_cloud":
            faltam = [
                var
                for var in ("WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET")
                if not os.environ.get(var)
            ]
            if faltam:
                checks.append(
                    Check(
                        "falta",
                        "canal",
                        f"{detalhe}; faltam {', '.join(faltam)} (webhook sem protecao)",
                    )
                )
            else:
                checks.append(Check("ok", "canal", detalhe))
        elif config.channel.type == "legacy_command":
            comando = config.channel.options.get("command") or []
            alvo = comando[0] if isinstance(comando, list) and comando else ""
            if alvo and not (shutil.which(alvo) or Path(alvo).exists()):
                checks.append(
                    Check("falta", "canal", f"{detalhe}: comando nao encontrado ({alvo})")
                )
            else:
                checks.append(Check("ok", "canal", detalhe))
        else:
            checks.append(Check("ok", "canal", detalhe))
    except Exception as exc:  # noqa: BLE001
        checks.append(Check("falta", "canal", str(exc)))

    # LLM
    if os.environ.get("AGENTDESK_LLM_API_KEY"):
        checks.append(
            Check("ok", "llm", os.environ.get("AGENTDESK_LLM_MODEL", "(modelo por omissao)"))
        )
    else:
        checks.append(
            Check("aviso", "llm", "sem chave propria: usa o FakeProvider (mensagens genericas)")
        )

    # Store
    try:
        caminho = Path("data") / f"{config.tenant_id}.sqlite"
        loja = SqliteStore(caminho)
        loja.close()
        checks.append(Check("ok", "estado", f"{caminho} gravavel"))
    except Exception as exc:  # noqa: BLE001
        checks.append(Check("falta", "estado", str(exc)))

    # Plano (amostra)
    if not crm_ok:
        checks.append(Check("info", "plano (amostra)", "nao verificado: CRM em falta"))
        return checks

    try:
        from .engine import Engine

        motor = Engine(
            config,
            crm=build_crm(config),
            channel=build_channel(config),
            llm=build_llm(config),
            store=SqliteStore(Path("data") / f"{config.tenant_id}.sqlite"),
        )
        amostra = motor.plan(limit=10)
        liberados = sum(1 for i in amostra if i.decision.allowed)
        motivos: dict[str, int] = {}
        for item in amostra:
            if not item.decision.allowed:
                motivos[item.decision.reason] = motivos.get(item.decision.reason, 0) + 1
        resumo_motivos = (
            "; ".join(f"{k} ({v})" for k, v in sorted(motivos.items(), key=lambda x: -x[1]))
            or "nenhum"
        )
        checks.append(
            Check(
                "ok" if liberados else "aviso",
                "plano (amostra)",
                f"{len(amostra)} marcos em janela: {liberados} liberados, "
                f"{len(amostra) - liberados} bloqueados ({resumo_motivos})",
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(Check("falta", "plano", str(exc)))

    return checks
