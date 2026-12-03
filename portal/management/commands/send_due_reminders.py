"""Email students about assignments that are due soon and not yet handed in.

Run it on a schedule (every hour is a good choice): each student gets at most
one reminder per assignment, so running it often never sends duplicates.

    python manage.py send_due_reminders            # due within the next 24 hours
    python manage.py send_due_reminders --hours 48
"""
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from portal import emails
from portal.deadlines import assignment_deadline
from portal.models import Assignment, DueReminder, User


class Command(BaseCommand):
    help = 'Email students whose assignments are due soon and not yet submitted.'

    def add_arguments(self, parser):
        parser.add_argument('--hours', type=int, default=24,
                            help='Remind about work due within this many hours (default 24).')

    def handle(self, *args, **options):
        hours = options['hours']
        if hours < 1:
            raise CommandError('--hours must be at least 1.')
        now = timezone.now()
        window_end = now + timedelta(hours=hours)

        assignments = (Assignment.objects
                       .filter(user__role__in=('admin', 'instructor'))
                       .exclude(due_date__isnull=True).exclude(due_date='')
                       .prefetch_related('target_sections'))
        total_sent = 0
        for assignment in assignments:
            deadline = assignment_deadline(assignment)
            if deadline is None or not (now < deadline <= window_end):
                continue
            if assignment.is_school_wide:
                audience = User.objects.all()
            else:
                audience = User.objects.filter(class_sections__in=assignment.target_sections.all())
            students = list(
                emails.recipients(audience)
                .exclude(assignment_submissions__assignment=assignment)
                .exclude(due_reminders__assignment=assignment)
                .distinct()
            )
            if not students:
                continue
            messages = [emails.due_reminder_message(assignment, s, settings.SITE_URL) for s in students]
            sent = emails.send_now(messages)
            if sent:
                # Only record reminders that went out, so a mail-server outage
                # just means the next run tries again.
                DueReminder.objects.bulk_create(
                    [DueReminder(assignment=assignment, student=s) for s in students],
                    ignore_conflicts=True,
                )
                total_sent += len(students)
                self.stdout.write(f'Reminded {len(students)} student(s) about "{assignment.title}".')

        self.stdout.write(self.style.SUCCESS(f'Done. {total_sent} reminder email(s) sent.'))
