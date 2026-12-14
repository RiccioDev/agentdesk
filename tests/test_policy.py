from datetime import date, datetime
from zoneinfo import ZoneInfo

from agentdesk.config import Business
from agentdesk.models import Contact, Milestone
from agentdesk.policy import Policy, add_business_days, is_business_day

TZ = ZoneInfo("America/Bahia")


def biz(**kwargs) -> Business:
    base = {
        "timezone": "America/Bahia",
        "quiet_hours": (8, 18),
        "business_days_only": True,
        "min_business_days_between": 3,
        "recent_store_contact_days": 60,
        "max_messages_per_month": 4,
        "require_approval": True,
        "thread_active_hours": 24,
    }
    base.update(kwargs)
    return Business(**base)


def contacto(**kwargs) -> Contact:
    base = {"id": "1", "name": "Ana", "phone": "+5571999990001"}
    base.update(kwargs)
    return Contact(**base)


MARCO = Milestone(contact_id="1", kind="giro", due_on=date(2026, 3, 10))


def test_dias_uteis():
    assert is_business_day(date(2026, 3, 10))
    assert not is_business_day(date(2026, 3, 14))
    assert add_business_days(date(2026, 3, 10), 3) == date(2026, 3, 13)
    assert add_business_days(date(2026, 3, 13), 3) == date(2026, 3, 18)


def test_janela_de_atendimento():
    policy = Policy(biz())
    assert policy.window_open(datetime(2026, 3, 10, 9, 0, tzinfo=TZ))
    assert not policy.window_open(datetime(2026, 3, 10, 7, 59, tzinfo=TZ))
    assert not policy.window_open(datetime(2026, 3, 10, 18, 0, tzinfo=TZ))
    assert not policy.window_open(datetime(2026, 3, 14, 10, 0, tzinfo=TZ))  # sabado


def test_fora_de_hora_fica_para_o_dia_seguinte():
    policy = Policy(biz())
    decisao = policy.check(
        contact=contacto(), milestone=MARCO, now=datetime(2026, 3, 10, 21, 0, tzinfo=TZ)
    )
    assert not decisao.allowed
    assert decisao.deferred_until == date(2026, 3, 11)


def test_fim_de_semana_fica_para_segunda():
    policy = Policy(biz())
    decisao = policy.check(
        contact=contacto(), milestone=MARCO, now=datetime(2026, 3, 14, 10, 0, tzinfo=TZ)
    )
    assert decisao.deferred_until == date(2026, 3, 16)


def test_cadencia_de_tres_dias_uteis():
    policy = Policy(biz())
    ultimo = datetime(2026, 3, 10, 9, 0, tzinfo=TZ)  # terca
    decisao = policy.check(
        contact=contacto(),
        milestone=MARCO,
        now=datetime(2026, 3, 11, 10, 0, tzinfo=TZ),
        last_contact_at=ultimo,
    )
    assert not decisao.allowed
    assert decisao.deferred_until == date(2026, 3, 13)
    liberado = policy.check(
        contact=contacto(),
        milestone=MARCO,
        now=datetime(2026, 3, 13, 10, 0, tzinfo=TZ),
        last_contact_at=ultimo,
    )
    assert liberado.allowed


def test_conversa_ativa_ignora_a_cadencia():
    policy = Policy(biz())
    decisao = policy.check(
        contact=contacto(),
        milestone=MARCO,
        now=datetime(2026, 3, 11, 10, 0, tzinfo=TZ),
        last_contact_at=datetime(2026, 3, 10, 9, 0, tzinfo=TZ),
        thread_active=True,
    )
    assert decisao.allowed


def test_loja_falou_ha_pouco_bloqueia():
    policy = Policy(biz())
    decisao = policy.check(
        contact=contacto(),
        milestone=MARCO,
        now=datetime(2026, 3, 10, 10, 0, tzinfo=TZ),
        store_contact_at=date(2026, 3, 5),
    )
    assert not decisao.allowed
    assert "loja" in decisao.reason


def test_opt_out_bloqueia_sempre():
    policy = Policy(biz())
    decisao = policy.check(
        contact=contacto(opted_out=True),
        milestone=MARCO,
        now=datetime(2026, 3, 10, 10, 0, tzinfo=TZ),
    )
    assert not decisao.allowed
    assert "opt-out" in decisao.reason


def test_limite_mensal():
    policy = Policy(biz(max_messages_per_month=2))
    decisao = policy.check(
        contact=contacto(),
        milestone=MARCO,
        now=datetime(2026, 3, 10, 10, 0, tzinfo=TZ),
        sent_this_month=2,
    )
    assert not decisao.allowed
    assert "limite" in decisao.reason
