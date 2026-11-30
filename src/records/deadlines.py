from datetime import timedelta
from enum import StrEnum

from django.db.models import Case, CharField, Q, Value, When

from .models import Record

UPCOMING_DAYS = 7


class DeadlineState(StrEnum):
    UNSET = "unset"
    OVERDUE = "overdue"
    DUE_TODAY = "due_today"
    UPCOMING = "upcoming"
    FUTURE = "future"


OVERVIEW_DEADLINE_CHOICES = (
    (DeadlineState.OVERDUE, "Vencidos"),
    (DeadlineState.DUE_TODAY, "Vencem hoje"),
    (DeadlineState.UPCOMING, f"Próximos {UPCOMING_DAYS} dias"),
    (DeadlineState.UNSET, "Prazo a definir"),
)


def deadline_label(record, today):
    state = record.deadline_state
    if state is None:
        return ""
    if state == DeadlineState.UNSET:
        return "Prazo a definir"
    if state == DeadlineState.DUE_TODAY:
        return "Vence hoje"

    days = abs((record.due_on - today).days)
    if state == DeadlineState.OVERDUE:
        return "Vencido há 1 dia" if days == 1 else f"Vencido há {days} dias"
    return "Falta 1 dia" if days == 1 else f"Faltam {days} dias"


def with_deadline_state(records, *, today):
    return records.annotate(
        deadline_state=Case(
            When(~Q(status=Record.Status.AWAITING_RESPONSE), then=Value(None)),
            When(due_on__isnull=True, then=Value(DeadlineState.UNSET)),
            When(due_on__lt=today, then=Value(DeadlineState.OVERDUE)),
            When(due_on=today, then=Value(DeadlineState.DUE_TODAY)),
            When(
                due_on__lte=today + timedelta(days=UPCOMING_DAYS),
                then=Value(DeadlineState.UPCOMING),
            ),
            default=Value(DeadlineState.FUTURE),
            output_field=CharField(),
        )
    )
