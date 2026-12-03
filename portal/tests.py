"""End-to-end API tests for Study Mate.

The tests are grouped by the functional-system rubric: required features and
workflows, data accuracy and persistence, input validation, access control,
and reliability under repeated use.
"""
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import (
    Announcement, Assignment, AssignmentSubmission, ClassSection, Note,
    Notification, ScheduleItem, User,
)

PASSWORD = 'password123'
# Self-chosen passwords (sign-up, reset) must pass Django's validators,
# which reject common ones like PASSWORD above.
STRONG_PASSWORD = 'Kidapawan-Study-2026'


class StudyMateTestCase(TestCase):
    def setUp(self):
        cache.clear()  # rate-limit counters must not carry over between tests
        media_directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent.parent)
        media_settings = override_settings(MEDIA_ROOT=media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.addCleanup(media_directory.cleanup)

        self.admin = User.objects.create_user(email='admin@example.com', password=PASSWORD, role='admin')
        self.instructor = User.objects.create_user(
            email='teacher@example.com', password=PASSWORD, role='instructor', full_name='Ina Teacher',
        )
        self.other_instructor = User.objects.create_user(
            email='teacher2@example.com', password=PASSWORD, role='instructor', full_name='Omar Teacher',
        )
        self.student = User.objects.create_user(
            email='student@example.com', password=PASSWORD, role='student', full_name='Sam Student',
        )
        self.other_student = User.objects.create_user(
            email='other@example.com', password=PASSWORD, role='student', full_name='Olive Other',
        )
        self.section = ClassSection.objects.create(
            department='CCS', course='BSIT', section='2A', subject='Web Systems 1',
            academic_year='2025-2026', instructor=self.instructor,
        )
        self.section.students.set([self.student])
        self.other_section = ClassSection.objects.create(
            department='CBA', course='BSBA', section='1B', subject='Accounting',
            academic_year='2025-2026', instructor=self.other_instructor,
        )
        self.other_section.students.set([self.other_student])

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def post_assignment(self, client=None, **overrides):
        data = {'title': 'Essay', 'content': 'Write a short essay.', 'dueDate': '2099-06-01', 'sectionIds': [self.section.id]}
        data.update(overrides)
        return (client or self.client_for(self.instructor)).post('/api/assignments', data, format='json')


class AuthenticationTests(StudyMateTestCase):
    def test_login_returns_a_token_that_works_for_the_session(self):
        client = APIClient()
        response = client.post('/api/login', {'email': 'STUDENT@example.com ', 'password': PASSWORD}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['user']['role'], 'student')

        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['token']}")
        me = client.get('/api/me')
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data['user']['email'], 'student@example.com')

    def test_students_can_log_in_with_their_student_id(self):
        self.student.student_id = 'TEST-S-0042'
        self.student.save()
        client = APIClient()
        response = client.post('/api/login', {'email': 'TEST-S-0042', 'password': PASSWORD}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['user']['email'], 'student@example.com')
        self.assertEqual(client.post('/api/login', {'email': 'TEST-S-0042', 'password': 'wrong'}, format='json').status_code, 401)
        self.assertEqual(client.post('/api/login', {'email': '9999', 'password': PASSWORD}, format='json').status_code, 401)

    def test_instructors_can_log_in_with_their_instructor_id(self):
        self.instructor.instructor_id = 'T-100'
        self.instructor.save()
        response = APIClient().post('/api/login', {'email': 'T-100', 'password': PASSWORD}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['user']['role'], 'instructor')

    def test_login_rejects_missing_and_wrong_credentials_with_clear_messages(self):
        client = APIClient()
        missing = client.post('/api/login', {'email': '', 'password': ''}, format='json')
        self.assertEqual(missing.status_code, 400)
        self.assertIn('required', missing.data['error'])

        wrong = client.post('/api/login', {'email': 'student@example.com', 'password': 'nope'}, format='json')
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong.data['error'], 'Invalid email or password')

    def test_inactive_accounts_cannot_log_in_and_existing_tokens_stop_working(self):
        client = APIClient()
        token = client.post('/api/login', {'email': 'student@example.com', 'password': PASSWORD}, format='json').data['token']

        self.client_for(self.admin).patch(f'/api/students/{self.student.id}', {'status': 'inactive'}, format='json')

        blocked = client.post('/api/login', {'email': 'student@example.com', 'password': PASSWORD}, format='json')
        self.assertEqual(blocked.status_code, 403)
        self.assertIn('inactive', blocked.data['error'])

        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(client.get('/api/me').status_code, 401)

    @override_settings(DEBUG=True, SMTP_HOST='')
    def test_password_reset_workflow_changes_the_password_once(self):
        client = APIClient()
        requested = client.post('/api/forgot-password', {'email': 'student@example.com'}, format='json')
        self.assertEqual(requested.status_code, 200)
        token = parse_qs(urlparse(requested.data['resetUrl']).query)['token'][0]

        short = client.post('/api/reset-password', {'email': 'student@example.com', 'token': token, 'newPassword': 'short'}, format='json')
        self.assertEqual(short.status_code, 400)

        reset = client.post('/api/reset-password', {'email': 'student@example.com', 'token': token, 'newPassword': 'brandnew123'}, format='json')
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(client.post('/api/login', {'email': 'student@example.com', 'password': 'brandnew123'}, format='json').status_code, 200)

        reused = client.post('/api/reset-password', {'email': 'student@example.com', 'token': token, 'newPassword': 'another123'}, format='json')
        self.assertEqual(reused.status_code, 400)

    def test_profile_update_rejects_an_email_already_in_use(self):
        client = self.client_for(self.student)
        self.assertEqual(client.patch('/api/me', {'email': 'other@example.com'}, format='json').status_code, 409)
        self.assertEqual(client.patch('/api/me', {'email': 'not-an-email'}, format='json').status_code, 400)

        updated = client.patch('/api/me', {'fullName': ' Samantha Student '}, format='json')
        self.assertEqual(updated.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.full_name, 'Samantha Student')

    def test_students_can_update_course_and_department_but_not_student_id(self):
        self.student.student_id = 'TEST-S-0042'
        self.student.save()
        client = self.client_for(self.student)
        response = client.patch('/api/me', {'course': ' BSIT-3 ', 'department': 'CCS', 'studentId': 'HACKED'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual((self.student.course, self.student.department, self.student.student_id), ('BSIT-3', 'CCS', 'TEST-S-0042'))
        self.assertEqual(client.patch('/api/me', {'course': 'x' * 101}, format='json').status_code, 400)

    def test_staff_profile_update_ignores_student_fields(self):
        client = self.client_for(self.admin)
        self.assertEqual(client.patch('/api/me', {'fullName': 'Head Admin', 'course': 'BSIT'}, format='json').status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.full_name, 'Head Admin')
        self.assertIsNone(self.admin.course)


class AccountManagementTests(StudyMateTestCase):
    def test_admin_creates_searches_edits_and_deletes_students(self):
        client = self.client_for(self.admin)
        created = client.post('/api/students', {
            'fullName': 'New Student', 'studentId': 'TEST-S-0001', 'email': 'new@example.com',
            'password': PASSWORD, 'course': 'BSIT', 'department': 'CCS',
        }, format='json')
        self.assertEqual(created.status_code, 201)
        student_id = created.data['student']['id']

        found = client.get('/api/students', {'q': 'TEST-S-0001'})
        self.assertEqual(found.data['total'], 1)
        self.assertEqual(found.data['students'][0]['email'], 'new@example.com')

        edited = client.patch(f'/api/students/{student_id}', {'course': 'BSCS'}, format='json')
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(User.objects.get(id=student_id).course, 'BSCS')

        self.assertEqual(client.delete(f'/api/students/{student_id}').status_code, 200)
        self.assertFalse(User.objects.filter(id=student_id).exists())

    def test_student_creation_validates_input_and_duplicates(self):
        client = self.client_for(self.admin)
        base = {'fullName': 'A', 'email': 'a@example.com', 'password': PASSWORD, 'studentId': 'S-1'}
        self.assertEqual(client.post('/api/students', {**base, 'fullName': ''}, format='json').status_code, 400)
        self.assertEqual(client.post('/api/students', {**base, 'email': 'bad'}, format='json').status_code, 400)
        self.assertEqual(client.post('/api/students', {**base, 'password': '1234567'}, format='json').status_code, 400)
        self.assertEqual(client.post('/api/students', base, format='json').status_code, 201)
        self.assertEqual(client.post('/api/students', base, format='json').status_code, 409)
        self.assertEqual(client.post('/api/students', {**base, 'email': 'b@example.com'}, format='json').status_code, 409)
        self.assertEqual(User.objects.filter(email='a@example.com').count(), 1)

    def test_admin_manages_instructor_accounts(self):
        client = self.client_for(self.admin)
        created = client.post('/api/instructors', {
            'fullName': 'Ian Structor', 'instructorId': 'T-9', 'email': 'ian@example.com', 'password': PASSWORD,
        }, format='json')
        self.assertEqual(created.status_code, 201)
        instructor_id = created.data['instructor']['id']
        self.assertEqual(client.post('/api/instructors', {
            'fullName': 'Dup', 'instructorId': 'T-9', 'email': 'dup@example.com', 'password': PASSWORD,
        }, format='json').status_code, 409)
        self.assertEqual(client.patch(f'/api/instructors/{instructor_id}', {'status': 'archived'}, format='json').status_code, 400)
        self.assertEqual(client.patch(f'/api/instructors/{instructor_id}', {'status': 'inactive'}, format='json').status_code, 200)
        self.assertEqual(client.delete(f'/api/instructors/{instructor_id}').status_code, 200)


class ClassSectionTests(StudyMateTestCase):
    def section_payload(self, **overrides):
        data = {
            'department': 'CCS', 'course': 'BSIT', 'section': '3C', 'subject': 'Databases',
            'academicYear': '2025-2026', 'instructorId': self.instructor.id, 'studentIds': [self.student.id],
        }
        data.update(overrides)
        return data

    def test_admin_creates_and_edits_a_section_roster(self):
        client = self.client_for(self.admin)
        created = client.post('/api/class-sections', self.section_payload(), format='json')
        self.assertEqual(created.status_code, 201)
        section = ClassSection.objects.get(id=created.data['class']['id'])
        self.assertEqual(list(section.students.all()), [self.student])

        edited = client.patch(f'/api/class-sections/{section.id}', {'studentIds': [self.student.id, self.other_student.id]}, format='json')
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(section.students.count(), 2)
        self.assertEqual(section.subject, 'Databases')

    def test_section_validation_messages(self):
        client = self.client_for(self.admin)
        missing = client.post('/api/class-sections', self.section_payload(subject=''), format='json')
        self.assertEqual(missing.status_code, 400)
        self.assertIn('subject', missing.data['error'])

        wrong_instructor = client.post('/api/class-sections', self.section_payload(instructorId=self.student.id), format='json')
        self.assertEqual(wrong_instructor.status_code, 400)

        self.other_student.status = 'inactive'
        self.other_student.save()
        inactive = client.post('/api/class-sections', self.section_payload(studentIds=[self.other_student.id]), format='json')
        self.assertEqual(inactive.status_code, 400)

        self.assertEqual(client.post('/api/class-sections', self.section_payload(), format='json').status_code, 201)
        self.assertEqual(client.post('/api/class-sections', self.section_payload(), format='json').status_code, 409)
        self.assertEqual(ClassSection.objects.filter(section='3C').count(), 1)

    def test_sections_with_assignments_cannot_be_deleted(self):
        self.post_assignment()
        client = self.client_for(self.admin)
        self.assertEqual(client.delete(f'/api/class-sections/{self.section.id}').status_code, 409)
        self.assertTrue(ClassSection.objects.filter(id=self.section.id).exists())
        self.assertEqual(client.delete(f'/api/class-sections/{self.other_section.id}').status_code, 200)


class AssignmentWorkflowTests(StudyMateTestCase):
    def test_instructor_only_sees_and_targets_their_own_sections(self):
        client = self.client_for(self.instructor)
        classes = client.get('/api/instructor/classes').data['classes']
        self.assertEqual([item['id'] for item in classes], [self.section.id])

        foreign = self.post_assignment(sectionIds=[self.other_section.id])
        self.assertEqual(foreign.status_code, 400)
        none = self.post_assignment(sectionIds=[])
        self.assertEqual(none.status_code, 400)
        no_title = self.post_assignment(title='')
        self.assertEqual(no_title.status_code, 400)
        self.assertFalse(Assignment.objects.exists())

    def test_full_assignment_workflow_from_posting_to_grading(self):
        posted = self.post_assignment()
        self.assertEqual(posted.status_code, 201)
        assignment_id = posted.data['assignment']['id']

        # Only the enrolled student is notified and can see the assignment.
        self.assertTrue(Notification.objects.filter(user=self.student, notification_type='assignment').exists())
        self.assertFalse(Notification.objects.filter(user=self.other_student).exists())
        student = self.client_for(self.student)
        outsider = self.client_for(self.other_student)
        self.assertEqual([a['id'] for a in student.get('/api/assignments').data['assignments']], [assignment_id])
        self.assertEqual(outsider.get('/api/assignments').data['assignments'], [])
        self.assertEqual(outsider.post(f'/api/assignments/{assignment_id}/submission', {'response': 'x'}, format='multipart').status_code, 404)

        submitted = student.post(f'/api/assignments/{assignment_id}/submission', {'response': 'My answer'}, format='multipart')
        self.assertEqual(submitted.status_code, 200)
        submission_id = submitted.data['submission']['id']

        instructor = self.client_for(self.instructor)
        listed = instructor.get(f'/api/assignments/{assignment_id}/submissions')
        self.assertEqual(len(listed.data['submissions']), 1)

        graded = instructor.patch(f'/api/submissions/{submission_id}/review', {'grade': '95.5', 'feedback': 'Great work'}, format='json')
        self.assertEqual(graded.status_code, 200)

        mine = student.get('/api/assignments').data['assignments'][0]['submission']
        self.assertEqual(float(mine['grade']), 95.5)
        self.assertEqual(mine['feedback'], 'Great work')

    def test_grade_validation_rejects_out_of_range_values(self):
        assignment_id = self.post_assignment().data['assignment']['id']
        submission_id = self.client_for(self.student).post(
            f'/api/assignments/{assignment_id}/submission', {'response': 'Answer'}, format='multipart',
        ).data['submission']['id']
        instructor = self.client_for(self.instructor)
        url = f'/api/submissions/{submission_id}/review'
        for grade in ('', 'abc', '-1', '100.01', '90.123', 'NaN'):
            response = instructor.patch(url, {'grade': grade}, format='json')
            self.assertEqual(response.status_code, 400, grade)
            self.assertTrue(response.data['error'])
        for grade in ('0', '100'):
            self.assertEqual(instructor.patch(url, {'grade': grade}, format='json').status_code, 200, grade)
        self.assertEqual(self.client_for(self.other_instructor).patch(url, {'grade': '50'}, format='json').status_code, 404)

    def test_resubmitting_before_grading_updates_one_record(self):
        assignment_id = self.post_assignment().data['assignment']['id']
        student = self.client_for(self.student)
        url = f'/api/assignments/{assignment_id}/submission'
        student.post(url, {'response': 'First'}, format='multipart')

        for _ in range(3):
            response = student.post(url, {'response': 'Revised'}, format='multipart')
            self.assertEqual(response.status_code, 200)

        submissions = AssignmentSubmission.objects.filter(assignment_id=assignment_id, student=self.student)
        self.assertEqual(submissions.count(), 1)
        self.assertEqual(submissions.get().response, 'Revised')

    def test_graded_submission_is_locked_even_before_the_due_date(self):
        assignment_id = self.post_assignment().data['assignment']['id']  # due in 2099
        student = self.client_for(self.student)
        url = f'/api/assignments/{assignment_id}/submission'
        submission_id = student.post(url, {'response': 'First'}, format='multipart').data['submission']['id']
        self.client_for(self.instructor).patch(f'/api/submissions/{submission_id}/review', {'grade': '80', 'feedback': 'Good'}, format='json')

        changed = student.post(url, {'response': 'Revised'}, format='multipart')
        self.assertEqual(changed.status_code, 403)
        self.assertIn('graded', changed.data['error'])
        self.assertEqual(student.delete(url).status_code, 403)

        kept = AssignmentSubmission.objects.get(id=submission_id)
        self.assertEqual((kept.response, float(kept.grade), kept.feedback), ('First', 80.0, 'Good'))
        # The instructor can still change the grade.
        self.assertEqual(self.client_for(self.instructor).patch(f'/api/submissions/{submission_id}/review', {'grade': '85'}, format='json').status_code, 200)

    def test_file_submissions_are_validated_and_only_visible_to_owner_and_instructor(self):
        assignment_id = self.post_assignment().data['assignment']['id']
        student = self.client_for(self.student)
        url = f'/api/assignments/{assignment_id}/submission'

        self.assertEqual(student.post(url, {}, format='multipart').status_code, 400)
        bad = SimpleUploadedFile('script.exe', b'MZ', content_type='application/octet-stream')
        rejected = student.post(url, {'file': bad}, format='multipart')
        self.assertEqual(rejected.status_code, 400)
        self.assertIn('PDF', rejected.data['error'])

        good = SimpleUploadedFile('essay.pdf', b'%PDF-1.4 sample', content_type='application/pdf')
        submission_id = student.post(url, {'file': good}, format='multipart').data['submission']['id']
        file_url = f'/api/submissions/{submission_id}/file'
        for allowed in (student, self.client_for(self.instructor)):
            download = allowed.get(file_url)
            self.assertEqual(download.status_code, 200)
            self.assertEqual(b''.join(download.streaming_content), b'%PDF-1.4 sample')
            download.close()
        self.assertEqual(self.client_for(self.other_student).get(file_url).status_code, 404)
        self.assertEqual(self.client_for(self.other_instructor).get(file_url).status_code, 404)

    def test_student_can_unsubmit_before_the_due_date(self):
        assignment_id = self.post_assignment(dueDate='2099-06-01T17:00:00Z').data['assignment']['id']
        student = self.client_for(self.student)
        url = f'/api/assignments/{assignment_id}/submission'
        self.assertEqual(student.delete(url).status_code, 404)  # nothing to unsubmit yet

        good = SimpleUploadedFile('essay.pdf', b'%PDF-1.4 sample', content_type='application/pdf')
        student.post(url, {'file': good, 'response': 'Draft'}, format='multipart')
        self.assertFalse(student.get('/api/assignments').data['assignments'][0]['is_past_due'])
        self.assertEqual(student.delete(url).status_code, 200)
        self.assertFalse(AssignmentSubmission.objects.filter(assignment_id=assignment_id).exists())
        self.assertEqual(student.post(url, {'response': 'Final'}, format='multipart').status_code, 200)

    def test_submission_is_locked_once_the_due_date_has_passed(self):
        assignment_id = self.post_assignment(dueDate='2000-01-01T08:00:00Z').data['assignment']['id']
        student = self.client_for(self.student)
        url = f'/api/assignments/{assignment_id}/submission'

        # A first, late submission is still accepted...
        self.assertEqual(student.post(url, {'response': 'Late answer'}, format='multipart').status_code, 200)
        self.assertTrue(student.get('/api/assignments').data['assignments'][0]['is_past_due'])
        # ...but after that it can't be changed or withdrawn.
        changed = student.post(url, {'response': 'Edited'}, format='multipart')
        self.assertEqual(changed.status_code, 403)
        self.assertIn('locked', changed.data['error'])
        self.assertEqual(student.delete(url).status_code, 403)
        self.assertEqual(AssignmentSubmission.objects.get(assignment_id=assignment_id).response, 'Late answer')

    def test_date_only_due_dates_close_at_the_end_of_that_day(self):
        from datetime import timedelta
        from django.utils import timezone
        from .views import assignment_deadline, is_past_due
        today = timezone.localdate()
        due_today = Assignment(due_date=today.isoformat())
        self.assertEqual(assignment_deadline(due_today).date(), today + timedelta(days=1))
        self.assertFalse(is_past_due(due_today))
        self.assertTrue(is_past_due(Assignment(due_date=(today - timedelta(days=1)).isoformat())))
        self.assertFalse(is_past_due(Assignment(due_date=None)))
        self.assertFalse(is_past_due(Assignment(due_date='not a date')))

    def test_school_wide_assignments_remain_visible_to_every_student(self):
        Assignment.objects.create(user=self.admin, title='Orientation', is_school_wide=True)
        for user in (self.student, self.other_student):
            titles = [a['title'] for a in self.client_for(user).get('/api/assignments').data['assignments']]
            self.assertIn('Orientation', titles)

    def test_instructor_can_delete_only_their_own_assignment(self):
        assignment_id = self.post_assignment().data['assignment']['id']
        self.assertEqual(self.client_for(self.other_instructor).delete(f'/api/assignments/{assignment_id}').status_code, 404)
        self.assertEqual(self.client_for(self.instructor).delete(f'/api/assignments/{assignment_id}').status_code, 200)
        self.assertFalse(Assignment.objects.filter(id=assignment_id).exists())


class AnnouncementScheduleNoteTests(StudyMateTestCase):
    def test_announcements_notify_active_students_and_can_be_marked_read(self):
        instructor = self.client_for(self.instructor)
        self.assertEqual(instructor.post('/api/announcements', {'title': ''}, format='json').status_code, 400)
        posted = instructor.post('/api/announcements', {'title': 'Exam week', 'content': 'Bring IDs'}, format='json')
        self.assertEqual(posted.status_code, 201)

        student = self.client_for(self.student)
        self.assertEqual(student.get('/api/announcements').data['announcements'][0]['title'], 'Exam week')
        counts = student.get('/api/notifications').data
        self.assertEqual(counts['unread_by_type']['announcement'], 1)

        self.assertEqual(student.post('/api/notifications', {'type': 'bogus'}, format='json').status_code, 400)
        student.post('/api/notifications', {'type': 'announcement'}, format='json')
        self.assertEqual(student.get('/api/notifications').data['unread_by_type']['announcement'], 0)

    def test_only_the_posting_instructor_can_edit_an_announcement(self):
        instructor = self.client_for(self.instructor)
        posted = instructor.post('/api/announcements', {'title': 'Exam week', 'content': 'Bring IDs'}, format='json').data['announcement']
        self.assertIsNone(posted['updated_at'])
        url = f"/api/announcements/{posted['id']}"

        self.assertEqual(self.client_for(self.other_instructor).patch(url, {'title': 'Hijacked'}, format='json').status_code, 404)
        self.assertEqual(self.client_for(self.student).patch(url, {'title': 'Hijacked'}, format='json').status_code, 403)
        self.assertEqual(instructor.patch(url, {'title': '  '}, format='json').status_code, 400)
        self.assertEqual(instructor.patch(url, {'content': 'x' * 20_001}, format='json').status_code, 400)

        edited = instructor.patch(url, {'title': 'Exam week moved', 'content': 'Now on Friday'}, format='json')
        self.assertEqual(edited.status_code, 200)
        self.assertIsNotNone(edited.data['announcement']['updated_at'])

        seen = self.client_for(self.student).get('/api/announcements').data['announcements'][0]
        self.assertEqual((seen['title'], seen['content']), ('Exam week moved', 'Now on Friday'))
        self.assertIsNotNone(seen['updated_at'])

    def test_schedule_items_are_validated_and_shown_only_to_the_section(self):
        instructor = self.client_for(self.instructor)
        base = {'sectionId': self.section.id, 'day': 'Monday', 'subject': 'Web Systems 1', 'startTime': '08:00', 'endTime': '09:30'}
        self.assertEqual(instructor.post('/api/schedule', {**base, 'subject': ''}, format='json').status_code, 400)
        self.assertEqual(instructor.post('/api/schedule', {**base, 'day': 'Someday'}, format='json').status_code, 400)
        self.assertEqual(instructor.post('/api/schedule', {**base, 'sectionId': None}, format='json').status_code, 400)
        self.assertEqual(instructor.post('/api/schedule', {**base, 'sectionId': self.other_section.id}, format='json').status_code, 400)
        self.assertFalse(ScheduleItem.objects.exists())

        created = instructor.post('/api/schedule', base, format='json')
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['item']['day'], 'MONDAY')
        ScheduleItem.objects.create(day='FRIDAY', subject='Assembly')  # legacy item without a section

        items = self.client_for(self.student).get('/api/schedule').data['items']
        self.assertEqual(sorted(item['subject'] for item in items), ['Assembly', 'Web Systems 1'])
        outsider_items = self.client_for(self.other_student).get('/api/schedule').data['items']
        self.assertEqual([item['subject'] for item in outsider_items], ['Assembly'])

    def test_notes_are_private_to_their_owner(self):
        student = self.client_for(self.student)
        self.assertEqual(student.post('/api/notes', {'title': ''}, format='json').status_code, 400)
        note_id = student.post('/api/notes', {'title': 'Chapter 1', 'content': 'Summary'}, format='json').data['note']['id']

        outsider = self.client_for(self.other_student)
        self.assertEqual(outsider.get('/api/notes').data['notes'], [])
        self.assertEqual(outsider.delete(f'/api/notes/{note_id}').status_code, 404)
        self.assertTrue(Note.objects.filter(id=note_id).exists())

        self.assertEqual(outsider.patch(f'/api/notes/{note_id}', {'title': 'Hacked'}, format='json').status_code, 404)
        self.assertEqual(student.patch(f'/api/notes/{note_id}', {'title': ''}, format='json').status_code, 400)
        edited = student.patch(f'/api/notes/{note_id}', {'title': 'Chapter 1 (revised)', 'content': '<b>Updated</b>'}, format='json')
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(Note.objects.get(id=note_id).title, 'Chapter 1 (revised)')
        self.assertEqual(Note.objects.get(id=note_id).content, '<b>Updated</b>')

        self.assertEqual(student.delete(f'/api/notes/{note_id}').status_code, 200)


class AccessControlTests(StudyMateTestCase):
    def test_anonymous_requests_are_rejected(self):
        client = APIClient()
        for url in ('/api/me', '/api/assignments', '/api/notes', '/api/students', '/api/class-sections'):
            self.assertEqual(client.get(url).status_code, 401, url)

    def test_students_cannot_use_staff_or_admin_endpoints(self):
        student = self.client_for(self.student)
        self.assertEqual(student.get('/api/students').status_code, 403)
        self.assertEqual(student.get('/api/instructors').status_code, 403)
        self.assertEqual(student.get('/api/class-sections').status_code, 403)
        self.assertEqual(student.get('/api/instructor/classes').status_code, 403)
        self.assertEqual(self.post_assignment(client=student).status_code, 403)
        self.assertEqual(student.post('/api/announcements', {'title': 'x'}, format='json').status_code, 403)
        self.assertEqual(student.post('/api/schedule', {'day': 'Mon', 'subject': 'x'}, format='json').status_code, 403)
        self.assertEqual(student.patch(f'/api/students/{self.other_student.id}', {'status': 'inactive'}, format='json').status_code, 403)
        self.assertFalse(Announcement.objects.exists())
        self.assertFalse(ScheduleItem.objects.exists())

    def test_instructors_cannot_manage_accounts_or_sections(self):
        instructor = self.client_for(self.instructor)
        self.assertEqual(instructor.get('/api/students').status_code, 403)
        self.assertEqual(instructor.post('/api/class-sections', {}, format='json').status_code, 403)
        self.assertEqual(instructor.delete(f'/api/students/{self.student.id}').status_code, 403)
        self.assertEqual(instructor.post(f'/api/assignments/1/submission', {'response': 'x'}, format='multipart').status_code, 403)

    def test_registration_cannot_create_staff_accounts(self):
        response = APIClient().post('/api/register', {
            'fullName': 'Sneaky Person', 'studentId': 'TEST-S-9999',
            'email': 'sneaky@example.com', 'password': STRONG_PASSWORD, 'role': 'admin',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(User.objects.get(email='sneaky@example.com').role, 'student')


class StudentRegistrationTests(StudyMateTestCase):
    def register(self, **overrides):
        data = {
            'fullName': 'Rita Register', 'studentId': 'TEST-S-0500', 'email': 'Rita@Example.com',
            'password': STRONG_PASSWORD, 'course': 'BSIT-1', 'department': 'CCS',
        }
        data.update(overrides)
        return APIClient().post('/api/register', data, format='json')

    def test_student_can_create_an_account_and_log_in_with_student_id(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['user']['role'], 'student')
        self.assertNotIn('token', response.data)  # not signed in: they log in from the login page
        user = User.objects.get(email='rita@example.com')
        self.assertEqual((user.full_name, user.student_id, user.course, user.status),
                         ('Rita Register', 'TEST-S-0500', 'BSIT-1', 'active'))

        login = APIClient().post('/api/login', {'email': 'TEST-S-0500', 'password': STRONG_PASSWORD}, format='json')
        self.assertEqual(login.status_code, 200)

    def test_registration_validates_required_and_duplicate_fields(self):
        self.assertEqual(self.register(fullName='').status_code, 400)
        self.assertEqual(self.register(studentId='').status_code, 400)
        self.assertEqual(self.register(password='short').status_code, 400)
        self.assertEqual(self.register(password='password123').status_code, 400)   # too common
        self.assertEqual(self.register(password='2026050012').status_code, 400)    # numbers only
        self.assertEqual(self.register(email='not-an-email').status_code, 400)
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.register(email='new@example.com').status_code, 409)  # same Student ID
        self.assertEqual(self.register(studentId='TEST-S-0501').status_code, 409)    # same email


class SecurityHardeningTests(StudyMateTestCase):
    def test_password_change_logs_out_existing_tokens(self):
        client = APIClient()
        token = client.post('/api/login', {'email': 'student@example.com', 'password': PASSWORD}, format='json').data['token']
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(client.get('/api/me').status_code, 200)

        self.client_for(self.admin).patch(f'/api/students/{self.student.id}', {'password': 'a-new-password-1'}, format='json')
        self.assertEqual(client.get('/api/me').status_code, 401)

    def test_repeated_login_attempts_for_one_account_are_rate_limited(self):
        client = APIClient()
        for _ in range(10):
            client.post('/api/login', {'email': 'student@example.com', 'password': 'wrong'}, format='json')
        blocked = client.post('/api/login', {'email': 'student@example.com', 'password': PASSWORD}, format='json')
        self.assertEqual(blocked.status_code, 429)
        self.assertIn('error', blocked.data)
        # Other accounts on the same network are not affected.
        other = client.post('/api/login', {'email': 'other@example.com', 'password': PASSWORD}, format='json')
        self.assertEqual(other.status_code, 200)

    def test_schedule_color_and_long_titles_are_validated(self):
        instructor = self.client_for(self.instructor)
        bad_color = instructor.post('/api/schedule', {
            'day': 'MONDAY', 'subject': 'Math', 'sectionId': self.section.id, 'color': 'red" onclick="x',
        }, format='json')
        self.assertEqual(bad_color.status_code, 400)
        long_title = instructor.post('/api/announcements', {'title': 'x' * 256}, format='json')
        self.assertEqual(long_title.status_code, 400)
        notes = self.client_for(self.student)
        self.assertEqual(notes.post('/api/notes', {'title': '   '}, format='json').status_code, 400)


class CalendarFeedTests(StudyMateTestCase):
    def test_student_feed_contains_their_due_dates_and_weekly_classes_only(self):
        self.post_assignment(title='Essay', dueDate='2026-06-01T17:00')
        self.post_assignment(client=self.client_for(self.other_instructor), title='Ledger', sectionIds=[self.other_section.id])
        ScheduleItem.objects.create(created_by=self.instructor, class_section=self.section, day='TUESDAY',
                                    subject='Web Systems 1', start_time='1:00 PM', end_time='2:30 PM')

        link = self.client_for(self.student).get('/api/calendar/link')
        self.assertEqual(link.status_code, 200)
        self.assertIn('calendar.google.com', link.data['google_url'])
        self.assertEqual(link.data['class_count'], 1)
        self.post_assignment(title='Capstone', dueDate='2099-01-15')
        self.post_assignment(title='Old quiz', dueDate='2000-01-01')
        counts = self.client_for(self.student).get('/api/calendar/link').data
        from django.utils import timezone
        essay_upcoming = '2026-06-01T17:00' >= timezone.localdate().isoformat()
        self.assertEqual(counts['upcoming_due_count'], 1 + int(essay_upcoming))  # Capstone, not Old quiz

        feed = APIClient().get(link.data['download_url'])
        self.assertEqual(feed.status_code, 200)
        self.assertTrue(feed['Content-Type'].startswith('text/calendar'))
        body = feed.content.decode()
        self.assertIn('BEGIN:VCALENDAR', body)
        self.assertIn('SUMMARY:Due: Essay', body)
        self.assertIn('DTEND:20260601T170000', body)
        self.assertNotIn('Ledger', body)
        self.assertIn('RRULE:FREQ=WEEKLY;BYDAY=TU', body)
        self.assertRegex(body, r'DTSTART:\d{8}T130000')

    def test_reset_revokes_old_link_and_inactive_or_unknown_tokens_get_404(self):
        client = self.client_for(self.student)
        old = client.get('/api/calendar/link').data['download_url']
        new = client.post('/api/calendar/link').data['download_url']
        self.assertNotEqual(old, new)
        self.assertEqual(APIClient().get(old).status_code, 404)
        self.assertEqual(APIClient().get(new).status_code, 200)

        self.student.status = 'inactive'
        self.student.save()
        self.assertEqual(APIClient().get(new).status_code, 404)
        self.assertEqual(APIClient().get('/api/calendar/nope.ics').status_code, 404)
        self.assertEqual(self.client_for(self.admin).get('/api/calendar/link').status_code, 403)


@override_settings(EMAIL_NOTIFICATIONS_ASYNC=False, SITE_URL='https://studymate.example')
class EmailNotificationTests(StudyMateTestCase):
    """New assignments, announcements and due-date reminders are emailed to
    the right students, one personal email each, and only if they want them."""

    def post_and_send(self, send):
        # Emails go out after the database commit; run those callbacks now.
        with self.captureOnCommitCallbacks(execute=True):
            response = send()
        return response

    def test_new_assignment_emails_only_students_in_its_sections(self):
        response = self.post_and_send(lambda: self.post_assignment(
            title='Lab 3', content='Build a <form> page.', dueDate='2099-06-01T15:59:00Z'))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.student.email])
        self.assertEqual(message.subject, 'New assignment: Lab 3')
        self.assertIn('Hi Sam,', message.body)
        self.assertIn('Posted by Ina Teacher.', message.body)
        self.assertIn('Due Monday, Jun 1, 11:59 PM.', message.body)  # 15:59 UTC is 11:59 PM in Manila
        self.assertIn('http://testserver/assignments.html', message.body)
        html = message.alternatives[0][0]
        self.assertIn('Build a &lt;form&gt; page.', html)
        self.assertNotIn('<form>', html)

    def test_students_can_turn_emails_off_from_their_profile(self):
        student = self.client_for(self.student)
        self.assertTrue(student.get('/api/me').data['user']['email_notifications'])
        self.assertEqual(student.patch('/api/me', {'emailNotifications': 'no'}, format='json').status_code, 400)
        off = student.patch('/api/me', {'emailNotifications': False}, format='json')
        self.assertEqual(off.status_code, 200)
        self.assertFalse(off.data['user']['email_notifications'])
        self.assertEqual(off.data['user']['full_name'], 'Sam Student')  # other details untouched

        self.post_and_send(lambda: self.post_assignment())
        self.assertEqual(mail.outbox, [])

    def test_announcements_email_each_active_student_separately(self):
        User.objects.create_user(email='gone@example.com', password=PASSWORD, role='student', status='inactive')
        self.post_and_send(lambda: self.client_for(self.instructor).post(
            '/api/announcements', {'title': 'No classes <Friday>', 'content': 'Campus closed.'}, format='json'))
        recipients = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(recipients, [self.other_student.email, self.student.email])
        self.assertTrue(all(len(m.to) == 1 for m in mail.outbox))  # nobody sees other addresses
        self.assertEqual(mail.outbox[0].subject, 'Announcement: No classes <Friday>')
        self.assertIn('No classes &lt;Friday&gt;', mail.outbox[0].alternatives[0][0])

    def test_due_reminders_go_once_to_students_who_have_not_submitted(self):
        from datetime import timedelta
        from io import StringIO
        from django.core.management import call_command
        from django.utils import timezone

        soon = (timezone.now() + timedelta(hours=5)).strftime('%Y-%m-%dT%H:%M:%SZ')
        later = (timezone.now() + timedelta(days=3)).strftime('%Y-%m-%dT%H:%M:%SZ')
        self.post_assignment(title='Due soon', dueDate=soon)
        self.post_assignment(title='Due later', dueDate=later)
        classmate = User.objects.create_user(email='classmate@example.com', password=PASSWORD, role='student',
                                             full_name='Cara Mate')
        self.section.students.add(classmate)
        due_soon = Assignment.objects.get(title='Due soon')
        AssignmentSubmission.objects.create(assignment=due_soon, student=classmate, response='Done')
        mail.outbox.clear()

        call_command('send_due_reminders', stdout=StringIO())
        self.assertEqual([m.to for m in mail.outbox], [[self.student.email]])
        self.assertEqual(mail.outbox[0].subject, 'Due soon: Due soon')
        self.assertIn('https://studymate.example/assignments.html', mail.outbox[0].body)

        call_command('send_due_reminders', stdout=StringIO())  # running again sends nothing new
        self.assertEqual(len(mail.outbox), 1)

    def test_date_only_due_dates_read_as_end_of_that_day(self):
        from .emails import due_label
        self.assertEqual(due_label(Assignment(due_date='2026-12-06')), 'end of day, Sunday, Dec 6')
        self.assertEqual(due_label(Assignment(due_date='')), '')


class SeedDemoCommandTests(TestCase):
    def test_seed_demo_is_repeatable_and_scopes_data_to_sections(self):
        from io import StringIO
        from django.core.management import call_command
        with tempfile.TemporaryDirectory() as folder, override_settings(BASE_DIR=Path(folder)):
            call_command('seed_demo', stdout=StringIO())
            first_password_file = (Path(folder) / 'demo-accounts.txt').read_text(encoding='utf-8')
            call_command('seed_demo', stdout=StringIO())
            self.assertEqual((Path(folder) / 'demo-accounts.txt').read_text(encoding='utf-8'), first_password_file)

        self.assertEqual(User.objects.filter(email__endswith='@studymate.test').count(), 7)
        self.assertEqual(ClassSection.objects.count(), 2)
        self.assertEqual(Assignment.objects.count(), 3)
        self.assertEqual(ScheduleItem.objects.count(), 4)

        ana = APIClient()
        ana.force_authenticate(User.objects.get(student_id='TEST-S-0001'))
        titles = {a['title'] for a in ana.get('/api/assignments').data['assignments']}
        self.assertEqual(titles, {'Responsive Landing Page', 'Reflection: Forms and Validation'})
        self.assertEqual(len(ana.get('/api/schedule').data['items']), 2)
        self.assertEqual(ana.get('/api/notifications').data['unread_by_type'], {'announcement': 2, 'assignment': 2})
