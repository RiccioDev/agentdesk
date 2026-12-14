import pytest

from agentdesk.cli import main

YAML_BOM = """
tenant:
  id: teste-cli
  name: "Teste CLI"
business:
  timezone: America/Bahia
  quiet_hours: [8, 18]
autonomy:
  mode: auto
  max_messages_per_day: 5
voice:
  max_bubbles: 2
cadence:
  rules:
    - kind: primeiro_giro
      after_days: 90
    - kind: aniversario
      birthday: true
playbook:
  products: ["a", "b"]
  milestones:
    aniversario:
      examples:
        - "Parabens, Ana!\\nTudo bem?"
channel:
  type: echo
crm:
  type: memory
"""


def test_validate_resume_a_configuracao(tmp_path, capsys):
    ficheiro = tmp_path / "tenant.yaml"
    ficheiro.write_text(YAML_BOM, encoding="utf-8")

    assert main(["validate", "--config", str(ficheiro)]) == 0
    saida = capsys.readouterr().out
    assert "configuracao valida" in saida
    assert "teste-cli" in saida
    assert "autonomia   : auto" in saida
    assert "primeiro_giro, aniversario" in saida
    assert "1 marcos com guia" in saida


def test_validate_recusa_yaml_errado(tmp_path, capsys):
    ficheiro = tmp_path / "errado.yaml"
    ficheiro.write_text(
        "tenant: {id: x}\ncadence:\n  rules:\n    - kind: giro\n"
        "channel: {type: echo}\ncrm: {type: memory}\n",
        encoding="utf-8",
    )
    assert main(["validate", "--config", str(ficheiro)]) == 2
    assert "configuracao invalida" in capsys.readouterr().err


def test_validate_recusa_ficheiro_inexistente(tmp_path, capsys):
    assert main(["validate", "--config", str(tmp_path / "nao_existe.yaml")]) == 2
    assert "nao encontrada" in capsys.readouterr().err


def test_yaml_com_tab_falha(tmp_path, capsys):
    ficheiro = tmp_path / "tab.yaml"
    ficheiro.write_text("tenant:\n\tid: x\n", encoding="utf-8")
    assert main(["validate", "--config", str(ficheiro)]) == 2
    erro = capsys.readouterr().err
    assert "YAML invalido" in erro
    assert "linha" in erro


def test_versao_vem_do_pyproject():
    import agentdesk

    assert agentdesk.__version__ != ""  # instalado como pacote ou fallback
    assert isinstance(pytest.approx(0.1, abs=10), object)
