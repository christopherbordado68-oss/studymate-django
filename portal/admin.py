from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Note, ClassSection, Assignment, AssignmentSubmission, Announcement, Notification, ScheduleItem

class UserAdmin(BaseUserAdmin):
    model = User
    list_display = ('email', 'full_name', 'role', 'status', 'student_id', 'created_at')
    list_filter = ('role', 'status')
    search_fields = ('email', 'full_name', 'student_id')
    ordering = ('-created_at',)
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Profile', {'fields': ('full_name', 'student_id', 'course', 'department')}),
        ('Access', {'fields': ('role', 'status', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
    )
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('email', 'password1', 'password2', 'role')}),
    )


admin.site.register(User, UserAdmin)
admin.site.register(Note)


@admin.register(ClassSection)
class ClassSectionAdmin(admin.ModelAdmin):
    list_display = ('course', 'section', 'subject', 'department', 'academic_year', 'instructor')
    list_filter = ('department', 'course', 'academic_year')
    search_fields = ('course', 'section', 'subject', 'department', 'academic_year', 'instructor__email', 'instructor__full_name')
    filter_horizontal = ('students',)
    ordering = ('department', 'course', 'section', 'subject')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'instructor':
            kwargs['queryset'] = User.objects.filter(role='instructor').order_by('full_name', 'email')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == 'students':
            kwargs['queryset'] = User.objects.filter(role='student').order_by('full_name', 'email')
        return super().formfield_for_manytomany(db_field, request, **kwargs)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'course_tag', 'is_school_wide', 'created_at')
    list_filter = ('is_school_wide', 'created_at')
    search_fields = ('title', 'course_tag', 'user__email', 'user__full_name')
    filter_horizontal = ('target_sections',)

    def save_model(self, request, obj, form, change):
        is_new = obj.pk is None
        was_school_wide = (
            Assignment.objects.filter(pk=obj.pk).values_list('is_school_wide', flat=True).first()
            if change else False
        )
        super().save_model(request, obj, form, change)
        obj._notify_assignment_recipients = is_new or (obj.is_school_wide and not was_school_wide)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        assignment = form.instance
        if not getattr(assignment, '_notify_assignment_recipients', False):
            return
        recipients = User.objects.filter(role='student', status='active')
        if not assignment.is_school_wide:
            recipients = recipients.filter(class_sections__assignments=assignment)
        Notification.objects.bulk_create([
            Notification(user=student, notification_type='assignment', object_id=assignment.id, title=assignment.title)
            for student in recipients.distinct()
        ])

admin.site.register(AssignmentSubmission)
admin.site.register(Announcement)
admin.site.register(ScheduleItem)
