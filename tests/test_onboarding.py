from pathlib import Path

import pytest

from agentdesk.cli import main
from agentdesk.config import ConfigError, load_config
from agentdesk.onboarding import criar_tenant, verificar_prontidao

TENANT_ECHO = """
tenant:
  id: teste-onboard
  name: "Teste Onboard"
business:
  timezone: America/Bahia
autonomy:
  mode: approval
voice:
  max_bubbles: 2
cadence:
  rules:
    - kind: pos_venda
      after_days: 30
playbook:
  products: ["a"]
channel:
  type: echo
crm:
  type: memory
"""


def test_criar_tenant_gera_ficheiro_valido(tmp_path: Path):
    saida = criar_tenant(
        tenant_id="clinica-treino",
        nome="Clinica Treino",
        fuso="America/Sao_Paulo",
        destino=tmp_path / "clinica-treino.yaml",
    )
    assert saida.exists()
    config = load_config(saida)
    assert config.tenant_id == "clinica-treino"
    assert config.tenant_name == "Clinica Treino"
    assert config.business.timezone == "America/Sao_Paulo"
    assert config.autonomy.mode == "approval"  # tenant novo comeca sempre a aprovar
    texto = saida.read_text(encoding="utf-8")
    assert "{{" not in texto  # placeholders todos substituidos
    assert "agentdesk new-tenant" in texto


def test_criar_tenant_recusa_id_invalido(tmp_path: Path):
    with pytest.raises(ConfigError, match="tenant.id invalido"):
        criar_tenant(tenant_id="Clinica Sorriso!", nome="X", destino=tmp_path / "x.yaml")


def test_criar_tenant_nao_substitui_sem_forcar(tmp_path: Path):
    destino = tmp_path / "a.yaml"
    criar_tenant(tenant_id="a", nome="A", destino=destino)
    with pytest.raises(ConfigError, match="ja existe"):
        criar_tenant(tenant_id="a", nome="A", destino=destino)
    criar_tenant(tenant_id="a", nome="A Novo", destino=destino, forcar=True)
    assert load_config(destino).tenant_name == "A Novo"


def test_onboard_aprovado_quando_nao_falta_nada(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ficheiro = tmp_path / "tenant.yaml"
    ficheiro.write_text(TENANT_ECHO, encoding="utf-8")

    checks = verificar_prontidao(ficheiro)
    por_nome = {c.nome: c for c in checks}
    assert por_nome["configuracao"].status == "ok"
    assert por_nome["crm"].status == "ok"
    assert por_nome["canal"].status == "ok"
    assert por_nome["estado"].status == "ok"
    assert por_nome["llm"].status == "aviso"  # sem chave: nao impede
    assert not [c for c in checks if c.status == "falta"]


def test_onboard_falha_com_whatsapp_sem_segredos(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("WHATSAPP_PHONE_NUMBER_ID", raising=False)
    monkeypatch.delenv("WHATSAPP_TOKEN", raising=False)
    ficheiro = tmp_path / "tenant.yaml"
    ficheiro.write_text(
        TENANT_ECHO.replace(
            "type: echo",
            "type: whatsapp_cloud\n"
            "  phone_number_id: ${WHATSAPP_PHONE_NUMBER_ID}\n"
            "  token: ${WHATSAPP_TOKEN}",
        ),
        encoding="utf-8",
    )
    checks = verificar_prontidao(ficheiro)
    canal = next(c for c in checks if c.nome == "canal")
    assert canal.status == "falta"


def test_onboard_falha_com_configuracao_invalida(tmp_path: Path):
    ficheiro = tmp_path / "mau.yaml"
    ficheiro.write_text("tenant: {id: x}\n", encoding="utf-8")
    checks = verificar_prontidao(ficheiro)
    assert len(checks) == 1
    assert checks[0].status == "falta"
    assert "cadence" in checks[0].detalhe


def test_cli_onboard_devolve_zero_quando_pronto(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    ficheiro = tmp_path / "tenant.yaml"
    ficheiro.write_text(TENANT_ECHO, encoding="utf-8")

    assert main(["onboard", "--config", str(ficheiro)]) == 0
    saida = capsys.readouterr().out
    assert "Pronto para ligar." in saida
    assert "[ok   ] crm" in saida


def test_cli_new_tenant_e_onboard(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    saida = tmp_path / "novo.yaml"
    codigo = main(
        [
            "new-tenant",
            "--id",
            "clinica-x",
            "--nome",
            "Clinica X",
            "--out",
            str(saida),
        ]
    )
    assert codigo == 0
    assert "tenant criado" in capsys.readouterr().out
    assert load_config(saida).tenant_id == "clinica-x"

    # o tenant novo usa odoo/whatsapp: sem credenciais tem de falhar
    codigo = main(["onboard", "--config", str(saida)])
    assert codigo == 1
    assert "NAO esta pronto" in capsys.readouterr().out
