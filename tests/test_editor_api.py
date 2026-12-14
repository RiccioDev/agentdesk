from pathlib import Path

import pytest
import yaml

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from agentdesk.api.app import create_app  # noqa: E402
from agentdesk.config import load_tenant, overrides_path_for  # noqa: E402
from agentdesk.factory import build_engine  # noqa: E402

CONFIG = """
tenant:
  id: aula
  name: "Loja Aula"
business:
  timezone: America/Bahia
  quiet_hours: [8, 18]
autonomy:
  mode: approval
  max_messages_per_day: 10
voice:
  max_bubbles: 2
cadence:
  rules:
    - kind: primeiro_giro
      after_days: 90
    - kind: aniversario
      birthday: true
playbook:
  company: "Loja Aula"
  products: ["a"]
channel:
  type: echo
crm:
  type: memory
"""


@pytest.fixture()
def tenant(tmp_path: Path) -> Path:
    caminho = tmp_path / "tenant.yaml"
    caminho.write_text(CONFIG, encoding="utf-8")
    return caminho


def cliente(caminho: Path, token: str = "") -> TestClient:
    engine = build_engine(load_tenant(caminho))
    app = create_app(engine, editor_config_path=str(caminho), editor_token=token)
    return TestClient(app)


def test_pagina_do_editor_abre(tenant):
    with cliente(tenant) as c:
        resposta = c.get("/api/")
        assert resposta.status_code == 200
        assert "Configuração do agente" in resposta.text
        assert "Gravar alterações" in resposta.text


def test_lista_de_campos_traz_valores_e_metadados(tenant):
    with cliente(tenant) as c:
        dados = c.get("/api/config").json()
    caminhos = {f["path"]: f for f in dados["fields"]}
    assert caminhos["business.quiet_hours"]["value"] == [8, 18]
    assert caminhos["autonomy.mode"]["choices"] == ["approval", "auto"]
    assert caminhos["business.quiet_hours"]["kind"] == "time_range"
    assert "playbook.milestones.aniversario.examples" in caminhos
    assert dados["summary"]["tenant"] == "aula"
    assert dados["changed"] == []


def test_gravar_escreve_overrides_sem_tocar_na_base(tenant):
    original = tenant.read_text(encoding="utf-8")
    with cliente(tenant) as c:
        resposta = c.put(
            "/api/config",
            json={"edits": {"business.quiet_hours": [9, 19], "autonomy.mode": "auto"}},
        )
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["ok"] is True
    assert corpo["summary"]["quiet_hours"] == [9, 19]
    assert corpo["summary"]["mode"] == "auto"

    assert tenant.read_text(encoding="utf-8") == original  # base intacta
    guardado = yaml.safe_load(overrides_path_for(tenant).read_text(encoding="utf-8"))
    assert guardado["business"]["quiet_hours"] == [9, 19]
    assert guardado["autonomy"]["mode"] == "auto"

    config = load_tenant(tenant)
    assert config.business.quiet_hours == (9, 19)


def test_gravar_recusa_campo_nao_editavel(tenant):
    with cliente(tenant) as c:
        resposta = c.put("/api/config", json={"edits": {"crm.url": "http://x"}})
    assert resposta.status_code == 400
    assert "nao editavel" in resposta.json()["detail"]


def test_gravar_recusa_valor_invalido(tenant):
    with cliente(tenant) as c:
        resposta = c.put("/api/config", json={"edits": {"business.quiet_hours": [19, 9]}})
    assert resposta.status_code == 400
    assert "inicio" in resposta.json()["detail"]
    assert not overrides_path_for(tenant).exists()


def test_edicoes_sucessivas_acumulam(tenant):
    with cliente(tenant) as c:
        c.put("/api/config", json={"edits": {"business.quiet_hours": [9, 19]}})
        c.put("/api/config", json={"edits": {"playbook.company": "Loja Aula Centro"}})
        dados = c.get("/api/config").json()
    guardado = yaml.safe_load(overrides_path_for(tenant).read_text(encoding="utf-8"))
    assert guardado["business"]["quiet_hours"] == [9, 19]
    assert guardado["playbook"]["company"] == "Loja Aula Centro"
    assert len(dados["changed"]) == 2


def test_desfazer_volta_a_configuracao_base(tenant):
    with cliente(tenant) as c:
        c.put("/api/config", json={"edits": {"autonomy.mode": "auto"}})
        assert overrides_path_for(tenant).exists()
        resposta = c.post("/api/config/reset")
        assert resposta.status_code == 200
        assert resposta.json()["removido"] is True
        assert resposta.json()["summary"]["mode"] == "approval"
    assert not overrides_path_for(tenant).exists()


def test_preview_conta_o_que_seria_escrito(tenant):
    with cliente(tenant) as c:
        dados = c.post("/api/preview").json()
    assert dados["ok"] is True
    assert dados["error"] is None
    assert dados["due"] >= 0
    assert isinstance(dados["by_kind"], dict)


def test_token_protege_o_editor(tenant):
    with cliente(tenant, token="segredo") as c:
        assert c.get("/api/config").status_code == 401
        assert c.get("/api/config", headers={"X-Editor-Token": "errado"}).status_code == 401
        assert c.get("/api/config", headers={"X-Editor-Token": "segredo"}).status_code == 200
