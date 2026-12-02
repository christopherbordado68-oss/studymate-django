"""iCalendar (.ics) feed for Google Calendar, Outlook, and Apple Calendar.

Builds an RFC 5545 calendar from a user's assignments (due dates) and weekly
class schedule. Times are written as "floating" local times — exactly as the
instructor typed them — so calendar apps show them in the viewer's own
timezone without any conversion.
"""
import re
from datetime import datetime, timedelta

from django.utils import timezone

WEEKDAYS = ['MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY', 'SUNDAY']
BYDAY = ['MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU']
TIME_RE = re.compile(r'^\s*(\d{1,2})(?::(\d{2}))?\s*([AaPp]\.?[Mm]\.?)?\s*$')
PRODID = '-//Study Mate//Colegio de Kidapawan//EN'


def escape_text(value):
    value = (value or '').replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,')
    return value.replace('\r\n', '\\n').replace('\n', '\\n').replace('\r', '\\n')


def fold(line):
    """Fold a content line to 75 octets, as required by RFC 5545 §3.1."""
    raw = line.encode('utf-8')
    if len(raw) <= 75:
        return line
    parts, current, limit = [], b'', 75
    for char in line:
        encoded = char.encode('utf-8')
        if len(current) + len(encoded) > limit:
            parts.append(current.decode('utf-8'))
            current, limit = b'', 74  # continuation lines start with a space
        current += encoded
    parts.append(current.decode('utf-8'))
    return '\r\n '.join(parts)


def parse_time(value):
    """Parse '7:30 AM', '1 PM', '13:00' or '07:30' into (hour, minute)."""
    match = TIME_RE.match(value or '')
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    meridiem = (match.group(3) or '').lower().replace('.', '')
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem == 'pm' else 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour, minute


def parse_due_date(value):
    """Return (datetime, True) for 'YYYY-MM-DDTHH:MM', (date, False) for 'YYYY-MM-DD'."""
    value = (value or '').strip()
    for fmt in ('%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M'):
        try:
            return datetime.strptime(value, fmt), True
        except ValueError:
            pass
    try:
        return datetime.strptime(value[:10], '%Y-%m-%d').date(), False
    except ValueError:
        return None, False


def fmt_dt(value):
    return value.strftime('%Y%m%dT%H%M%S')


def fmt_date(value):
    return value.strftime('%Y%m%d')


def assignment_event(assignment, stamp):
    due, timed = parse_due_date(assignment.due_date)
    if due is None:
        return []
    subject = assignment.course_tag or 'Assignment'
    description = assignment.content or ''
    if assignment.course_tag:
        description = f'Subject: {assignment.course_tag}\n\n{description}'.strip()
    lines = [
        'BEGIN:VEVENT',
        f'UID:assignment-{assignment.id}@studymate',
        f'DTSTAMP:{stamp}',
        f'SUMMARY:{escape_text(f"Due: {assignment.title} ({subject})")}',
        f'DESCRIPTION:{escape_text(description)}',
        'CATEGORIES:Assignment',
    ]
    if timed:
        lines += [f'DTSTART:{fmt_dt(due - timedelta(minutes=30))}', f'DTEND:{fmt_dt(due)}']
    else:
        lines += [f'DTSTART;VALUE=DATE:{fmt_date(due)}', f'DTEND;VALUE=DATE:{fmt_date(due + timedelta(days=1))}']
    lines += [
        'BEGIN:VALARM', 'ACTION:DISPLAY', 'TRIGGER:-P1D',
        f'DESCRIPTION:{escape_text(f"{assignment.title} is due tomorrow")}', 'END:VALARM',
        'END:VEVENT',
    ]
    return lines


def schedule_event(item, stamp, today):
    day = (item.day or '').strip().upper()
    if day not in WEEKDAYS:
        return []
    weekday = WEEKDAYS.index(day)
    # Anchor the weekly series on the first matching weekday of the week the
    # item was created, so past weeks don't fill up with phantom classes.
    created = timezone.localtime(item.created_at).date() if item.created_at else today
    week_start = created - timedelta(days=created.weekday())
    first = week_start + timedelta(days=weekday)

    start, end = parse_time(item.start_time), parse_time(item.end_time)
    summary = item.subject
    location = str(item.class_section) if item.class_section_id else ''
    lines = [
        'BEGIN:VEVENT',
        f'UID:schedule-{item.id}@studymate',
        f'DTSTAMP:{stamp}',
        f'SUMMARY:{escape_text(summary)}',
        f'RRULE:FREQ=WEEKLY;BYDAY={BYDAY[weekday]}',
        'CATEGORIES:Class',
    ]
    if location:
        lines.append(f'DESCRIPTION:{escape_text(f"Class section: {location}")}')
    if start:
        begin = datetime(first.year, first.month, first.day, *start)
        finish = datetime(first.year, first.month, first.day, *end) if end else begin + timedelta(hours=1)
        if finish <= begin:
            finish = begin + timedelta(hours=1)
        lines += [f'DTSTART:{fmt_dt(begin)}', f'DTEND:{fmt_dt(finish)}']
        lines += [
            'BEGIN:VALARM', 'ACTION:DISPLAY', 'TRIGGER:-PT15M',
            f'DESCRIPTION:{escape_text(f"{summary} starts in 15 minutes")}', 'END:VALARM',
        ]
    else:
        lines += [f'DTSTART;VALUE=DATE:{fmt_date(first)}', f'DTEND;VALUE=DATE:{fmt_date(first + timedelta(days=1))}']
    lines.append('END:VEVENT')
    return lines


def build_calendar(user, assignments, schedule_items):
    stamp = timezone.now().strftime('%Y%m%dT%H%M%SZ')
    today = timezone.localdate()
    name = f'Study Mate — {user.full_name or user.email}'
    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        f'PRODID:{PRODID}',
        'CALSCALE:GREGORIAN',
        'METHOD:PUBLISH',
        f'X-WR-CALNAME:{escape_text(name)}',
        'X-WR-CALDESC:Class schedule and assignment due dates from Study Mate',
        'REFRESH-INTERVAL;VALUE=DURATION:PT1H',
        'X-PUBLISHED-TTL:PT1H',
    ]
    for assignment in assignments:
        lines += assignment_event(assignment, stamp)
    for item in schedule_items:
        lines += schedule_event(item, stamp, today)
    lines.append('END:VCALENDAR')
    return '\r\n'.join(fold(line) for line in lines) + '\r\n'
