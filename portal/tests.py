import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Assignment, AssignmentSubmission, User


class AssignmentSubmissionApiTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent.parent)
        media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.addCleanup(self.media_directory.cleanup)
        self.admin = User.objects.create_user(email='admin@example.com', password='password123', role='admin')
        self.student = User.objects.create_user(email='student@example.com', password='password123', role='student', full_name='Study Student')
        self.other_student = User.objects.create_user(email='other@example.com', password='password123', role='student')
        self.assignment = Assignment.objects.create(user=self.admin, title='Essay', content='Write a short essay.')
        self.client = APIClient()

    def test_student_can_submit_and_update_a_written_response(self):
        self.client.force_authenticate(self.student)
        url = f'/api/assignments/{self.assignment.id}/submission'

        first = self.client.post(url, {'response': 'My first answer'}, format='multipart')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data['submission']['response'], 'My first answer')

        second = self.client.post(url, {'response': 'My updated answer'}, format='multipart')
        self.assertEqual(second.status_code, 200)
        self.assertEqual(AssignmentSubmission.objects.filter(assignment=self.assignment, student=self.student).count(), 1)
        self.assertEqual(second.data['submission']['response'], 'My updated answer')

    def test_student_can_submit_a_file_and_admin_can_review_and_download_it(self):
        self.client.force_authenticate(self.student)
        uploaded = SimpleUploadedFile('essay.pdf', b'%PDF-1.4 sample', content_type='application/pdf')
        response = self.client.post(
            f'/api/assignments/{self.assignment.id}/submission',
            {'response': 'Please see the attached file.', 'file': uploaded},
            format='multipart',
        )
        self.assertEqual(response.status_code, 200)
        submission_id = response.data['submission']['id']

        self.client.force_authenticate(self.admin)
        reviewed = self.client.get(f'/api/assignments/{self.assignment.id}/submissions')
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(reviewed.data['submissions'][0]['student']['name'], 'Study Student')
        self.assertEqual(reviewed.data['submissions'][0]['file_name'], 'essay.pdf')

        download = self.client.get(f'/api/submissions/{submission_id}/file')
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b''.join(download.streaming_content), b'%PDF-1.4 sample')

    def test_students_cannot_review_or_download_another_students_submission(self):
        self.client.force_authenticate(self.student)
        uploaded = SimpleUploadedFile('essay.pdf', b'%PDF-1.4 sample', content_type='application/pdf')
        response = self.client.post(
            f'/api/assignments/{self.assignment.id}/submission',
            {'file': uploaded},
            format='multipart',
        )
        submission_id = response.data['submission']['id']

        self.client.force_authenticate(self.other_student)
        self.assertEqual(self.client.get(f'/api/assignments/{self.assignment.id}/submissions').status_code, 403)
        self.assertEqual(self.client.get(f'/api/submissions/{submission_id}/file').status_code, 404)

    def test_empty_and_unsupported_submissions_are_rejected(self):
        self.client.force_authenticate(self.student)
        url = f'/api/assignments/{self.assignment.id}/submission'
        self.assertEqual(self.client.post(url, {}, format='multipart').status_code, 400)

        unsupported = SimpleUploadedFile('script.exe', b'not allowed')
        invalid = self.client.post(url, {'file': unsupported}, format='multipart')
        self.assertEqual(invalid.status_code, 400)
