from django.db.models import Case, Count, F, IntegerField, Q, Value, When

from .deadlines import OVERVIEW_DEADLINE_CHOICES, with_deadline_state
from .models import Record

ACTIVE_STATUSES = (Record.Status.AWAITING_RESPONSE, Record.Status.RESPONDED)
CLOSED_STATUSES = (
    Record.Status.COMPLETED,
    Record.Status.CLOSED_WITHOUT_RESPONSE,
    Record.Status.CANCELED,
)


def record_overview(records, *, today):
    deadline_counts = {
        state.value: Count("pk", filter=Q(deadline_state=state))
        for state, _ in OVERVIEW_DEADLINE_CHOICES
    }
    counts = with_deadline_state(records, today=today).aggregate(
        ongoing=Count("pk", filter=Q(status__in=ACTIVE_STATUSES)),
        **deadline_counts,
    )
    return {
        "ongoing": counts["ongoing"],
        "deadlines": [(state, label, counts[state]) for state, label in OVERVIEW_DEADLINE_CHOICES],
    }


def query_records(records, filters, *, today, member_id):
    records = with_deadline_state(records.select_related("responsible__user"), today=today)

    search = filters.get("search")
    if search:
        records = records.filter(
            Q(document_number__icontains=search) | Q(procedure_number__icontains=search)
        )
    if recipient := filters.get("recipient"):
        records = records.filter(recipient=recipient)
    responsible = filters.get("responsible")
    if responsible == "mine":
        records = records.filter(responsible_id=member_id)
    elif responsible == "unassigned":
        records = records.filter(responsible__isnull=True)
    elif responsible:
        records = records.filter(responsible_id=int(responsible))
    if deadline := filters.get("deadline"):
        records = records.filter(deadline_state=deadline)

    status = filters.get("status") or "active"
    if status == "active":
        records = records.filter(status__in=ACTIVE_STATUSES)
    elif status == "closed":
        records = records.filter(status__in=CLOSED_STATUSES)
    elif status != "all":
        records = records.filter(status=status)

    return order_records(records, filters.get("order"))


def order_records(records, order):
    if order == "due_on":
        return records.order_by(F("due_on").asc(nulls_last=True), "-created_at", "pk")
    if order == "newest_sent":
        return records.order_by("-sent_on", "-created_at", "pk")
    if order == "oldest_sent":
        return records.order_by("sent_on", "created_at", "pk")

    return records.alias(
        attention_order=Case(
            When(status=Record.Status.AWAITING_RESPONSE, due_on__isnull=False, then=Value(0)),
            When(status=Record.Status.AWAITING_RESPONSE, then=Value(1)),
            When(status=Record.Status.RESPONDED, then=Value(2)),
            default=Value(3),
            output_field=IntegerField(),
        )
    ).order_by("attention_order", F("due_on").asc(nulls_last=True), "-created_at", "pk")
