from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Users must have an email address')
        email = email.lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        # Lets `python manage.py createsuperuser` work too, mapped onto our
        # own admin role so Django's built-in admin panel also treats them
        # as an app-level admin.
        extra_fields.setdefault('role', 'admin')
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    ROLE_CHOICES = [('student', 'student'), ('admin', 'admin'), ('instructor', 'instructor')]
    STATUS_CHOICES = [('active', 'active'), ('inactive', 'inactive')]

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=255, blank=True, null=True)
    student_id = models.CharField(max_length=50, blank=True, null=True)
    instructor_id = models.CharField(max_length=50, blank=True, null=True)
    course = models.CharField(max_length=100, blank=True, null=True)
    department = models.CharField(max_length=150, blank=True, null=True)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='student')
    # App-level active/inactive flag shown in Student Status — separate from
    # Django's own is_active (which we always keep True; it just gates login).
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='active')

    reset_token_hash = models.CharField(max_length=128, blank=True, null=True)
    reset_token_expires = models.BigIntegerField(blank=True, null=True)
    # Secret for the read-only calendar feed (.ics). Calendar apps cannot send
    # a Bearer token, so the feed URL itself carries this random value.
    calendar_token = models.CharField(max_length=64, unique=True, blank=True, null=True)
    # Students can turn off emails about new work, announcements and due dates.
    email_notifications = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class Note(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notes')
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True, default='')
    category = models.CharField(max_length=100, blank=True, default='General')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ClassSection(models.Model):
    department = models.CharField(max_length=150)
    course = models.CharField(max_length=100)
    section = models.CharField(max_length=80)
    subject = models.CharField(max_length=150)
    academic_year = models.CharField(max_length=20, blank=True, default='')
    instructor = models.ForeignKey(
        User, on_delete=models.SET_NULL, blank=True, null=True,
        related_name='teaching_sections',
    )
    students = models.ManyToManyField(User, blank=True, related_name='class_sections')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['department', 'course', 'section', 'subject']
        constraints = [
            models.UniqueConstraint(
                fields=['academic_year', 'department', 'course', 'section', 'subject'],
                name='unique_subject_section_per_school_year',
            ),
        ]

    def __str__(self):
        year = f' · {self.academic_year}' if self.academic_year else ''
        return f'{self.course} {self.section} · {self.subject}{year}'


class Assignment(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assignments')
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True, default='')
    course_tag = models.CharField(max_length=100, blank=True, null=True)
    due_date = models.CharField(max_length=50, blank=True, null=True)
    is_school_wide = models.BooleanField(default=False)
    target_sections = models.ManyToManyField(ClassSection, blank=True, related_name='assignments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['due_date', '-created_at']


class AssignmentSubmission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assignment_submissions')
    response = models.TextField(blank=True, default='')
    file = models.FileField(upload_to='assignment_submissions/%Y/%m/', blank=True, null=True)
    submitted_at = models.DateTimeField(auto_now=True)
    grade = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    feedback = models.TextField(blank=True, default='')
    graded_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-submitted_at']
        constraints = [
            models.UniqueConstraint(fields=['assignment', 'student'], name='unique_student_assignment_submission'),
        ]

    def __str__(self):
        return f'{self.student.email} — {self.assignment.title}'


class DueReminder(models.Model):
    """Records that a student was emailed a due-date reminder, so the
    reminder command never sends the same one twice."""
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='due_reminders')
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='due_reminders')
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['assignment', 'student'], name='unique_due_reminder'),
        ]


class Announcement(models.Model):
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True, related_name='announcements')
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(blank=True, null=True)  # set only when an instructor edits it

    class Meta:
        ordering = ['-created_at']


class Notification(models.Model):
    TYPE_CHOICES = [('announcement', 'announcement'), ('assignment', 'assignment')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    object_id = models.PositiveBigIntegerField()
    title = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']


class ScheduleItem(models.Model):
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True, related_name='schedule_items')
    # Items without a section predate section targeting and stay visible to all students.
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, blank=True, null=True, related_name='schedule_items',
    )
    day = models.CharField(max_length=20)
    subject = models.CharField(max_length=255)
    start_time = models.CharField(max_length=30, blank=True, null=True)
    end_time = models.CharField(max_length=30, blank=True, null=True)
    color = models.CharField(max_length=20, default='#773dbe')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
