"""Calculo da cadencia: que marcos venceram para cada cliente.

Regra central: a data de venda manda. Nada e inventado a partir de hoje.
"""

from __future__ import annotations

from datetime import date, timedelta

from .config import Rule
from .models import Contact, Milestone, Purchase


def add_years(base: date, years: int) -> date:
    """Soma anos a uma data. 29 de fevereiro cai em 28 nos anos nao bissextos."""
    try:
        return base.replace(year=base.year + years)
    except ValueError:
        return base.replace(year=base.year + years, day=28)


def next_occurrence(month: int, day: int, today: date) -> date | None:
    """Proxima vez que o dia/mes acontece, a partir de hoje inclusive."""
    for year in (today.year, today.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if candidate >= today:
            return candidate
    return None


def birthday_due(birthday: date | None, today: date) -> date | None:
    if birthday is None:
        return None
    return next_occurrence(birthday.month, birthday.day, today)


def in_window(due: date, today: date, *, grace_days: int, lead_days: int) -> bool:
    """O marco interessa agora?

    `grace_days` e a tolerancia para tras (marco que venceu mas ainda vale),
    `lead_days` a antecedencia com que passa a aparecer no plano.
    """
    delta = (due - today).days
    return -grace_days <= delta <= lead_days


def milestones_for(
    contact: Contact,
    purchases: list[Purchase],
    rules: tuple[Rule, ...],
    today: date,
    *,
    first_contact_done: bool = True,
) -> list[Milestone]:
    """Todos os marcos em janela para um cliente, ordenados por data."""
    found: dict[str, Milestone] = {}

    for rule in rules:
        if rule.birthday:
            due = birthday_due(contact.birthday, today)
            kind = rule.kind
            grace = rule.grace_days
            if due is None:
                # Sem data de aniversario: o proximo contacto serve para a pedir.
                if not (rule.missing_kind and first_contact_done and purchases):
                    continue
                base = min(p.sold_on for p in purchases)
                due = base + timedelta(days=rule.missing_after_days)
                kind = rule.missing_kind
                grace = rule.missing_grace_days
            if in_window(due, today, grace_days=grace, lead_days=rule.lead_days):
                found[f"{contact.id}:{kind}:{due.isoformat()}"] = Milestone(
                    contact.id, kind, due, rule.label
                )
            continue

        if rule.on_month_day is not None:
            month, day = rule.on_month_day
            due = next_occurrence(month, day, today)
            if due and in_window(due, today, grace_days=rule.grace_days, lead_days=rule.lead_days):
                found[f"{contact.id}:{rule.kind}:{due.isoformat()}"] = Milestone(
                    contact.id, rule.kind, due, rule.label
                )
            continue

        for purchase in purchases:
            if not first_contact_done and rule.requires_first_contact:
                continue
            if rule.after_days is not None:
                due = purchase.sold_on + timedelta(days=rule.after_days)
            elif rule.after_years is not None:
                due = add_years(purchase.sold_on, rule.after_years)
            else:  # pragma: no cover - Rule ja valida isto
                continue
            if in_window(due, today, grace_days=rule.grace_days, lead_days=rule.lead_days):
                milestone = Milestone(contact.id, rule.kind, due, rule.label)
                found[milestone.key] = milestone

    return sorted(found.values(), key=lambda m: (m.due_on, m.kind))
