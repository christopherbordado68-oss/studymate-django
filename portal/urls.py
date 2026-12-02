from django.urls import path
from . import views

urlpatterns = [
    path('register', views.register),
    path('login', views.login),
    path('forgot-password', views.forgot_password),
    path('reset-password', views.reset_password),
    path('me', views.me),

    path('students', views.students_list_create),
    path('students/<str:student_id>', views.student_detail),
    path('instructors', views.instructors_list_create),
    path('instructors/<str:instructor_id>', views.instructor_detail),

    path('notes', views.notes_list_create),
    path('notes/<str:note_id>', views.note_detail),

    path('instructor/classes', views.instructor_class_sections),
    path('class-sections', views.admin_class_sections),
    path('class-sections/<str:section_id>', views.admin_class_section_detail),
    path('assignments', views.assignments_list_create),
    path('assignments/<str:assignment_id>/submission', views.assignment_submission),
    path('assignments/<str:assignment_id>/submissions', views.assignment_submissions),
    path('submissions/<str:submission_id>/review', views.assignment_submission_review),
    path('assignments/<str:assignment_id>', views.assignment_detail),
    path('submissions/<str:submission_id>/file', views.assignment_submission_file),

    path('announcements', views.announcements_list_create),
    path('announcements/<str:announcement_id>', views.announcement_detail),
    path('notifications', views.notifications),

    path('calendar/link', views.calendar_link),
    path('calendar/<str:token>.ics', views.calendar_feed),

    path('schedule', views.schedule_list_create),
    path('schedule/<str:item_id>', views.schedule_detail),
]
