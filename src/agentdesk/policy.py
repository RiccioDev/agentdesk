"""Politica: as travas entre 'o marco venceu' e 'a mensagem sai'.

Cada trava devolve um motivo legivel. Sem isto, um agente de mensagens e uma
metralhadora; com isto, e um assistente que respeita o cliente e a equipa.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from .config import Business
from .models import Contact, Decision, Milestone


def is_business_day(day: date) -> bool:
    return day.weekday() < 5


def next_business_day(day: date) -> date:
    while not is_business_day(day):
        day += timedelta(days=1)
    return day


def add_business_days(start: date, days: int) -> date:
    """Terca + 3 dias uteis = sexta. Sabado e domingo nao contam."""
    current = start
    added = 0
    while added < days:
        current += timedelta(days=1)
        if is_business_day(current):
            added += 1
    return current


def local_time(now: datetime, tz: str) -> datetime:
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return now.astimezone(ZoneInfo(tz))


class Policy:
    """Decide se uma mensagem pode sair agora, para este cliente."""

    def __init__(self, business: Business) -> None:
        self.business = business

    def window_open(self, now: datetime) -> bool:
        local = local_time(now, self.business.timezone)
        if self.business.business_days_only and not is_business_day(local.date()):
            return False
        start, end = self.business.quiet_hours
        return start <= local.hour < end

    def next_opening(self, now: datetime) -> date:
        """Primeiro dia em que a janela volta a abrir."""
        local = local_time(now, self.business.timezone)
        start, end = self.business.quiet_hours
        day = local.date()
        if self.business.business_days_only and not is_business_day(day):
            return next_business_day(day)
        if local.hour < end:
            return day
        day += timedelta(days=1)
        return next_business_day(day) if self.business.business_days_only else day

    def check(
        self,
        *,
        contact: Contact,
        milestone: Milestone | None = None,
        now: datetime,
        last_contact_at: datetime | None = None,
        thread_active: bool = False,
        store_contact_at: date | None = None,
        sent_this_month: int = 0,
    ) -> Decision:
        b = self.business
        hoje = local_time(now, b.timezone).date()

        if contact.opted_out:
            return Decision(False, "cliente pediu para sair (opt-out)")

        if store_contact_at is not None:
            dias = (hoje - store_contact_at).days
            if dias < b.recent_store_contact_days:
                return Decision(
                    False,
                    f"pos-venda feito pela loja ha {dias} dias "
                    f"(janela de {b.recent_store_contact_days})",
                )

        if sent_this_month >= b.max_messages_per_month:
            return Decision(False, f"limite de {b.max_messages_per_month} mensagens no mes")

        # Conversa quente responde-se hoje; a cadencia e para quem esta calado.
        if last_contact_at is not None and not thread_active:
            earliest = add_business_days(last_contact_at.date(), b.min_business_days_between)
            if hoje < earliest:
                return Decision(
                    False,
                    f"cadencia de {b.min_business_days_between} dias uteis",
                    deferred_until=earliest,
                )

        if not self.window_open(now):
            return Decision(
                False,
                "fora do horario de atendimento",
                deferred_until=self.next_opening(now),
            )

        return Decision(True, "ok")
