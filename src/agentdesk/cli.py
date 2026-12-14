"""CLI: demo, plano, linter e servidor.

`python -m agentdesk demo` corre o pipeline inteiro sem rede, sem chave de API
e sem enviar nada para ninguem. E a melhor forma de ver o sistema a funcionar.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, timedelta

from .channels.base import EchoChannel
from .config import ConfigError, load_tenant, overrides_path_for, parse_config
from .crm.memory import InMemoryCRM
from .engine import Engine
from .llm.fake import FakeProvider
from .models import Contact, Draft, DraftStatus, Purchase
from .store import InMemoryStore
from .style import lint


def _demo_config() -> dict:
    return {
        "tenant": {"id": "demo", "name": "Loja Demo"},
        "business": {
            "timezone": "America/Bahia",
            "quiet_hours": [8, 18],
            "business_days_only": True,
            "min_business_days_between": 3,
            "recent_store_contact_days": 60,
            "max_messages_per_month": 4,
            "require_approval": True,
        },
        "voice": {
            "language": "pt-BR",
            "max_bubbles": 2,
            "max_chars_per_bubble": 420,
            "max_emojis_per_bubble": 2,
            "forbidden_chars": ["-", "\u2014", "\u2013"],
            "question_alone_last": True,
            "self_name": "Joao",
            "forbid_product_mention_on_first_contact": True,
        },
        "cadence": {
            "rules": [
                {
                    "kind": "primeiro_contato",
                    "label": "Primeiro contacto",
                    "after_days": 0,
                    "requires_first_contact": False,
                },
                {"kind": "primeiro_giro", "label": "Primeiro giro", "after_days": 90},
                {
                    "kind": "aniversario",
                    "label": "Aniversario",
                    "birthday": True,
                    "lead_days": 0,
                    "grace_days": 1,
                },
                {"kind": "dois_anos", "label": "2 anos de compra", "after_years": 2},
            ]
        },
        "channel": {"type": "echo"},
        "crm": {"type": "memory"},
    }


def _demo_crm(today: date):
    contactos = [
        Contact(id="1", name="Ana Souza", phone="+5571999990001", birthday=today),
        Contact(id="2", name="Bruno Lima", phone="+5571999990002"),
        Contact(id="3", name="Carla Dias", phone="+5571999990003"),
        Contact(id="4", name="Diego Alves", phone="+5571999990004", opted_out=True),
    ]
    compras = [
        Purchase(contact_id="1", sold_on=today - timedelta(days=120), store="Loja Sul"),
        Purchase(contact_id="2", sold_on=today - timedelta(days=10), store="Loja Sul"),
        Purchase(contact_id="3", sold_on=date(today.year - 2, today.month, 1), store="Loja Norte"),
        Purchase(contact_id="4", sold_on=today - timedelta(days=100), store="Loja Sul"),
    ]
    crm = InMemoryCRM(contactos, compras)
    crm.set_store_contact("3", today - timedelta(days=5))
    return crm


def cmd_demo(_args: argparse.Namespace) -> int:
    config = parse_config(_demo_config())
    hoje = datetime.now(tz=UTC).astimezone().date()
    agora = datetime.combine(hoje, datetime.min.time(), tzinfo=UTC).replace(hour=13)
    crm = _demo_crm(hoje)
    store = InMemoryStore()
    engine = Engine(
        config,
        crm=crm,
        channel=EchoChannel(),
        llm=FakeProvider(store_name="Loja Demo"),
        store=store,
        clock=lambda: agora,
    )
    semente = Draft(
        id="semente",
        contact_id="4",
        milestone_key=f"4:primeiro_contato:{hoje.isoformat()}",
        kind="primeiro_contato",
        bubbles=["semente"],
        created_at=agora,
    )
    store.mark_sent(semente, at=agora - timedelta(days=40), provider_id="semente")

    print("=" * 70)
    print("1. PLANO: que marcos venceram e quem pode receber")
    print("=" * 70)
    plano = engine.plan(today=hoje)
    if not plano:
        print("nada a fazer hoje")
    for item in plano:
        estado = "OK  " if item.decision.allowed else "BLOQ"
        print(
            f"[{estado}] {item.contact.name:<14} {item.milestone.kind:<15} "
            f"vence {item.milestone.due_on} -> {item.decision}"
        )

    print()
    print("=" * 70)
    print("2. RASCUNHOS: o LLM escreve, o linter decide se passa")
    print("=" * 70)
    rascunhos = []
    for item in plano:
        if not item.decision.allowed:
            continue
        draft = engine.draft(item)
        rascunhos.append(draft)
        print(f"\n[{draft.id}] {item.contact.name} ({draft.kind})")
        for numero, bolha in enumerate(draft.bubbles, start=1):
            print(f"  bolha {numero}: {bolha}")
        if draft.notes:
            print(f"  ATENCAO: {'; '.join(draft.notes)}")
        else:
            print("  linter: aprovado")

    print()
    print("=" * 70)
    print("3. APROVACAO HUMANA + ENVIO")
    print("=" * 70)
    canal = engine.channel
    for draft in rascunhos:
        bloqueado = engine.send(draft.id)
        print(f"\n{draft.id}: envio sem aprovacao -> {bloqueado.error}")
        engine.approve(draft.id)
        resultado = engine.send(draft.id)
        print(f"{draft.id}: aprovado e enviado -> ok={resultado.ok} id={resultado.provider_id}")
        if resultado.ok:
            print(f"   nota deixada no CRM: {'sim' if crm.logged else 'nao'}")
        else:
            print(f"   bloqueado: {resultado.error}")

    print()
    print("=" * 70)
    print("4. IDEMPOTENCIA E TRAVAS")
    print("=" * 70)
    if rascunhos:
        repetido = engine.send(rascunhos[0].id)
        print(f"reenviar o mesmo rascunho -> {repetido.error}")
        chave = rascunhos[0].milestone_key
        volta = [i for i in engine.plan(today=hoje) if i.milestone.key == chave]
        print(f"o marco enviado volta ao plano? {'sim' if volta else 'nao'}")

    print()
    print("=" * 70)
    print("5. MODO AUTONOMO: o mesmo motor, sem aprovacao")
    print("=" * 70)
    dados_auto = _demo_config()
    dados_auto["autonomy"] = {"mode": "auto", "max_messages_per_day": 1}
    config_auto = parse_config(dados_auto)
    store_auto = InMemoryStore()
    motor_auto = Engine(
        config_auto,
        crm=_demo_crm(hoje),
        channel=EchoChannel(),
        llm=FakeProvider(store_name="Loja Demo"),
        store=store_auto,
        clock=lambda: agora,
    )
    for resultado in motor_auto.run(today=hoje):
        nome = resultado.item.contact.name
        kind = resultado.item.milestone.kind
        print(f"[{nome:<14}] {kind:<16} {resultado.estado}")
    print()
    print("em modo auto, cada rascunho nasce aprovado e sai sozinho; o limite")
    print("diario e o linter continuam a travar. Nada disto mudou no motor.")

    print()
    print(f"mensagens que o canal recebeu: {len(canal.sent)}")
    print(f"rascunhos no store: {len(store.list_drafts())} "
          f"({len(store.list_drafts(DraftStatus.SENT))} enviados)")
    print(f"eventos auditados: {len(store.events())}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Uma volta completa: planear, escrever e (se auto) enviar."""
    from .factory import build_engine

    config = load_tenant(args.config)
    engine = build_engine(config)
    resultados = engine.run(limit=args.limite, contact_limit=args.limite_clientes)

    print(f"tenant: {config.tenant_id} | autonomia: {config.autonomy.mode}")
    if not resultados:
        print("nenhum marco em janela")
        return 0
    for r in resultados:
        print(f"[{r.item.contact.name:<22}] {r.item.milestone.kind:<18} {r.estado}")

    enviados = sum(1 for r in resultados if r.result and r.result.ok)
    pendentes = sum(1 for r in resultados if r.draft is not None and r.result is None)
    bloqueados = len(resultados) - enviados - pendentes
    print(f"\n{enviados} enviados, {pendentes} aguardam aprovacao, {bloqueados} bloqueados")
    return 0


def cmd_new_tenant(args: argparse.Namespace) -> int:
    """Cria tenants/<id>.yaml a partir do modelo vazio, ja validado."""
    from .onboarding import criar_tenant

    try:
        caminho = criar_tenant(
            tenant_id=args.id,
            nome=args.nome,
            fuso=args.fuso,
            destino=args.out,
            forcar=args.forcar,
        )
    except ConfigError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2

    print(f"tenant criado: {caminho}")
    print()
    print("proximos passos:")
    print(f"  1. preencher o que esta entre < > (playbook, marcos, voz) em {caminho}")
    print(f"  2. agentdesk validate --config {caminho}")
    print(f"  3. agentdesk onboard  --config {caminho}   (o que falta para ligar)")
    return 0


def cmd_onboard(args: argparse.Namespace) -> int:
    """Relatorio de prontidao: o que falta para este tenant poder ligar."""
    from .onboarding import verificar_prontidao

    checks = verificar_prontidao(args.config)
    print(f"Prontidao do tenant: {args.config}")
    print()
    for check in checks:
        print(f"  [{check.status:<5}] {check.nome:<22} {check.detalhe}")
    faltam = [c for c in checks if c.status == "falta"]
    print()
    if faltam:
        print(f"NAO esta pronto: {len(faltam)} item(ns) em falta.")
        return 1
    print("Pronto para ligar.")
    return 0


def cmd_sandbox(args: argparse.Namespace) -> int:
    """Cria um cliente de ensaio completo, sem credenciais nem envios reais."""
    from .onboarding import criar_sandbox

    try:
        caminho = criar_sandbox(args.dir)
    except (ConfigError, OSError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2

    pasta = caminho.parent
    print(f"sandbox criado: {pasta.resolve()}")
    print(f"  {caminho.name:<16} configuracao do cliente de ensaio (canal echo: nao envia nada)")
    print(f"  {'clientes.json':<16} 6 clientes com compras em datas reais")
    print(f"  {'notas.md':<16} criado quando o CRM receber notas")
    print()
    print("para experimentar:")
    print(f"  agentdesk validate --config {caminho}")
    print(f"  agentdesk onboard  --config {caminho}")
    print(f"  agentdesk plan     --config {caminho}")
    print(f"  agentdesk run      --config {caminho} --limite 5")
    print(f"  agentdesk serve    --config {caminho} --port 8000   (editor em /api/)")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Diz se o YAML esta correcto, sem precisar de CRM, canal ou rede."""
    config = load_tenant(args.config)
    b = config.business
    print(f"configuracao valida: {args.config}")
    over = overrides_path_for(args.config)
    if over.exists():
        print(f"  alteracoes  : {over.name} (editor do cliente) aplicadas por cima da base")
    else:
        print("  alteracoes  : nenhuma (a correr a configuracao base)")
    print(f"  tenant      : {config.tenant_id} ({config.tenant_name})")
    print(
        f"  horario     : {b.timezone} | {b.quiet_hours[0]}h as {b.quiet_hours[1]}h"
        f" | cadencia minima de {b.min_business_days_between} dias uteis"
    )
    print(
        f"  autonomia   : {config.autonomy.mode}"
        f" | limite diario {config.autonomy.max_messages_per_day}"
    )
    print(
        f"  voz         : maximo {config.voice.max_bubbles} bolhas,"
        f" {len(config.voice.forbidden_chars)} caracteres proibidos"
    )
    print(f"  marcos      : {len(config.rules)} -> " + ", ".join(r.kind for r in config.rules))
    pb = config.playbook
    exemplos = sum(len(g.examples) for g in pb.milestones.values())
    marcos_guia = len(pb.milestones)
    print(
        f"  playbook    : {len(pb.products)} produtos,"
        f" {marcos_guia} {'marco' if marcos_guia == 1 else 'marcos'} com guia,"
        f" {exemplos} {'exemplo' if exemplos == 1 else 'exemplos'}"
    )
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    from .factory import build_engine

    config = load_tenant(args.config)
    engine = build_engine(config)
    plano = engine.plan(contact_limit=args.limite_clientes)
    print(f"tenant: {config.tenant_id} ({config.tenant_name})")
    print(f"data de referencia: {engine.today()}")
    if not plano:
        print("nenhum marco em janela")
        return 0
    for item in plano:
        estado = "OK  " if item.decision.allowed else "BLOQ"
        print(f"[{estado}] {item.contact.name:<24} {item.milestone.kind:<16} {item.decision}")
    return 0


def cmd_lint(args: argparse.Namespace) -> int:
    config = load_tenant(args.config)
    texto = open(args.ficheiro, encoding="utf-8").read()
    bolhas = [b.strip() for b in texto.split("\n---\n") if b.strip()]
    problemas = lint(
        bolhas,
        config.voice,
        is_first_contact=args.primeiro_contacto,
        product=args.produto,
    )
    if not problemas:
        print(f"ok: {len(bolhas)} bolhas, sem violacoes")
        return 0
    for problema in problemas:
        print(f"- {problema}")
    return 1


def cmd_serve(args: argparse.Namespace) -> int:
    import os

    import uvicorn

    from .api.app import create_app
    from .api.editor import editor_token_from_env
    from .factory import build_engine

    config = load_tenant(args.config)
    engine = build_engine(config)
    app = create_app(
        engine,
        verify_token=os.environ.get("WHATSAPP_VERIFY_TOKEN", ""),
        app_secret=os.environ.get("WHATSAPP_APP_SECRET", ""),
        editor_config_path=args.config,
        editor_token=editor_token_from_env(),
    )
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    from .envfile import load_dotenv

    load_dotenv()  # .env ao lado do cwd; o ambiente real tem prioridade

    parser = argparse.ArgumentParser(prog="agentdesk", description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)

    demo = sub.add_parser("demo", help="corre o pipeline inteiro sem rede")
    demo.set_defaults(func=cmd_demo)

    plan = sub.add_parser("plan", help="mostra o plano de hoje para um tenant")
    plan.add_argument("--config", required=True)
    plan.add_argument(
        "--limite-clientes",
        type=int,
        default=None,
        help="ler no maximo N clientes do CRM (util em bases grandes)",
    )
    plan.set_defaults(func=cmd_plan)

    validate = sub.add_parser("validate", help="verifica o YAML do tenant e resume o que leu")
    validate.add_argument("--config", required=True)
    validate.set_defaults(func=cmd_validate)

    novo = sub.add_parser("new-tenant", help="cria um tenant novo a partir do modelo vazio")
    novo.add_argument("--id", required=True, help="identificador curto (ex. clinica-sorriso)")
    novo.add_argument("--nome", required=True, help="nome da empresa")
    novo.add_argument("--fuso", default="America/Sao_Paulo")
    novo.add_argument(
        "--out", default=None, help="caminho de saida (por omissao tenants/<id>.yaml)"
    )
    novo.add_argument("--forcar", action="store_true", help="substituir se ja existir")
    novo.set_defaults(func=cmd_new_tenant)

    onboard = sub.add_parser("onboard", help="relatorio do que falta para o tenant ligar")
    onboard.add_argument("--config", required=True)
    onboard.set_defaults(func=cmd_onboard)

    sandbox = sub.add_parser("sandbox", help="cria um cliente de ensaio (nao envia nada)")
    sandbox.add_argument("--dir", default="sandbox", help="pasta de destino")
    sandbox.set_defaults(func=cmd_sandbox)

    run_cmd = sub.add_parser("run", help="uma volta completa: planear, escrever e enviar")
    run_cmd.add_argument("--config", required=True)
    run_cmd.add_argument("--limite", type=int, default=None, help="maximo de clientes nesta volta")
    run_cmd.add_argument(
        "--limite-clientes",
        type=int,
        default=None,
        help="ler no maximo N clientes do CRM (util em bases grandes)",
    )
    run_cmd.set_defaults(func=cmd_run)

    lint_cmd = sub.add_parser("lint", help="verifica a voz de um texto (bolhas separadas por ---)")
    lint_cmd.add_argument("--config", required=True)
    lint_cmd.add_argument("--ficheiro", required=True)
    lint_cmd.add_argument("--primeiro-contacto", action="store_true")
    lint_cmd.add_argument("--produto", default=None)
    lint_cmd.set_defaults(func=cmd_lint)

    serve = sub.add_parser("serve", help="sobe a API com o webhook do WhatsApp")
    serve.add_argument("--config", required=True)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except ConfigError as exc:
        print(f"configuracao invalida: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
