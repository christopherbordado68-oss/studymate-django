from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Note, Assignment, AssignmentSubmission, Announcement, ScheduleItem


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
admin.site.register(Assignment)
admin.site.register(AssignmentSubmission)
admin.site.register(Announcement)
admin.site.register(ScheduleItem)
