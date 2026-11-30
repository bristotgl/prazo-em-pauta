from django import template

from ..deadlines import DeadlineState
from ..models import Record

register = template.Library()

STATUS_STYLES = {
    Record.Status.AWAITING_RESPONSE: ("◷", "bg-primary-subtle text-primary-emphasis"),
    Record.Status.RESPONDED: ("🗨︎", "record-status-responded"),
    Record.Status.COMPLETED: ("✓", "bg-success-subtle text-success-emphasis"),
    Record.Status.CLOSED_WITHOUT_RESPONSE: ("🗃︎", "bg-secondary-subtle text-secondary-emphasis"),
    Record.Status.CANCELED: ("⊘", "bg-secondary-subtle text-secondary-emphasis"),
}

DEADLINE_STYLES = {
    DeadlineState.UNSET: "bg-secondary-subtle text-secondary-emphasis",
    DeadlineState.OVERDUE: "bg-danger-subtle text-danger-emphasis",
    DeadlineState.DUE_TODAY: "bg-warning-subtle text-warning-emphasis",
    DeadlineState.UPCOMING: "bg-warning-subtle text-warning-emphasis",
    DeadlineState.FUTURE: "bg-secondary-subtle text-secondary-emphasis",
}


@register.filter
def deadline_style(state):
    return DEADLINE_STYLES[state]


@register.inclusion_tag("records/indicator.html")
def record_status(record):
    icon, style = STATUS_STYLES[record.status]
    return {"label": record.get_status_display(), "icon": icon, "style": style}


@register.inclusion_tag("records/indicator.html")
def record_deadline(record, today):
    state = record.deadline_state
    if state is None:
        return {}

    if state == DeadlineState.UNSET:
        label = "Prazo a definir"
    elif state == DeadlineState.DUE_TODAY:
        label = "Vence hoje"
    else:
        days = abs((record.due_on - today).days)
        if state == DeadlineState.OVERDUE:
            label = "Vencido há 1 dia" if days == 1 else f"Vencido há {days} dias"
        else:
            label = "Falta 1 dia" if days == 1 else f"Faltam {days} dias"
    return {"label": label, "style": deadline_style(state)}
