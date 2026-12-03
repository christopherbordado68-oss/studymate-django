"""When an assignment closes. Shared by the API views, notification emails
and the due-date reminder command."""
from datetime import datetime, timedelta

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime


def assignment_deadline(a):
    """The moment an assignment closes, or None if it has no due date.
    New due dates are ISO date-times; older ones may be a bare date,
    which counts as due at the end of that day."""
    raw = str(a.due_date or '').strip()
    if not raw:
        return None
    # Check for a bare date first: parse_datetime also accepts "2026-06-01"
    # and would read it as the start of the day, a whole day too early.
    day = parse_date(raw) if len(raw) == 10 else None
    if day is not None:
        moment = datetime.combine(day + timedelta(days=1), datetime.min.time())
    else:
        moment = parse_datetime(raw)
        if moment is None:
            return None
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment)
    return moment


def is_past_due(a):
    deadline = assignment_deadline(a)
    return deadline is not None and timezone.now() >= deadline
