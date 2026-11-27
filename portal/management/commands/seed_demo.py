"""Load a small, realistic data set for demonstrating Study Mate.

Usage:
    python manage.py seed_demo

Running it again is safe: existing demo records are reused, never duplicated.
Demo account passwords are written to demo-accounts.txt in the project folder
(ignored by git), so they never appear in the terminal or in version control.
"""
import secrets
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from portal.models import (
    Announcement, Assignment, ClassSection, Notification, ScheduleItem, User,
)

DOMAIN = 'studymate.test'
YEAR = '2025-2026'

ADMIN = {'email': f'demo.admin@{DOMAIN}', 'full_name': 'Demo Administrator'}
INSTRUCTORS = [
    {'email': f'demo.instructor1@{DOMAIN}', 'full_name': 'Demo Instructor 1', 'instructor_id': 'DEMO-T001',
     'department': 'College of Computer Studies', 'course': 'BSIT'},
    {'email': f'demo.instructor2@{DOMAIN}', 'full_name': 'Demo Instructor 2', 'instructor_id': 'DEMO-T002',
     'department': 'College of Business Administration', 'course': 'BSBA'},
]
STUDENTS = [
    {'email': f'demo.student1@{DOMAIN}', 'full_name': 'Demo Student 1', 'student_id': 'DEMO-S001',
     'department': 'College of Computer Studies', 'course': 'BSIT'},
    {'email': f'demo.student2@{DOMAIN}', 'full_name': 'Demo Student 2', 'student_id': 'DEMO-S002',
     'department': 'College of Computer Studies', 'course': 'BSIT'},
    {'email': f'demo.student3@{DOMAIN}', 'full_name': 'Demo Student 3', 'student_id': 'DEMO-S003',
     'department': 'College of Business Administration', 'course': 'BSBA'},
    {'email': f'demo.student4@{DOMAIN}', 'full_name': 'Demo Student 4', 'student_id': 'DEMO-S004',
     'department': 'College of Business Administration', 'course': 'BSBA'},
]
SECTIONS = [
    {'department': 'College of Computer Studies', 'course': 'BSIT', 'section': '2A',
     'subject': 'Web Systems and Technologies 1', 'instructor': 'demo.instructor1',
     'students': ['demo.student1', 'demo.student2']},
    {'department': 'College of Business Administration', 'course': 'BSBA', 'section': '1B',
     'subject': 'Fundamentals of Accounting', 'instructor': 'demo.instructor2',
     'students': ['demo.student3', 'demo.student4']},
]
ASSIGNMENTS = [
    {'instructor': 'demo.instructor1', 'section': '2A', 'title': 'Responsive Landing Page',
     'content': 'Build a one-page site for a local business that works on phone, tablet, and desktop. '
                'Upload a PDF with screenshots of each screen size and paste your hosted link in the response.',
     'due_date': '2026-12-12T23:59'},
    {'instructor': 'demo.instructor1', 'section': '2A', 'title': 'Reflection: Forms and Validation',
     'content': 'In one page, explain how client-side and server-side validation work together.',
     'due_date': '2026-12-19T17:00'},
    {'instructor': 'demo.instructor2', 'section': '1B', 'title': 'Journal Entries Worksheet',
     'content': 'Record the ten transactions in the handout as journal entries and post them to the ledger.',
     'due_date': '2026-12-15T17:00'},
]
ANNOUNCEMENTS = [
    {'instructor': 'demo.instructor1', 'title': 'Midterm Examination Schedule',
     'content': 'Midterm exams run December 8 to 12. Bring your school ID and a blue or black pen.'},
    {'instructor': 'demo.instructor2', 'title': 'Library Hours Extended',
     'content': 'The library is open until 8:00 PM on weekdays during exam week.'},
]
SCHEDULE = [
    {'instructor': 'demo.instructor1', 'section': '2A', 'day': 'MONDAY', 'subject': 'Web Systems and Technologies 1',
     'start_time': '7:30 AM', 'end_time': '9:00 AM'},
    {'instructor': 'demo.instructor1', 'section': '2A', 'day': 'WEDNESDAY', 'subject': 'Web Systems and Technologies 1 (Lab)',
     'start_time': '1:00 PM', 'end_time': '4:00 PM'},
    {'instructor': 'demo.instructor2', 'section': '1B', 'day': 'TUESDAY', 'subject': 'Fundamentals of Accounting',
     'start_time': '9:00 AM', 'end_time': '10:30 AM'},
    {'instructor': 'demo.instructor2', 'section': '1B', 'day': 'THURSDAY', 'subject': 'Fundamentals of Accounting',
     'start_time': '9:00 AM', 'end_time': '10:30 AM'},
]


def handle_of(email):
    return email.split('@')[0]


class Command(BaseCommand):
    help = 'Create demo accounts, class sections, assignments, announcements, and schedule items.'

    def handle(self, *args, **options):
        credentials_file = Path(settings.BASE_DIR) / 'demo-accounts.txt'
        password = self._read_existing_password(credentials_file) or 'Demo-' + secrets.token_hex(5)

        with transaction.atomic():
            users = {}
            admin = self._user(ADMIN, 'admin', password)
            admin.is_staff = True
            admin.is_superuser = True
            admin.save(update_fields=['is_staff', 'is_superuser'])
            for spec in INSTRUCTORS:
                users[handle_of(spec['email'])] = self._user(spec, 'instructor', password)
            for spec in STUDENTS:
                users[handle_of(spec['email'])] = self._user(spec, 'student', password)

            sections = {}
            for spec in SECTIONS:
                section, _ = ClassSection.objects.get_or_create(
                    academic_year=YEAR, department=spec['department'], course=spec['course'],
                    section=spec['section'], subject=spec['subject'],
                    defaults={'instructor': users[spec['instructor']]},
                )
                section.instructor = users[spec['instructor']]
                section.save(update_fields=['instructor'])
                section.students.add(*[users[name] for name in spec['students']])
                sections[spec['section']] = section

            for spec in ASSIGNMENTS:
                section = sections[spec['section']]
                assignment, created = Assignment.objects.get_or_create(
                    user=users[spec['instructor']], title=spec['title'],
                    defaults={'content': spec['content'], 'due_date': spec['due_date'], 'course_tag': section.subject},
                )
                assignment.target_sections.add(section)
                if created:
                    Notification.objects.bulk_create([
                        Notification(user=student, notification_type='assignment', object_id=assignment.id, title=assignment.title)
                        for student in section.students.filter(status='active')
                    ])

            for spec in ANNOUNCEMENTS:
                announcement, created = Announcement.objects.get_or_create(
                    created_by=users[spec['instructor']], title=spec['title'],
                    defaults={'content': spec['content']},
                )
                if created:
                    Notification.objects.bulk_create([
                        Notification(user=student, notification_type='announcement', object_id=announcement.id, title=announcement.title)
                        for student in User.objects.filter(role='student', status='active')
                    ])

            for spec in SCHEDULE:
                ScheduleItem.objects.get_or_create(
                    created_by=users[spec['instructor']], class_section=sections[spec['section']],
                    day=spec['day'], subject=spec['subject'],
                    defaults={'start_time': spec['start_time'], 'end_time': spec['end_time']},
                )

        self._write_credentials(credentials_file, password)
        self.stdout.write(self.style.SUCCESS(
            f'Demo data is ready: 1 admin, {len(INSTRUCTORS)} instructors, {len(STUDENTS)} students, '
            f'{len(SECTIONS)} sections, {len(ASSIGNMENTS)} assignments, {len(ANNOUNCEMENTS)} announcements, '
            f'{len(SCHEDULE)} schedule items.'
        ))
        self.stdout.write(f'Sign-in details: {credentials_file}')

    def _user(self, spec, role, password):
        user = User.objects.filter(email=spec['email']).first()
        fields = {key: value for key, value in spec.items() if key != 'email'}
        if user is None:
            return User.objects.create_user(email=spec['email'], password=password, role=role, status='active', **fields)
        for key, value in fields.items():
            setattr(user, key, value)
        user.role = role
        user.status = 'active'
        user.save()
        return user

    def _read_existing_password(self, path):
        if not path.exists():
            return None
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.startswith('Password: '):
                return line.removeprefix('Password: ').strip()
        return None

    def _write_credentials(self, path, password):
        lines = [
            'Study Mate demo accounts (created by: python manage.py seed_demo)',
            'Keep this file private. It is excluded from git.',
            '',
            f'Password: {password}',
            '(Every demo account below uses this password.)',
            '',
            'Admin       (admin-login.html):  ' + ADMIN['email'],
        ]
        for spec in INSTRUCTORS:
            lines.append(f"Instructor  (admin-login.html):  {spec['email']}  or Instructor ID {spec['instructor_id']}  - {spec['full_name']}")
        for spec in STUDENTS:
            lines.append(f"Student     (login.html):        {spec['email']}  or Student ID {spec['student_id']}  - {spec['full_name']}")
        lines += [
            '',
            'Sections:',
            '  BSIT 2A - Web Systems and Technologies 1 (Demo Instructor 1): Demo Student 1, Demo Student 2',
            '  BSBA 1B - Fundamentals of Accounting (Demo Instructor 2): Demo Student 3, Demo Student 4',
        ]
        path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
