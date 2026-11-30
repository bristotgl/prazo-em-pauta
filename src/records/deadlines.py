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
