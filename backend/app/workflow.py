"""RF03 e RF04. Instantes UTC fornecidos pelo servidor."""
from typing import Literal

Sla = Literal["pending", "overdue", "met", "late"]

# Origem, destino e marco. Transferências conservam o estado corrente.
TRANSITIONS = {
    "create": (None, "open", None),
    "triage": ("open", "triaged", None),
    "assign": ("triaged", "assigned", None),
    "start": ("assigned", "in_progress", "started_at"),
    "resolve": ("in_progress", "resolved", "resolved_at"),
    "close": ("resolved", "closed", "closed_at"),
}


def evaluate(due, milestone, now):
    delta = (milestone or now) - due
    delay = max(0, int(delta.total_seconds()))
    if milestone is None:
        return ("overdue" if now > due else "pending"), delay
    return ("late" if milestone > due else "met"), delay
