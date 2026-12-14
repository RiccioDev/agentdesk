from pathlib import Path

import pytest
import yaml

from agentdesk.config import ConfigError, load_config, load_tenant, overrides_path_for
from agentdesk.editable import (
    EditError,
    allowed_paths,
    changed_paths,
    edits_to_nested,
    merge_overrides,
)

BASE = yaml.safe_load(
    """
tenant:
  id: aula
  name: "Loja Aula"
business:
  timezone: America/Bahia
  quiet_hours: [8, 18]
  min_business_days_between: 3
autonomy:
  mode: approval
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
)


def test_campos_permitidos_incluem_os_marcos_reais():
    caminhos = allowed_paths(BASE)
    assert "business.quiet_hours" in caminhos
    assert "autonomy.mode" in caminhos
    assert "playbook.milestones.primeiro_giro.examples" in caminhos
    assert "playbook.milestones.aniversario.guide" in caminhos
    # marcos tecnicos ficam de fora
    assert "crm.type" not in caminhos
    assert "channel.type" not in caminhos
    assert "cadence.rules" not in caminhos


def test_campo_fora_da_lista_e_recusado():
    with pytest.raises(EditError, match="nao editavel"):
        edits_to_nested({"crm.url": "http://outro"}, BASE)


def test_horario_invertido_e_recusado():
    with pytest.raises(EditError, match="inicio"):
        edits_to_nested({"business.quiet_hours": [18, 8]}, BASE)


def test_numero_fora_dos_limites_e_recusado():
    with pytest.raises(EditError, match="maximo"):
        edits_to_nested({"business.min_business_days_between": 99}, BASE)


def test_escolha_invalida_e_recusada():
    with pytest.raises(EditError, match="autonomy.mode"):
        edits_to_nested({"autonomy.mode": "automatico"}, BASE)


def test_texto_em_lista_e_convertido():
    ninho = edits_to_nested({"playbook.donts": "nao falar de preco\nnao prometer prazo"}, BASE)
    assert ninho["playbook"]["donts"] == ["nao falar de preco", "nao prometer prazo"]


def test_merge_profundo_nao_apaga_o_resto():
    overrides = {"business": {"quiet_hours": [9, 18]}}
    juntos = merge_overrides(BASE, overrides)
    assert juntos["business"]["quiet_hours"] == [9, 18]
    assert juntos["business"]["timezone"] == "America/Bahia"
    assert BASE["business"]["quiet_hours"] == [8, 18]  # a base nao foi tocada


def test_alteracoes_relatadas():
    overrides = {"business": {"quiet_hours": [9, 18]}, "autonomy": {"mode": "auto"}}
    mudadas = changed_paths(BASE, overrides)
    caminhos = {m["path"] for m in mudadas}
    assert caminhos == {"business.quiet_hours", "autonomy.mode"}
    horario = next(m for m in mudadas if m["path"] == "business.quiet_hours")
    assert horario["from"] == [8, 18]
    assert horario["to"] == [9, 18]


def test_load_tenant_aplica_o_ficheiro_do_cliente(tmp_path: Path):
    base = tmp_path / "tenant.yaml"
    base.write_text(yaml.safe_dump(BASE, allow_unicode=True), encoding="utf-8")

    original = load_tenant(base)
    assert original.business.quiet_hours == (8, 18)
    assert original.autonomy.mode == "approval"

    overrides_path_for(base).write_text(
        yaml.safe_dump(
            {"business": {"quiet_hours": [9, 19]}, "autonomy": {"mode": "auto"}},
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    editado = load_tenant(base)
    assert editado.business.quiet_hours == (9, 19)
    assert editado.autonomy.mode == "auto"
    # a base continua igual, e load_config ignora o ficheiro do cliente
    assert load_config(base).business.quiet_hours == (8, 18)
    assert yaml.safe_load(base.read_text(encoding="utf-8"))["business"]["quiet_hours"] == [8, 18]


def test_overrides_invalidos_falham_com_mensagem(tmp_path: Path):
    base = tmp_path / "tenant.yaml"
    base.write_text(yaml.safe_dump(BASE, allow_unicode=True), encoding="utf-8")
    overrides_path_for(base).write_text(
        yaml.safe_dump({"business": {"quiet_hours": [19, 9]}}), encoding="utf-8"
    )
    with pytest.raises(ConfigError, match="quiet_hours"):
        load_tenant(base)
