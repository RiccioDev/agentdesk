import pytest

from agentdesk.config import ConfigError, load_config, parse_config


def base() -> dict:
    return {
        "tenant": {"id": "teste", "name": "Loja Teste"},
        "business": {"timezone": "America/Bahia", "quiet_hours": [8, 18]},
        "voice": {"max_bubbles": 2},
        "cadence": {"rules": [{"kind": "giro", "after_days": 90}]},
        "channel": {"type": "echo"},
        "crm": {"type": "memory"},
    }


def test_config_minima_funciona():
    config = parse_config(base())
    assert config.tenant_id == "teste"
    assert config.business.quiet_hours == (8, 18)
    assert config.rules[0].kind == "giro"
    assert config.business.require_approval is True


def test_tenant_id_obrigatorio():
    dados = base()
    dados["tenant"] = {}
    with pytest.raises(ConfigError):
        parse_config(dados)


def test_regras_duplicadas_falham():
    dados = base()
    dados["cadence"]["rules"] = [{"kind": "giro", "after_days": 90}] * 2
    with pytest.raises(ConfigError, match="duplicadas"):
        parse_config(dados)


def test_regra_sem_origem_de_data_falha():
    dados = base()
    dados["cadence"]["rules"] = [{"kind": "giro"}]
    with pytest.raises(ConfigError, match="origem"):
        parse_config(dados)


def test_horario_invalido_falha():
    dados = base()
    dados["business"]["quiet_hours"] = [18, 8]
    with pytest.raises(ConfigError, match="quiet_hours"):
        parse_config(dados)


def test_variaveis_de_ambiente_sao_expandidas(tmp_path, monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "segredo-123")
    ficheiro = tmp_path / "tenant.yaml"
    ficheiro.write_text(
        "\n".join(
            [
                "tenant: {id: teste}",
                "cadence:",
                "  rules:",
                "    - {kind: giro, after_days: 90}",
                "channel:",
                "  type: whatsapp_cloud",
                "  token: ${WHATSAPP_TOKEN}",
                "crm: {type: memory}",
            ]
        ),
        encoding="utf-8",
    )
    config = load_config(ficheiro)
    assert config.channel.options["token"] == "segredo-123"


def test_ficheiro_inexistente():
    with pytest.raises(ConfigError, match="nao encontrada"):
        load_config("nao_existe.yaml")
