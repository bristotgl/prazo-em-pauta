from django import template

from ..deadlines import DeadlineState, deadline_label
from ..models import Record

register = template.Library()

STATUS_STYLES = {
    Record.Status.AWAITING_RESPONSE: ("◷", "indicator-waiting"),
    Record.Status.RESPONDED: ("🗨︎", "indicator-responded"),
    Record.Status.COMPLETED: ("✓", "indicator-completed"),
    Record.Status.CLOSED_WITHOUT_RESPONSE: ("🗃︎", "indicator-neutral"),
    Record.Status.CANCELED: ("⊘", "indicator-neutral"),
}

DEADLINE_STYLES = {
    DeadlineState.UNSET: "indicator-neutral",
    DeadlineState.OVERDUE: "indicator-overdue",
    DeadlineState.DUE_TODAY: "indicator-warning",
    DeadlineState.UPCOMING: "indicator-warning",
    DeadlineState.FUTURE: "indicator-neutral",
}


@register.filter
def deadline_style(state):
    return DEADLINE_STYLES[state]


@register.inclusion_tag("components/indicator.html")
def record_status(record):
    icon, style = STATUS_STYLES[record.status]
    return {"label": record.get_status_display(), "icon": icon, "style": style}


@register.inclusion_tag("components/indicator.html")
def record_deadline(record, today):
    if record.deadline_state is None:
        return {}
    return {"label": deadline_label(record, today), "style": deadline_style(record.deadline_state)}
