import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from agentdesk.config import load_config
from agentdesk.crm.json_crm import JsonCRM
from agentdesk.engine import Engine
from agentdesk.factory import build_channel, build_crm, build_llm
from agentdesk.onboarding import criar_sandbox
from agentdesk.store import InMemoryStore

# Data fixa: o sandbox e os testes nao dependem do relogio real
# (nem da hora do dia, nem de ser fim de semana).
HOJE = date(2026, 6, 10)  # quarta-feira
AGORA = datetime(2026, 6, 10, 12, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))


def test_sandbox_cria_ficheiros_e_configuracao_valida(tmp_path: Path):
    caminho = criar_sandbox(tmp_path / "sandbox", hoje=HOJE)
    assert caminho.exists()
    assert (caminho.parent / "clientes.json").exists()
    config = load_config(caminho)
    assert config.tenant_id == "sandbox"
    assert config.crm.type == "json"
    assert config.channel.type == "echo"


def test_sandbox_tem_casos_para_todos_os_lados(tmp_path: Path):
    caminho = criar_sandbox(tmp_path / "sandbox", hoje=HOJE)
    config = load_config(caminho)
    motor = Engine(
        config,
        crm=build_crm(config),
        channel=build_channel(config),
        llm=build_llm(config),
        store=InMemoryStore(),
        clock=lambda: AGORA,
    )
    plano = motor.plan()
    liberados = [i for i in plano if i.decision.allowed]
    bloqueados = [i for i in plano if not i.decision.allowed]

    assert len(liberados) >= 3
    assert any("opt-out" in i.decision.reason for i in bloqueados)
    assert any("loja" in i.decision.reason for i in bloqueados)


def test_sandbox_permite_o_fluxo_completo(tmp_path: Path):
    caminho = criar_sandbox(tmp_path / "sandbox", hoje=HOJE)
    config = load_config(caminho)
    loja = InMemoryStore()
    motor = Engine(
        config,
        crm=build_crm(config),
        channel=build_channel(config),
        llm=build_llm(config),
        store=loja,
        clock=lambda: AGORA,
    )
    item = next(i for i in motor.plan() if i.decision.allowed)
    draft = motor.draft(item)
    assert draft.notes == []  # o linter aprovou
    motor.approve(draft.id)
    assert motor.send(draft.id).ok
    assert (caminho.parent / "clientes.notas.md").exists()


def test_json_crm_grava_opt_out_no_ficheiro(tmp_path: Path):
    dados = {
        "contacts": [{"id": "1", "name": "Ana", "phone": "+5571999990001"}],
        "purchases": [{"contact_id": "1", "sold_on": "2026-01-01"}],
    }
    ficheiro = tmp_path / "clientes.json"
    ficheiro.write_text(json.dumps(dados), encoding="utf-8")

    crm = JsonCRM(ficheiro)
    assert not crm.get_contact("1").opted_out
    crm.mark_opt_out("1")
    assert crm.get_contact("1").opted_out

    relido = JsonCRM(ficheiro)
    assert relido.get_contact("1").opted_out  # ficou gravado
    assert "opt-out" in (tmp_path / "clientes.notas.md").read_text(encoding="utf-8")


def test_json_crm_contacto_desconhecido(tmp_path: Path):
    import pytest

    from agentdesk.crm.base import CRMError

    ficheiro = tmp_path / "clientes.json"
    ficheiro.write_text('{"contacts": [], "purchases": []}', encoding="utf-8")
    with pytest.raises(CRMError, match="nao existe"):
        JsonCRM(ficheiro).get_contact("9")
