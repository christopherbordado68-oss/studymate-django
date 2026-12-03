import re
import secrets
import hashlib
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
import mimetypes
from urllib.parse import urlencode

from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from rest_framework.decorators import api_view, permission_classes, authentication_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User, Note, ClassSection, Assignment, AssignmentSubmission, Announcement, Notification, ScheduleItem
from .permissions import IsAdmin, IsInstructor
from .authentication import password_fingerprint
from .throttles import LoginThrottle, PasswordResetThrottle, SignupThrottle
from .deadlines import assignment_deadline, is_past_due
from . import emails

EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
HEX_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
# Notes can hold small pasted images, so allow more than plain text needs.
MAX_NOTE_CONTENT_CHARS = 5_000_000
MAX_TEXT_CHARS = 20_000


def site_url(request):
    """The address this visitor is using, for links in emails."""
    return request.build_absolute_uri('/').rstrip('/')


def clean_title(value, label='Title', max_length=255):
    """Return (clean_value, error_message). SQLite does not enforce
    CharField lengths, so the API checks them before saving."""
    value = str(value or '').strip()
    if not value:
        return None, f'{label} is required'
    if len(value) > max_length:
        return None, f'{label} must be {max_length} characters or fewer'
    return value, None


def is_valid_email(email):
    return bool(email and EMAIL_RE.match(email))


def make_token(user):
    refresh = RefreshToken.for_user(user)
    refresh['email'] = user.email
    refresh['role'] = user.role
    # Fingerprint of the current password (a keyed hash, not the password).
    # ActiveStudentJWTAuthentication rejects tokens whose fingerprint no
    # longer matches, so a password change or reset logs out old sessions.
    refresh['pwd'] = password_fingerprint(user)
    return str(refresh.access_token)


def password_problems(password, user):
    """Run Django's password validators; return one friendly message or None."""
    try:
        validate_password(password, user)
    except ValidationError as exc:
        return ' '.join(exc.messages)
    return None


def user_public(user):
    return {'id': user.id, 'email': user.email, 'role': user.role}


def serialize_student(u):
    return {
        'id': u.id,
        'full_name': u.full_name,
        'student_id': u.student_id,
        'email': u.email,
        'course': u.course,
        'department': u.department,
        'status': u.status,
        'created_at': u.created_at.isoformat(),
    }


def serialize_instructor(u):
    return {
        'id': u.id,
        'full_name': u.full_name,
        'instructor_id': u.instructor_id,
        'email': u.email,
        'course': u.course,
        'department': u.department,
        'status': u.status,
        'created_at': u.created_at.isoformat(),
    }


def serialize_note(n):
    return {
        'id': n.id, 'title': n.title, 'content': n.content,
        'category': n.category, 'created_at': n.created_at.isoformat(),
    }


def serialize_class_section(class_section):
    students = list(class_section.students.all())
    return {
        'id': class_section.id,
        'department': class_section.department,
        'course': class_section.course,
        'section': class_section.section,
        'subject': class_section.subject,
        'academic_year': class_section.academic_year,
        'label': f'{class_section.course} {class_section.section} · {class_section.subject}',
        'student_count': len(students),
        'student_ids': [student.id for student in students],
        'instructor': ({
            'id': class_section.instructor_id,
            'full_name': class_section.instructor.full_name,
            'email': class_section.instructor.email,
        } if class_section.instructor_id else None),
    }


def serialize_assignment(a):
    return {
        'id': a.id, 'title': a.title, 'content': a.content,
        'course_tag': a.course_tag, 'due_date': a.due_date,
        'is_past_due': is_past_due(a),
        'is_school_wide': a.is_school_wide,
        'target_sections': [serialize_class_section(section) for section in a.target_sections.all()],
        'created_at': a.created_at.isoformat(),
    }


def serialize_submission(submission):
    return {
        'id': submission.id,
        'response': submission.response,
        'file_name': Path(submission.file.name).name if submission.file else None,
        'has_file': bool(submission.file),
        'submitted_at': submission.submitted_at.isoformat(),
        'grade': float(submission.grade) if submission.grade is not None else None,
        'feedback': submission.feedback,
        'graded_at': submission.graded_at.isoformat() if submission.graded_at else None,
        'student': {
            'id': submission.student_id,
            'name': submission.student.full_name or submission.student.email,
            'email': submission.student.email,
            'student_id': submission.student.student_id,
        },
    }


def serialize_announcement(a):
    author = a.created_by
    return {
        'id': a.id, 'title': a.title, 'content': a.content,
        'created_at': a.created_at.isoformat(),
        'updated_at': a.updated_at.isoformat() if a.updated_at else None,
        'author': (author.full_name or 'Your instructor') if author else 'Your instructor',
    }


def serialize_schedule_item(s):
    return {
        'id': s.id, 'day': s.day, 'subject': s.subject,
        'start_time': s.start_time, 'end_time': s.end_time,
        'color': s.color, 'created_at': s.created_at.isoformat(),
        'section_id': s.class_section_id,
        'section_label': str(s.class_section) if s.class_section_id else None,
    }


# ---- Auth ----

@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([SignupThrottle])
def register(request):
    """Student self-registration from the student login page.

    The role is always forced to 'student' — staff accounts are only created
    by an admin (or the create_admin command).
    """
    data = request.data
    full_name = (data.get('fullName') or '').strip()
    student_id = (data.get('studentId') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    course = (data.get('course') or '').strip()
    department = (data.get('department') or '').strip()

    if not full_name or not student_id or not email or not password:
        return Response({'error': 'Full name, Student ID, email, and password are required'}, status=400)
    if len(full_name) > 255 or len(student_id) > 50 or len(course) > 100 or len(department) > 150:
        return Response({'error': 'One or more fields are too long'}, status=400)
    if '@' in student_id or ' ' in student_id:
        return Response({'error': 'Student ID cannot contain spaces or @'}, status=400)
    if not is_valid_email(email):
        return Response({'error': 'Enter a valid email address'}, status=400)
    if len(password) < 8:
        return Response({'error': 'Password must be at least 8 characters'}, status=400)
    if User.objects.filter(email=email).exists():
        return Response({'error': 'An account with that email already exists'}, status=status.HTTP_409_CONFLICT)
    if User.objects.filter(role='student', student_id=student_id).exists():
        return Response({'error': 'That Student ID is already registered'}, status=status.HTTP_409_CONFLICT)
    problem = password_problems(password, User(email=email, full_name=full_name, student_id=student_id))
    if problem:
        return Response({'error': problem}, status=400)

    user = User.objects.create_user(
        email=email, password=password, role='student', status='active',
        full_name=full_name, student_id=student_id,
        course=course or None, department=department or None,
    )
    # No token: new students sign in themselves from the login page.
    return Response({'user': user_public(user)}, status=201)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login(request):
    email = (request.data.get('email') or '').strip()
    password = request.data.get('password') or ''

    if not email or not password:
        return Response({'error': 'Email and password are required'}, status=400)

    # The login forms accept an email address, a Student ID, or an Instructor ID.
    if '@' in email:
        user = User.objects.filter(email=email.lower()).first()
    else:
        user = User.objects.filter(
            Q(role='student', student_id=email) | Q(role='instructor', instructor_id=email)
        ).first()
    if user is None:
        return Response({'error': 'Invalid email or password'}, status=401)

    if not user.check_password(password):
        return Response({'error': 'Invalid email or password'}, status=401)

    # The student status control in Manage Accounts must revoke access as soon
    # as an account is marked inactive. Admin accounts are not affected by this
    # student-only status flag.
    if user.role in ('student', 'instructor') and user.status != 'active':
        account_type = 'instructor' if user.role == 'instructor' else 'student'
        return Response({'error': f'This {account_type} account is inactive. Contact your administrator.'}, status=403)

    token = make_token(user)
    return Response({'token': token, 'user': user_public(user)})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetThrottle])
def forgot_password(request):
    email = (request.data.get('email') or '').strip()
    if not email:
        return Response({'error': 'Email is required'}, status=400)

    generic = {'message': 'If an account exists for that email, a reset link has been sent.'}
    from django.conf import settings

    # In production, do not create reset tokens that cannot be delivered.
    if not settings.DEBUG and not settings.SMTP_HOST:
        return Response(
            {'error': 'Password reset email is not configured. Please contact the administrator.'},
            status=503,
        )

    try:
        user = User.objects.get(email=email.lower())
    except User.DoesNotExist:
        if settings.DEBUG:
            return Response({'error': 'No account was found for that email. Check it and try again.'}, status=404)
        return Response(generic)

    raw_token = secrets.token_hex(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    expires = int(time.time() * 1000) + 60 * 60 * 1000  # 1 hour, epoch ms

    user.reset_token_hash = token_hash
    user.reset_token_expires = expires
    user.save(update_fields=['reset_token_hash', 'reset_token_expires'])

    query = urlencode({'token': raw_token, 'email': user.email})
    reset_link = request.build_absolute_uri(f'/reset-password.html?{query}')
    email_sent = False

    if settings.SMTP_HOST:
        try:
            sent_count = send_mail(
                subject='Reset your password',
                message=(
                    'Someone requested a password reset for your account.\n\n'
                    f'Reset link: {reset_link}\n\n'
                    "This link expires in 1 hour. If you didn't request this, you can ignore this email."
                ),
                from_email=None,
                recipient_list=[user.email],
                fail_silently=False,
            )
            if sent_count != 1:
                raise RuntimeError('The reset email was not accepted by the mail backend.')
            email_sent = True
        except Exception:
            user.reset_token_hash = None
            user.reset_token_expires = None
            user.save(update_fields=['reset_token_hash', 'reset_token_expires'])
            return Response(
                {'error': 'Could not send the reset email. Please try again later.'},
                status=503,
            )
    else:
        # Print a clean, unencoded link directly — Django's console email
        # backend applies quoted-printable encoding to the message body,
        # which mangles URLs (adds "=3D", wraps lines with "="), so we
        # bypass send_mail entirely here rather than print a broken link.
        print('\n=== PASSWORD RESET LINK (dev mode, no SMTP configured) ===')
        print(f'To: {user.email}')
        print(reset_link)
        print('============================================================\n')

    response_data = generic.copy()
    # Local development has no inbox configured by default. Show the one-time
    # link in the app only while DEBUG is enabled; production always emails it.
    if settings.DEBUG:
        response_data['resetUrl'] = reset_link
        response_data['emailSent'] = email_sent
    return Response(response_data)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetThrottle])
def reset_password(request):
    email = (request.data.get('email') or '').strip()
    token = request.data.get('token') or ''
    new_password = request.data.get('newPassword') or ''

    if not email or not token or not new_password:
        return Response({'error': 'Email, token, and new password are required'}, status=400)
    if len(new_password) < 8:
        return Response({'error': 'Password must be at least 8 characters'}, status=400)

    try:
        user = User.objects.get(email=email.lower())
    except User.DoesNotExist:
        return Response({'error': 'Invalid or expired reset link'}, status=400)

    if not user.reset_token_hash or not user.reset_token_expires:
        return Response({'error': 'Invalid or expired reset link'}, status=400)

    if int(time.time() * 1000) > user.reset_token_expires:
        return Response({'error': 'This reset link has expired. Request a new one.'}, status=400)

    token_hash = hashlib.sha256(token.encode()).hexdigest()
    if not secrets.compare_digest(token_hash, user.reset_token_hash):
        return Response({'error': 'Invalid or expired reset link'}, status=400)
    problem = password_problems(new_password, user)
    if problem:
        return Response({'error': problem}, status=400)

    user.set_password(new_password)
    user.reset_token_hash = None
    user.reset_token_expires = None
    user.save()

    return Response({'message': 'Password updated. You can now log in with your new password.'})


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def me(request):
    u = request.user
    if request.method == 'PATCH':
        full_name = request.data.get('fullName', u.full_name)
        email = (request.data.get('email', u.email) or '').strip().lower()
        if not email or not is_valid_email(email):
            return Response({'error': 'Enter a valid email address'}, status=400)
        if User.objects.exclude(id=u.id).filter(email=email).exists():
            return Response({'error': 'An account with that email already exists'}, status=409)
        full_name = (full_name or '').strip()
        if len(full_name) > 255:
            return Response({'error': 'Full name must be 255 characters or fewer'}, status=400)
        fields = ['full_name', 'email']
        # Students keep their own course and department up to date; Student ID stays with the admin.
        if u.role == 'student':
            course = (request.data.get('course', u.course) or '').strip()
            department = (request.data.get('department', u.department) or '').strip()
            if len(course) > 100 or len(department) > 150:
                return Response({'error': 'Course must be 100 characters or fewer and department 150 or fewer'}, status=400)
            u.course = course or None
            u.department = department or None
            fields += ['course', 'department']
            if 'emailNotifications' in request.data:
                wants = request.data.get('emailNotifications')
                if not isinstance(wants, bool):
                    return Response({'error': 'emailNotifications must be true or false'}, status=400)
                u.email_notifications = wants
                fields.append('email_notifications')
        u.full_name = full_name or None
        u.email = email
        u.save(update_fields=fields)

    return Response({'user': {
        'id': u.id, 'email': u.email, 'role': u.role, 'full_name': u.full_name,
        'student_id': u.student_id, 'course': u.course, 'department': u.department,
        'status': u.status, 'created_at': u.created_at.isoformat(),
        'email_notifications': u.email_notifications,
    }})


# ---- Admin: student management ----

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsAdmin])
def students_list_create(request):
    if request.method == 'GET':
        q = (request.query_params.get('q') or '').strip().lower()
        try:
            page = max(1, int(request.query_params.get('page', 1)))
        except ValueError:
            page = 1
        try:
            page_size = min(50, max(1, int(request.query_params.get('pageSize', 6))))
        except ValueError:
            page_size = 6

        qs = User.objects.filter(role='student')
        if q:
            qs = qs.filter(Q(full_name__icontains=q) | Q(student_id__icontains=q) | Q(email__icontains=q))

        total = qs.count()
        qs = qs.order_by('-created_at')[(page - 1) * page_size: (page - 1) * page_size + page_size]

        return Response({
            'students': [serialize_student(u) for u in qs],
            'total': total, 'page': page, 'pageSize': page_size,
        })

    # POST — create a student
    data = request.data
    full_name = data.get('fullName')
    student_id = data.get('studentId')
    email = (data.get('email') or '').strip()
    password = data.get('password') or ''
    course = data.get('course')
    department = data.get('department')

    if not full_name or not email or not password:
        return Response({'error': 'Full name, email, and password are required'}, status=400)
    if not is_valid_email(email):
        return Response({'error': 'Enter a valid email address'}, status=400)
    if len(password) < 8:
        return Response({'error': 'Password must be at least 8 characters'}, status=400)
    if User.objects.filter(email=email.lower()).exists():
        return Response({'error': 'An account with that email already exists'}, status=status.HTTP_409_CONFLICT)
    if student_id and User.objects.filter(student_id=student_id).exists():
        return Response({'error': 'That Student ID is already in use'}, status=status.HTTP_409_CONFLICT)

    student = User.objects.create_user(
        email=email.lower(), password=password, role='student', status='active',
        full_name=full_name, student_id=student_id or None,
        course=course or None, department=department or None,
    )
    return Response({'student': serialize_student(student)}, status=201)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsAdmin])
def instructors_list_create(request):
    if request.method == 'GET':
        q = (request.query_params.get('q') or '').strip().lower()
        try:
            page = max(1, int(request.query_params.get('page', 1)))
        except ValueError:
            page = 1
        try:
            page_size = min(50, max(1, int(request.query_params.get('pageSize', 8))))
        except ValueError:
            page_size = 8
        qs = User.objects.filter(role='instructor')
        if q:
            qs = qs.filter(Q(full_name__icontains=q) | Q(instructor_id__icontains=q) | Q(email__icontains=q))
        total = qs.count()
        qs = qs.order_by('-created_at')[(page - 1) * page_size:(page - 1) * page_size + page_size]
        return Response({'instructors': [serialize_instructor(u) for u in qs], 'total': total, 'page': page, 'pageSize': page_size})

    full_name = (request.data.get('fullName') or '').strip()
    instructor_id = (request.data.get('instructorId') or '').strip()
    email = (request.data.get('email') or '').strip().lower()
    password = request.data.get('password') or ''
    if not full_name or not email or not password:
        return Response({'error': 'Full name, email, and password are required'}, status=400)
    if not is_valid_email(email):
        return Response({'error': 'Enter a valid email address'}, status=400)
    if len(password) < 8:
        return Response({'error': 'Password must be at least 8 characters'}, status=400)
    if User.objects.filter(email=email).exists():
        return Response({'error': 'An account with that email already exists'}, status=409)
    if instructor_id and User.objects.filter(instructor_id=instructor_id).exists():
        return Response({'error': 'That Instructor ID is already in use'}, status=409)
    instructor = User.objects.create_user(
        email=email, password=password, role='instructor', status='active', full_name=full_name,
        instructor_id=instructor_id or None,
        course=(request.data.get('course') or '').strip() or None,
        department=(request.data.get('department') or '').strip() or None,
    )
    return Response({'instructor': serialize_instructor(instructor)}, status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, IsAdmin])
def instructor_detail(request, instructor_id):
    try:
        instructor = User.objects.get(id=instructor_id, role='instructor')
    except (User.DoesNotExist, ValueError):
        return Response({'error': 'Instructor not found'}, status=404)
    if request.method == 'DELETE':
        instructor.delete()
        return Response({'message': 'Instructor account deleted'})

    if 'fullName' in request.data:
        instructor.full_name = (request.data.get('fullName') or '').strip() or None
    if 'instructorId' in request.data:
        instructor_id_value = (request.data.get('instructorId') or '').strip() or None
        if instructor_id_value and User.objects.exclude(id=instructor.id).filter(instructor_id=instructor_id_value).exists():
            return Response({'error': 'That Instructor ID is already in use'}, status=409)
        instructor.instructor_id = instructor_id_value
    if 'email' in request.data:
        email = (request.data.get('email') or '').strip().lower()
        if not is_valid_email(email):
            return Response({'error': 'Enter a valid email address'}, status=400)
        if User.objects.exclude(id=instructor.id).filter(email=email).exists():
            return Response({'error': 'An account with that email already exists'}, status=409)
        instructor.email = email
    if 'course' in request.data:
        instructor.course = (request.data.get('course') or '').strip() or None
    if 'department' in request.data:
        instructor.department = (request.data.get('department') or '').strip() or None
    if request.data.get('password'):
        password = request.data.get('password')
        if len(password) < 8:
            return Response({'error': 'Password must be at least 8 characters'}, status=400)
        instructor.set_password(password)
    if 'status' in request.data:
        if request.data['status'] not in ('active', 'inactive'):
            return Response({'error': "Status must be 'active' or 'inactive'"}, status=400)
        instructor.status = request.data['status']
    instructor.save()
    return Response({'instructor': serialize_instructor(instructor)})


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, IsAdmin])
def student_detail(request, student_id):
    try:
        student = User.objects.get(id=student_id, role='student')
    except (User.DoesNotExist, ValueError):
        return Response({'error': 'Student not found'}, status=404)

    if request.method == 'DELETE':
        student.delete()  # CASCADE removes their notes/assignments too
        return Response({'message': 'Student account deleted'})

    data = request.data
    if 'fullName' in data:
        student.full_name = (data.get('fullName') or '').strip() or None
    if 'studentId' in data:
        student_id_value = (data.get('studentId') or '').strip() or None
        if student_id_value and User.objects.exclude(id=student.id).filter(student_id=student_id_value).exists():
            return Response({'error': 'That Student ID is already in use'}, status=409)
        student.student_id = student_id_value
    if 'email' in data:
        email = (data.get('email') or '').strip().lower()
        if not is_valid_email(email):
            return Response({'error': 'Enter a valid email address'}, status=400)
        if User.objects.exclude(id=student.id).filter(email=email).exists():
            return Response({'error': 'An account with that email already exists'}, status=409)
        student.email = email
    if 'course' in data:
        student.course = (data.get('course') or '').strip() or None
    if 'department' in data:
        student.department = (data.get('department') or '').strip() or None
    if data.get('password'):
        password = data['password']
        if len(password) < 8:
            return Response({'error': 'Password must be at least 8 characters'}, status=400)
        student.set_password(password)
    if 'status' in data:
        if data['status'] not in ('active', 'inactive'):
            return Response({'error': "Status must be 'active' or 'inactive'"}, status=400)
        student.status = data['status']

    student.save()
    return Response({'student': serialize_student(student)})


# ---- Notes ----

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def notes_list_create(request):
    if request.method == 'GET':
        notes = Note.objects.filter(user=request.user)
        return Response({'notes': [serialize_note(n) for n in notes]})

    title, error = clean_title(request.data.get('title'))
    if error:
        return Response({'error': error}, status=400)
    content = str(request.data.get('content') or '')
    if len(content) > MAX_NOTE_CONTENT_CHARS:
        return Response({'error': 'This note is too large to save. Try removing or shrinking images.'}, status=400)
    note = Note.objects.create(
        user=request.user, title=title, content=content,
        category=((request.data.get('category') or '').strip() or 'General')[:100],
    )
    return Response({'note': serialize_note(note)}, status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def note_detail(request, note_id):
    try:
        note = Note.objects.get(id=note_id, user=request.user)
    except (Note.DoesNotExist, ValueError):
        return Response({'error': 'Note not found'}, status=404)
    if request.method == 'DELETE':
        note.delete()
        return Response({'message': 'Note deleted'})

    if 'title' in request.data:
        title = (request.data.get('title') or '').strip()
        if not title:
            return Response({'error': 'Title is required'}, status=400)
        if len(title) > 255:
            return Response({'error': 'Title must be 255 characters or fewer'}, status=400)
        note.title = title
    if 'content' in request.data:
        content = str(request.data.get('content') or '')
        if len(content) > MAX_NOTE_CONTENT_CHARS:
            return Response({'error': 'This note is too large to save. Try removing or shrinking images.'}, status=400)
        note.content = content
    if 'category' in request.data:
        note.category = ((request.data.get('category') or '').strip() or 'General')[:100]
    note.save()
    return Response({'note': serialize_note(note)})


# ---- Assignments ----

@api_view(['GET'])
@permission_classes([IsAuthenticated, IsInstructor])
def instructor_class_sections(request):
    sections = ClassSection.objects.filter(instructor=request.user).select_related('instructor').prefetch_related('students')
    return Response({'classes': [serialize_class_section(section) for section in sections]})


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsAdmin])
def admin_class_sections(request):
    if request.method == 'GET':
        sections = ClassSection.objects.select_related('instructor').prefetch_related('students')
        instructors = User.objects.filter(role='instructor', status='active', is_active=True).order_by('full_name', 'email')
        students = User.objects.filter(role='student', status='active', is_active=True).order_by('full_name', 'email')
        return Response({
            'classes': [serialize_class_section(section) for section in sections],
            'instructors': [
                {'id': user.id, 'full_name': user.full_name, 'email': user.email, 'department': user.department}
                for user in instructors
            ],
            'students': [
                {
                    'id': user.id, 'full_name': user.full_name, 'email': user.email,
                    'student_id': user.student_id, 'course': user.course, 'department': user.department,
                }
                for user in students
            ],
        })

    return _save_class_section(request, None)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, IsAdmin])
def admin_class_section_detail(request, section_id):
    try:
        section = ClassSection.objects.get(pk=section_id)
    except (ClassSection.DoesNotExist, ValueError):
        return Response({'error': 'Class section not found'}, status=404)

    if request.method == 'DELETE':
        if section.assignments.exists():
            return Response({
                'error': 'This section has assignments linked to it. Keep the section so students can still access those assignments.'
            }, status=409)
        section.delete()
        return Response({'message': 'Class section deleted'})

    return _save_class_section(request, section)


def _save_class_section(request, section):
    data = request.data
    current = section
    values = {}
    fields = {
        'department': ('department', 150),
        'course': ('course', 100),
        'section': ('section', 80),
        'subject': ('subject', 150),
        'academicYear': ('academic_year', 20),
    }
    for input_name, (model_name, max_length) in fields.items():
        if input_name not in data and current:
            value = getattr(current, model_name)
        else:
            raw_value = data.get(input_name) or ''
            if not isinstance(raw_value, str):
                return Response({'error': f'{input_name} must be text'}, status=400)
            value = raw_value.strip()
        if model_name != 'academic_year' and not value:
            return Response({'error': f'{input_name} is required'}, status=400)
        if len(value) > max_length:
            return Response({'error': f'{input_name} must be {max_length} characters or fewer'}, status=400)
        values[model_name] = value

    instructor_id = data.get('instructorId', current.instructor_id if current else None)
    if instructor_id in ('', None):
        instructor = None
    else:
        try:
            instructor = User.objects.get(pk=int(instructor_id), role='instructor', status='active', is_active=True)
        except (User.DoesNotExist, ValueError, TypeError):
            return Response({'error': 'Choose an active instructor'}, status=400)

    student_ids = data.get('studentIds', None if current else [])
    students = None
    if student_ids is not None:
        if not isinstance(student_ids, list):
            return Response({'error': 'Student roster must be a list'}, status=400)
        try:
            normalized_ids = {int(student_id) for student_id in student_ids}
        except (ValueError, TypeError):
            return Response({'error': 'The student roster contains an invalid account'}, status=400)
        students = User.objects.filter(
            id__in=normalized_ids, role='student', status='active', is_active=True,
        )
        if students.count() != len(normalized_ids):
            return Response({'error': 'The roster can only include active student accounts'}, status=400)

    duplicate = ClassSection.objects.filter(
        academic_year=values['academic_year'], department=values['department'],
        course=values['course'], section=values['section'], subject=values['subject'],
    )
    if current:
        duplicate = duplicate.exclude(pk=current.pk)
    if duplicate.exists():
        return Response({'error': 'A section with this course, section, subject, and academic year already exists'}, status=409)

    try:
        with transaction.atomic():
            if current is None:
                current = ClassSection.objects.create(**values, instructor=instructor)
            else:
                for field, value in values.items():
                    setattr(current, field, value)
                current.instructor = instructor
                current.save()
            if students is not None:
                current.students.set(students)
    except IntegrityError:
        return Response({'error': 'A matching class section already exists'}, status=409)

    current = ClassSection.objects.select_related('instructor').prefetch_related('students').get(pk=current.pk)
    return Response({'class': serialize_class_section(current)}, status=201 if request.method == 'POST' else 200)

def visible_assignments(user):
    """Assignments a student or instructor should see, or None for other roles."""
    # Official staff assignments are visible to students. Staff only see
    # assignments they own in their management view.
    if user.role == 'student':
        return Assignment.objects.filter(user__role__in=('admin', 'instructor')).filter(
            Q(is_school_wide=True) | Q(target_sections__students=user)
        ).distinct()
    if user.role == 'instructor':
        return Assignment.objects.filter(user=user)
    return None


def visible_schedule_items(user):
    """Schedule items a student or instructor should see, or None for other roles."""
    if user.role == 'student':
        return ScheduleItem.objects.filter(
            Q(class_section__isnull=True) | Q(class_section__students=user)
        ).distinct().select_related('class_section')
    if user.role == 'instructor':
        return ScheduleItem.objects.filter(created_by=user).select_related('class_section')
    return None


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def assignments_list_create(request):
    if request.method == 'GET':
        items = visible_assignments(request.user)
        if items is None:
            return Response({'error': 'Student or instructor access required'}, status=403)
        items = items.prefetch_related('target_sections', 'target_sections__students')
        own_submissions = {
            item.assignment_id: item
            for item in AssignmentSubmission.objects.filter(student=request.user, assignment__in=items)
        }
        assignments = []
        for item in items:
            serialized = serialize_assignment(item)
            own = own_submissions.get(item.id)
            serialized['submission'] = serialize_submission(own) if own else None
            assignments.append(serialized)
        return Response({'assignments': assignments})

    if not IsInstructor().has_permission(request, None):
        return Response({'error': 'Instructor access required'}, status=403)

    title, error = clean_title(request.data.get('title'))
    if error:
        return Response({'error': error}, status=400)
    if len(str(request.data.get('content') or '')) > MAX_TEXT_CHARS:
        return Response({'error': f'Instructions must be {MAX_TEXT_CHARS:,} characters or fewer'}, status=400)
    raw_section_ids = request.data.get('sectionIds')
    if not isinstance(raw_section_ids, list) or not raw_section_ids:
        return Response({'error': 'Choose at least one class section for this assignment.'}, status=400)
    try:
        section_ids = {int(section_id) for section_id in raw_section_ids}
    except (TypeError, ValueError):
        return Response({'error': 'One or more selected class sections are invalid.'}, status=400)
    sections = list(ClassSection.objects.filter(id__in=section_ids, instructor=request.user))
    if not section_ids or len(sections) != len(section_ids):
        return Response({'error': 'Choose only class sections assigned to your account.'}, status=400)

    subjects = {section.subject.strip() for section in sections if section.subject.strip()}
    course_tag = next(iter(subjects)) if len(subjects) == 1 else ('Multiple subjects' if subjects else None)
    if course_tag and len(course_tag) > 100:
        course_tag = None
    assignment = Assignment.objects.create(
        user=request.user, title=title,
        content=request.data.get('content') or '',
        course_tag=course_tag,
        due_date=request.data.get('dueDate') or None,
    )
    assignment.target_sections.set(sections)
    recipients = User.objects.filter(
        role='student', status='active', class_sections__in=sections,
    ).distinct()
    Notification.objects.bulk_create([
        Notification(user=student, notification_type='assignment', object_id=assignment.id, title=assignment.title)
        for student in recipients
    ])
    emails.send_after_commit(emails.new_assignment_messages(
        assignment, emails.recipients(recipients), site_url(request),
    ))
    return Response({'assignment': serialize_assignment(assignment)}, status=201)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated, IsInstructor])
def assignment_detail(request, assignment_id):
    try:
        assignment = Assignment.objects.get(id=assignment_id, user=request.user)
    except (Assignment.DoesNotExist, ValueError):
        return Response({'error': 'Assignment not found'}, status=404)
    assignment.delete()
    return Response({'message': 'Assignment deleted'})


LOCKED_SUBMISSION_ERROR = 'The due date has passed, so this submission is locked and can no longer be changed or unsubmitted.'
GRADED_SUBMISSION_ERROR = 'This submission has been graded, so it is locked and can no longer be changed or unsubmitted.'


@api_view(['GET', 'POST', 'DELETE'])
@permission_classes([IsAuthenticated])
def assignment_submission(request, assignment_id):
    if request.user.role != 'student':
        return Response({'error': 'Student access required'}, status=403)
    try:
        assignment = Assignment.objects.filter(
            id=assignment_id,
            user__role__in=('admin', 'instructor'),
        ).filter(
            Q(is_school_wide=True) | Q(target_sections__students=request.user)
        ).distinct().get()
    except (Assignment.DoesNotExist, ValueError):
        return Response({'error': 'Assignment not found'}, status=404)

    submission = AssignmentSubmission.objects.filter(assignment=assignment, student=request.user).first()
    if request.method == 'GET':
        return Response({'submission': serialize_submission(submission) if submission else None})

    # Work that was handed in stays as it is once it has been graded or the
    # due date has passed. (A first, late submission is still accepted.)
    if submission is not None and submission.grade is not None:
        return Response({'error': GRADED_SUBMISSION_ERROR}, status=403)
    if submission is not None and is_past_due(assignment):
        return Response({'error': LOCKED_SUBMISSION_ERROR}, status=403)

    if request.method == 'DELETE':
        if submission is None:
            return Response({'error': 'You have not submitted this assignment.'}, status=404)
        if submission.file:
            submission.file.delete(save=False)
        submission.delete()
        return Response({'message': 'Submission withdrawn. You can submit again before the due date.'})

    response_text = (request.data.get('response') or '').strip()
    uploaded_file = request.FILES.get('file')
    if uploaded_file:
        allowed_extensions = {'.pdf', '.doc', '.docx', '.txt', '.png', '.jpg', '.jpeg'}
        extension = Path(uploaded_file.name).suffix.lower()
        if extension not in allowed_extensions:
            return Response({'error': 'Upload a PDF, Word document, text file, or image.'}, status=400)
        if uploaded_file.size > 10 * 1024 * 1024:
            return Response({'error': 'Files must be 10 MB or smaller.'}, status=400)

    if not response_text and not uploaded_file and not (submission and submission.file):
        return Response({'error': 'Write a response or attach a file before submitting.'}, status=400)

    if submission is None:
        submission = AssignmentSubmission(assignment=assignment, student=request.user)
    submission.response = response_text
    # Graded work is locked above, so this only resets an ungraded review.
    submission.grade = None
    submission.feedback = ''
    submission.graded_at = None
    if uploaded_file:
        if submission.file:
            submission.file.delete(save=False)
        submission.file = uploaded_file
    submission.save()
    return Response({'submission': serialize_submission(submission)}, status=200)


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsInstructor])
def assignment_submissions(request, assignment_id):
    try:
        assignment = Assignment.objects.get(id=assignment_id, user=request.user)
    except (Assignment.DoesNotExist, ValueError):
        return Response({'error': 'Assignment not found'}, status=404)
    items = AssignmentSubmission.objects.filter(assignment=assignment).select_related('student')
    return Response({
        'assignment': serialize_assignment(assignment),
        'submissions': [serialize_submission(item) for item in items],
    })


@api_view(['PATCH'])
@permission_classes([IsAuthenticated, IsInstructor])
def assignment_submission_review(request, submission_id):
    try:
        submission = AssignmentSubmission.objects.select_related('assignment').get(
            id=submission_id,
            assignment__user=request.user,
        )
    except (AssignmentSubmission.DoesNotExist, ValueError):
        return Response({'error': 'Submission not found'}, status=404)

    try:
        grade = Decimal(str(request.data.get('grade', '')).strip())
    except (InvalidOperation, ValueError):
        return Response({'error': 'Enter a grade from 0 to 100'}, status=400)
    if not grade.is_finite() or grade < 0 or grade > 100:
        return Response({'error': 'Enter a grade from 0 to 100'}, status=400)
    if grade.as_tuple().exponent < -2:
        return Response({'error': 'Use no more than two decimal places'}, status=400)

    submission.grade = grade
    submission.feedback = (request.data.get('feedback') or '').strip()
    submission.graded_at = timezone.now()
    submission.save(update_fields=['grade', 'feedback', 'graded_at'])
    return Response({'submission': serialize_submission(submission)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def assignment_submission_file(request, submission_id):
    try:
        submission = AssignmentSubmission.objects.select_related('assignment', 'assignment__user', 'student').get(id=submission_id)
    except (AssignmentSubmission.DoesNotExist, ValueError):
        return Response({'error': 'Submission not found'}, status=404)

    is_owner = submission.student_id == request.user.id
    is_assignment_staff = request.user.role == 'instructor' and submission.assignment.user_id == request.user.id
    if not (is_owner or is_assignment_staff):
        return Response({'error': 'Submission not found'}, status=404)
    if not submission.file:
        return Response({'error': 'No file attached'}, status=404)

    content_type = mimetypes.guess_type(submission.file.name)[0] or 'application/octet-stream'
    return FileResponse(submission.file.open('rb'), as_attachment=False, filename=Path(submission.file.name).name, content_type=content_type)


# ---- Announcements ----

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def announcements_list_create(request):
    if request.method == 'GET':
        if request.user.role == 'student':
            items = Announcement.objects.select_related('created_by')
        elif request.user.role == 'instructor':
            items = Announcement.objects.filter(created_by=request.user).select_related('created_by')
        else:
            return Response({'error': 'Student or instructor access required'}, status=403)
        return Response({'announcements': [serialize_announcement(a) for a in items]})

    if not IsInstructor().has_permission(request, None):
        return Response({'error': 'Instructor access required'}, status=403)

    title, error = clean_title(request.data.get('title'))
    if error:
        return Response({'error': error}, status=400)
    if len(str(request.data.get('content') or '')) > MAX_TEXT_CHARS:
        return Response({'error': f'Announcement text must be {MAX_TEXT_CHARS:,} characters or fewer'}, status=400)
    a = Announcement.objects.create(created_by=request.user, title=title, content=request.data.get('content') or '')
    Notification.objects.bulk_create([
        Notification(user=student, notification_type='announcement', object_id=a.id, title=a.title)
        for student in User.objects.filter(role='student', status='active')
    ])
    emails.send_after_commit(emails.new_announcement_messages(
        a, emails.recipients(User.objects.all()), site_url(request),
    ))
    return Response({'announcement': serialize_announcement(a)}, status=201)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, IsInstructor])
def announcement_detail(request, announcement_id):
    try:
        a = Announcement.objects.get(id=announcement_id, created_by=request.user)
    except (Announcement.DoesNotExist, ValueError):
        return Response({'error': 'Announcement not found'}, status=404)

    if request.method == 'PATCH':
        if 'title' in request.data:
            title, error = clean_title(request.data.get('title'))
            if error:
                return Response({'error': error}, status=400)
            a.title = title
        if 'content' in request.data:
            content = str(request.data.get('content') or '')
            if len(content) > MAX_TEXT_CHARS:
                return Response({'error': f'Announcement text must be {MAX_TEXT_CHARS:,} characters or fewer'}, status=400)
            a.content = content
        a.updated_at = timezone.now()
        a.save(update_fields=['title', 'content', 'updated_at'])
        return Response({'announcement': serialize_announcement(a)})

    a.delete()
    return Response({'message': 'Announcement deleted'})


# ---- Student notifications ----

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def notifications(request):
    if request.user.role != 'student':
        return Response({'error': 'Student access required'}, status=403)

    items = Notification.objects.filter(user=request.user)
    if request.method == 'GET':
        unread = items.filter(read_at__isnull=True)
        return Response({
            'unread_count': unread.count(),
            'unread_by_type': {
                'announcement': unread.filter(notification_type='announcement').count(),
                'assignment': unread.filter(notification_type='assignment').count(),
            },
            'notifications': [{
                'id': item.id,
                'type': item.notification_type,
                'title': item.title,
                'object_id': item.object_id,
                'created_at': item.created_at.isoformat(),
                'read': item.read_at is not None,
            } for item in items[:30]],
        })

    notification_type = request.data.get('type')
    if notification_type not in ('announcement', 'assignment'):
        return Response({'error': 'A valid notification type is required'}, status=400)
    items.filter(notification_type=notification_type, read_at__isnull=True).update(read_at=timezone.now())
    return Response({'message': 'Notifications marked as read'})


# ---- Class schedule ----

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def schedule_list_create(request):
    if request.method == 'GET':
        items = visible_schedule_items(request.user)
        if items is None:
            return Response({'error': 'Student or instructor access required'}, status=403)
        return Response({'items': [serialize_schedule_item(s) for s in items]})

    if not IsInstructor().has_permission(request, None):
        return Response({'error': 'Instructor access required'}, status=403)

    day = (request.data.get('day') or '').strip().upper()
    subject = (request.data.get('subject') or '').strip()
    if not day or not subject:
        return Response({'error': 'Day and subject are required'}, status=400)
    if day not in ('MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY', 'SUNDAY'):
        return Response({'error': 'Choose a day from Monday to Sunday'}, status=400)
    if len(subject) > 255:
        return Response({'error': 'Subject must be 255 characters or fewer'}, status=400)
    # The color is placed into page styles, so only accept a plain #RRGGBB value.
    color = (request.data.get('color') or '#773dbe').strip()
    if not HEX_COLOR_RE.match(color):
        return Response({'error': 'Choose a color like #773dbe'}, status=400)
    try:
        section = ClassSection.objects.get(pk=int(request.data.get('sectionId')), instructor=request.user)
    except (ClassSection.DoesNotExist, TypeError, ValueError):
        return Response({'error': 'Choose one of your class sections for this schedule item'}, status=400)
    item = ScheduleItem.objects.create(
        created_by=request.user, class_section=section,
        day=day, subject=subject,
        start_time=request.data.get('startTime') or None,
        end_time=request.data.get('endTime') or None,
        color=color,
    )
    return Response({'item': serialize_schedule_item(item)}, status=201)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated, IsInstructor])
def schedule_detail(request, item_id):
    try:
        item = ScheduleItem.objects.get(id=item_id, created_by=request.user)
    except (ScheduleItem.DoesNotExist, ValueError):
        return Response({'error': 'Schedule item not found'}, status=404)
    item.delete()
    return Response({'message': 'Schedule item deleted'})


# ---- Calendar integration (Google Calendar / Outlook / Apple Calendar) ----

def _calendar_links(request, user):
    feed_path = f'/api/calendar/{user.calendar_token}.ics'
    feed_url = request.build_absolute_uri(feed_path)
    webcal_url = 'webcal://' + feed_url.split('://', 1)[1]
    today = timezone.localdate().isoformat()
    return {
        'class_count': visible_schedule_items(user).count(),
        # Due dates are stored as ISO strings, so string comparison orders them by date.
        'upcoming_due_count': visible_assignments(user).filter(due_date__gte=today).count(),
        'feed_url': feed_url,
        'webcal_url': webcal_url,
        'download_url': f'{feed_path}?download=1',
        'google_url': 'https://calendar.google.com/calendar/r?' + urlencode({'cid': webcal_url}),
        'outlook_url': 'https://outlook.live.com/calendar/0/addfromweb?' + urlencode({'url': feed_url, 'name': 'Study Mate'}),
    }


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def calendar_link(request):
    """GET returns the user's private calendar links; POST issues a new secret
    (revoking any link that was shared before)."""
    user = request.user
    if user.role not in ('student', 'instructor'):
        return Response({'error': 'Student or instructor access required'}, status=403)
    if request.method == 'POST' or not user.calendar_token:
        user.calendar_token = secrets.token_urlsafe(32)
        user.save(update_fields=['calendar_token'])
    return Response(_calendar_links(request, user))


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def calendar_feed(request, token):
    from django.http import HttpResponse
    from .calendar_feed import build_calendar

    user = User.objects.filter(calendar_token=token).first() if token else None
    if user is None or user.role not in ('student', 'instructor') or user.status != 'active':
        return Response({'error': 'Calendar not found'}, status=404)
    assignments = visible_assignments(user).exclude(due_date__isnull=True).exclude(due_date='')
    body = build_calendar(user, assignments, visible_schedule_items(user))
    response = HttpResponse(body, content_type='text/calendar; charset=utf-8')
    response['Cache-Control'] = 'private, max-age=300'
    if request.query_params.get('download'):
        response['Content-Disposition'] = 'attachment; filename="studymate-calendar.ics"'
    return response
