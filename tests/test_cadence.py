from datetime import date

from agentdesk.cadence import add_years, birthday_due, milestones_for, next_occurrence
from agentdesk.config import Rule
from agentdesk.models import Contact, Purchase

HOJE = date(2026, 3, 10)


def test_add_years_trata_29_de_fevereiro():
    assert add_years(date(2024, 2, 29), 1) == date(2025, 2, 28)
    assert add_years(date(2024, 3, 1), 2) == date(2026, 3, 1)


def test_next_occurrence_rola_para_o_ano_seguinte():
    assert next_occurrence(3, 10, HOJE) == date(2026, 3, 10)
    assert next_occurrence(1, 5, HOJE) == date(2027, 1, 5)


def test_birthday_sem_data_devolve_none():
    assert birthday_due(None, HOJE) is None


def test_marco_de_giro_so_aparece_na_janela():
    regra = Rule(kind="giro", after_days=90, grace_days=30)
    contacto = Contact(id="1", name="Ana", phone="+55")
    compra = Purchase(contact_id="1", sold_on=date(2026, 1, 1))

    # vence a 1 de abril; a 10 de marco ainda nao entrou
    assert milestones_for(contacto, [compra], (regra,), HOJE) == []
    # no dia certo entra
    no_dia = milestones_for(contacto, [compra], (regra,), date(2026, 4, 1))
    assert [m.kind for m in no_dia] == ["giro"]
    # 30 dias depois ainda vale; 31 ja se perdeu
    assert milestones_for(contacto, [compra], (regra,), date(2026, 5, 1))
    assert milestones_for(contacto, [compra], (regra,), date(2026, 5, 2)) == []


def test_aniversario_sem_data_pede_a_data():
    regra = Rule(
        kind="aniversario",
        birthday=True,
        grace_days=1,
        missing_kind="pedir_aniversario",
        missing_after_days=30,
    )
    contacto = Contact(id="1", name="Ana", phone="+55")
    compra = Purchase(contact_id="1", sold_on=date(2026, 2, 1))

    marcos = milestones_for(contacto, [compra], (regra,), HOJE)
    assert [m.kind for m in marcos] == ["pedir_aniversario"]
    assert marcos[0].due_on == date(2026, 3, 3)


def test_aniversario_aparece_no_dia():
    regra = Rule(kind="aniversario", birthday=True, grace_days=1)
    contacto = Contact(id="1", name="Ana", phone="+55", birthday=date(1990, 3, 10))
    marcos = milestones_for(contacto, [], (regra,), HOJE)
    assert len(marcos) == 1
    assert marcos[0].due_on == HOJE


def test_marcos_antes_do_primeiro_contacto_ficam_de_fora():
    giro = Rule(kind="giro", after_days=90)
    primeiro = Rule(
        kind="primeiro_contato", after_days=0, grace_days=90, requires_first_contact=False
    )
    contacto = Contact(id="1", name="Ana", phone="+55")
    compra = Purchase(contact_id="1", sold_on=date(2026, 1, 1))

    marcos = milestones_for(contacto, [compra], (giro, primeiro), HOJE, first_contact_done=False)
    assert [m.kind for m in marcos] == ["primeiro_contato"]
