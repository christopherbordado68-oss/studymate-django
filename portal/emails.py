"""Email notifications to students: new assignments, new announcements and
due-date reminders.

Each student gets their own email, so nobody sees anyone else's address.
Messages are built in the request, then sent after the database commit on a
background thread, so posting an assignment never waits on the mail server
and a mail failure never undoes the post. Students who turned off email
notifications on their profile are skipped by the callers' queries.
"""
import logging
import threading
from datetime import date
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db import transaction
from django.utils.html import escape

from .deadlines import assignment_deadline

log = logging.getLogger(__name__)

CONSOLE_BACKEND = 'django.core.mail.backends.console.EmailBackend'
PREVIEW_CHARS = 600
PURPLE = '#7b2cbf'
INK = '#2b1838'
SLATE = '#5f5668'


def recipients(queryset):
    """Active students who still want emails and have an address."""
    return queryset.filter(role='student', status='active', email_notifications=True).exclude(email='')


def first_name(user):
    name = (user.full_name or '').strip()
    return name.split()[0] if name else 'there'


def due_label(assignment):
    """When it is due, in the school's time zone: 'Saturday, Dec 6, 11:59 PM',
    or for an older date-only due date 'end of day, Saturday, Dec 6'. '' if none."""
    raw = str(assignment.due_date or '').strip()
    if len(raw) == 10:  # bare date: due by the end of that day
        try:
            day = date.fromisoformat(raw)
        except ValueError:
            return ''
        return f'end of day, {day.strftime("%A, %b")} {day.day}'
    deadline = assignment_deadline(assignment)
    if deadline is None:
        return ''
    local = deadline.astimezone(ZoneInfo(settings.SCHOOL_TIME_ZONE))
    hour = local.strftime('%I').lstrip('0') or '12'
    return f'{local.strftime("%A, %b")} {local.day}, {hour}:{local.strftime("%M %p")}'


def _preview(text):
    text = (text or '').strip()
    if len(text) <= PREVIEW_CHARS:
        return text
    return text[:PREVIEW_CHARS].rsplit(' ', 1)[0] + '…'


def _build(user, *, subject, heading, lines, body, button, link):
    """One personal plain-text + HTML email."""
    footer = ('You get these emails because you have a Study Mate student account. '
              'To stop them, turn off email notifications on your Study Mate profile.')
    text_parts = [f'Hi {first_name(user)},', '', heading, '']
    text_parts += lines
    if body:
        text_parts += ['', body]
    text_parts += ['', f'{button}: {link}', '', '-- ', 'Study Mate, Colegio de Kidapawan', footer]
    text = '\n'.join(text_parts)

    line_html = ''.join(
        f'<p style="margin:0 0 6px;color:{SLATE};font-size:15px">{escape(line)}</p>' for line in lines
    )
    body_html = (
        f'<div style="margin:16px 0 0;padding:14px 16px;background:#f7f0fb;border-left:3px solid {PURPLE};'
        f'border-radius:6px;color:{INK};font-size:15px;line-height:1.55;white-space:pre-line">{escape(body)}</div>'
        if body else ''
    )
    html = f'''<!DOCTYPE html>
<html><body style="margin:0;padding:24px 12px;background:#f3ecf8;font-family:Segoe UI,Roboto,Arial,sans-serif">
  <div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #e6d9ef">
    <div style="padding:16px 24px;background:{PURPLE};color:#ffffff;font-weight:700;font-size:15px">
      Study Mate <span style="font-weight:400;opacity:.85">&middot; Colegio de Kidapawan</span>
    </div>
    <div style="padding:24px">
      <p style="margin:0 0 12px;color:{SLATE};font-size:15px">Hi {escape(first_name(user))},</p>
      <h1 style="margin:0 0 12px;color:{INK};font-size:20px;line-height:1.3">{escape(heading)}</h1>
      {line_html}
      {body_html}
      <p style="margin:22px 0 0">
        <a href="{escape(link)}" style="display:inline-block;padding:11px 20px;background:{PURPLE};color:#ffffff;
           text-decoration:none;border-radius:999px;font-weight:700;font-size:14px">{escape(button)}</a>
      </p>
    </div>
    <div style="padding:14px 24px;border-top:1px solid #efe6f4;color:#8a8093;font-size:12px;line-height:1.5">
      {escape(footer)}
    </div>
  </div>
</body></html>'''
    message = EmailMultiAlternatives(subject=subject, body=text, from_email=None, to=[user.email])
    message.attach_alternative(html, 'text/html')
    return message


def _send(messages):
    if settings.EMAIL_BACKEND == CONSOLE_BACKEND:
        # No mail server configured: say what would have gone out rather than
        # dumping every student's email into the terminal.
        print(f'[email] SMTP is not set up, so {len(messages)} notification email(s) were not sent: '
              f'"{messages[0].subject}"')
        return 0
    try:
        return get_connection().send_messages(messages) or 0
    except Exception:
        log.exception('Could not send %d notification email(s): %s', len(messages), messages[0].subject)
        return 0


def send_after_commit(messages):
    """Send once the surrounding database change is saved."""
    if not messages:
        return

    def dispatch():
        if settings.EMAIL_NOTIFICATIONS_ASYNC:
            threading.Thread(target=_send, args=(messages,), daemon=True).start()
        else:
            _send(messages)

    transaction.on_commit(dispatch)


def send_now(messages):
    """Send right away and return how many were accepted (used by the reminder command)."""
    return _send(messages) if messages else 0


# ---- The three kinds of email ----

def new_assignment_messages(assignment, students, site_url):
    instructor = assignment.user.full_name or 'Your instructor'
    due = due_label(assignment)
    lines = [f'Posted by {instructor}.']
    if due:
        lines.append(f'Due {due}.')
    return [
        _build(
            student,
            subject=f'New assignment: {assignment.title}',
            heading=assignment.title,
            lines=lines,
            body=_preview(assignment.content),
            button='Open assignments',
            link=f'{site_url}/assignments.html',
        )
        for student in students
    ]


def new_announcement_messages(announcement, students, site_url):
    author = (announcement.created_by.full_name if announcement.created_by else '') or 'Your instructor'
    return [
        _build(
            student,
            subject=f'Announcement: {announcement.title}',
            heading=announcement.title,
            lines=[f'Posted by {author}.'],
            body=_preview(announcement.content),
            button='Read announcement',
            link=f'{site_url}/announcements.html',
        )
        for student in students
    ]


def due_reminder_message(assignment, student, site_url):
    return _build(
        student,
        subject=f'Due soon: {assignment.title}',
        heading=f'{assignment.title} is due soon',
        lines=[f'Due {due_label(assignment)}.',
               'You have not handed this in yet. Submit it before the due date so you can still change it.'],
        body='',
        button='Hand it in',
        link=f'{site_url}/assignments.html',
    )
