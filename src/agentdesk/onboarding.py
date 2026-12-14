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
        contactos = crm.list_contacts(limit=25)
        com_compra = sum(1 for c in contactos if c.phone or c.name)
        amostra = "amostra de 25, " if len(contactos) == 25 else ""
        checks.append(
            Check(
                "ok",
                "crm",
                f"{config.crm.type}: {amostra}{len(contactos)} contactos ligados "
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
            script = ""
            if isinstance(comando, list) and len(comando) > 1:
                candidato = str(comando[1])
                if candidato.lower().endswith(".py"):
                    script = candidato
            em_falta = []
            if alvo and not (shutil.which(alvo) or Path(alvo).exists()):
                em_falta.append(f"programa {alvo!r}")
            if script and not Path(script).exists():
                em_falta.append(f"script {Path(script).name!r}")
            if em_falta:
                checks.append(
                    Check("falta", "canal", f"{detalhe}: nao encontrado ({', '.join(em_falta)})")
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
        amostra = motor.plan(limit=10, contact_limit=50)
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


def criar_sandbox(destino: str | Path = "sandbox", hoje=None) -> Path:
    """Cliente de ensaio completo: 6 clientes, canal que nao envia, CRM em JSON.

    Serve para experimentar o produto de ponta a ponta sem credenciais nenhumas.
    """
    import json
    from datetime import date, timedelta

    import yaml

    pasta = Path(destino)
    pasta.mkdir(parents=True, exist_ok=True)
    hoje = hoje or date.today()

    def dias(atras: int) -> str:
        return (hoje - timedelta(days=atras)).isoformat()

    clientes = {
        "contacts": [
            {
                "id": "1",
                "name": "Ana Souza",
                "phone": "+5571999990001",
                "birthday": f"1990-{hoje.month:02d}-{hoje.day:02d}",
            },
            {"id": "2", "name": "Bruno Lima", "phone": "+5571999990002"},
            {
                "id": "3",
                "name": "Carla Dias",
                "phone": "+5571999990003",
                "birthday": f"1985-{hoje.month:02d}-01",
            },
            {"id": "4", "name": "Diego Alves", "phone": "+5571999990004", "opted_out": True},
            {"id": "5", "name": "Elisa Rocha", "phone": "+5571999990005"},
            {"id": "6", "name": "Fabio Nunes", "phone": "+5571999990006"},
        ],
        "purchases": [
            {
                "contact_id": "1",
                "sold_on": dias(100),
                "product": "produto A",
                "store": "Loja Centro",
            },
            {
                "contact_id": "2",
                "sold_on": dias(10),
                "product": "produto B",
                "store": "Loja Centro",
            },
            {
                "contact_id": "3",
                "sold_on": date(hoje.year - 2, hoje.month, 1).isoformat(),
                "product": "produto A",
                "store": "Loja Shopping",
            },
            {
                "contact_id": "4",
                "sold_on": dias(100),
                "product": "produto A",
                "store": "Loja Centro",
            },
            {
                "contact_id": "5",
                "sold_on": dias(40),
                "product": "produto B",
                "store": "Loja Centro",
            },
            {
                "contact_id": "6",
                "sold_on": dias(5),
                "product": "produto C",
                "store": "Loja Shopping",
            },
        ],
        # a loja falou com a Elisa ha 5 dias: nao se atropela o trabalho dela
        "store_contacts": {"5": dias(5)},
    }
    (pasta / "clientes.json").write_text(
        json.dumps(clientes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    tenant = {
        "tenant": {
            "id": "sandbox",
            "name": "Loja Sandbox",
            "description": "Cliente de ensaio: 6 clientes, canal que nao envia",
        },
        "business": {
            "timezone": "America/Sao_Paulo",
            "quiet_hours": [8, 18],
            "min_business_days_between": 3,
            "max_messages_per_month": 4,
        },
        "autonomy": {"mode": "approval", "max_messages_per_day": 10},
        "voice": {
            "language": "pt-BR",
            "max_bubbles": 2,
            "forbidden_chars": ["-", "\u2014", "\u2013"],
            "question_alone_last": True,
            "self_name": "Joao",
            "forbid_product_mention_on_first_contact": True,
        },
        "playbook": {
            "company": "Loja Sandbox, venda de produtos A, B e C",
            "products": ["produto A", "produto B", "produto C"],
            "dos": ["tratar por voce"],
            "donts": ["prometer prazo de entrega"],
            "milestones": {
                "primeiro_giro": {
                    "guide": "lembrar um cuidado simples com o produto",
                    "examples": [
                        "Oi, Ana! Passando para lembrar de um cuidado simples com o produto.\n"
                        "Consegue fazer isso esta semana?"
                    ],
                }
            },
        },
        "cadence": {
            "rules": [
                {
                    "kind": "primeiro_contato",
                    "label": "Primeiro contacto",
                    "after_days": 0,
                    "grace_days": 400,
                    "requires_first_contact": False,
                },
                {
                    "kind": "primeiro_giro",
                    "label": "Primeiro giro (90 dias)",
                    "after_days": 90,
                    "grace_days": 30,
                },
                {
                    "kind": "aniversario",
                    "label": "Aniversario",
                    "birthday": True,
                    "grace_days": 1,
                    "missing_kind": "pedir_aniversario",
                    "missing_after_days": 30,
                    "missing_grace_days": 45,
                },
                {"kind": "dois_anos", "label": "2 anos", "after_years": 2, "grace_days": 30},
            ]
        },
        "channel": {"type": "echo"},
        "crm": {"type": "json", "path": str((pasta / "clientes.json").as_posix())},
    }

    caminho = pasta / "tenant.yaml"
    caminho.write_text(
        "# Sandbox gerado por: agentdesk sandbox\n"
        "# Canal 'echo' nao envia nada. O CRM le de clientes.json ao lado.\n"
        + yaml.safe_dump(tenant, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    load_config(caminho)
    return caminho
