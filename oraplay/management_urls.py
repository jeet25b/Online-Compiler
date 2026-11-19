from workbench.question_import import preview_upload
from workbench.assessment_library import manage_mapping, delete_assessment
from workbench import native_compiler
from workbench.paste_activity import compiler_client_activity_event, paste_activity
from workbench.contact_verification import contact_verification_api
from workbench.password_reset import password_reset_api
from workbench.storage_monitor import storage_monitor
from workbench.storage_cleanup import storage_cleanup
from django.contrib import admin
from django.urls import path, re_path

from workbench import views
from workbench import portal_views
from workbench.daily_tasks import (
    daily_task_history, daily_tasks, student_daily_task_feed, student_test_feed,
    save_daily_task_group, submit_daily_task_answer, submit_daily_task_group, submit_latest_sqlcl_daily_task_answer,
    submit_latest_sqlcl_test_answer, submit_test_history_answer,
)
from workbench.class_management import class_management, class_student_search, choose_class
from workbench.timetable import timetable
from workbench import setup_guide
from workbench.project_runner import project_start, project_resume, project_run_detail, project_runner_page, project_runner_configure, project_reports, project_runner_capacity
from workbench.assessment_sandbox import assessment_page, assessment_action
from workbench.project_lab_files import project_lab_files, project_lab_file_download
from workbench.project_submissions import project_submissions, project_submission_download, project_student_sql_uploads, student_enrollment_prompt
from workbench.classwork import classwork_hub, classwork_attachment, classwork_submission_file, gradebook, classwork_calendar, notification_feed, notification_mark_read
urlpatterns = [
path("portal/assessment-library/<int:assessment_id>/delete/", delete_assessment, name="assessment_delete"),
path("api/portal/questions/parse", preview_upload, name="question_import_preview"),
path("portal/assessment-library/<int:assessment_id>/map/", manage_mapping, name="assessment_mapping"),
path("api/teacher/setup-guide", setup_guide.teacher_settings, name="setup_guide_settings"),
path("api/compiler/paste-events", paste_activity, name="compiler_paste_events"),
path("api/compiler/activity-events", compiler_client_activity_event, name="compiler_client_activity_event"),
path("admin/storage-cleanup/", admin.site.admin_view(storage_cleanup), name="admin_storage_cleanup"),
path("admin/storage-quota/", admin.site.admin_view(storage_monitor), name="admin_storage_quota"),
path("admin/", admin.site.urls),
path("portal/classes/", class_management, name="class_management"),
path("portal/student-management/", class_management, name="student_management"),
path("portal/classes/students/search/", class_student_search, name="class_student_search"),
path("portal/timetable/", timetable, name="timetable"),
path("portal/choose-role/", portal_views.portal_choose_role, name="portal_choose_role"),
path("portal/profile/", portal_views.portal_profile_page, name="portal_profile_page"),
path("portal/profile/edit/", portal_views.portal_profile_edit_page, name="portal_profile_edit_page"),
path("api/portal/select-role", portal_views.portal_select_role, name="portal_select_role"),
path("portal/teacher/", portal_views.teacher_dashboard, name="teacher_dashboard"),
path("teacher", portal_views.teacher_dashboard, name="teacher_dashboard_short"),
path("teacher/", portal_views.teacher_dashboard, name="teacher_dashboard_short_slash"),
path("api/portal/registrations/<int:user_id>/approve", portal_views.teacher_approve_registration, name="teacher_approve_registration"),
path("api/compiler/editor-share", views.compiler_editor_share, name="compiler_editor_share"),
path("api/compiler/editor-share/<int:student_id>", views.compiler_editor_share, name="compiler_editor_share_student"),
path("api/compiler/remote-terminal/pending", views.compiler_remote_terminal_pending, name="compiler_remote_terminal_pending"),
path("api/compiler/remote-terminal/<int:student_id>", views.compiler_remote_terminal, name="compiler_remote_terminal"),
path("api/compiler/remote-terminal/<uuid:command_id>/complete", views.compiler_remote_terminal_complete, name="compiler_remote_terminal_complete"),
path("portal/student/enrollment-number/", student_enrollment_prompt, name="student_enrollment_prompt"),
path("portal/project-submissions/", project_submissions, name="project_submissions"),
path("api/teacher/project-submissions/student/<int:student_id>/", project_student_sql_uploads),
path("portal/project-submissions/<int:submission_id>/<str:kind>/", project_submission_download, name="project_submission_download"),
path("portal/project-lab-files/", project_lab_files, name="project_lab_files"),
path("portal/project-lab-files/<int:file_id>/file/", project_lab_file_download, name="project_lab_file_download"),
path("portal/classwork/", classwork_hub, name="classwork_hub"),
path("portal/classwork/calendar/", classwork_calendar, name="classwork_calendar"),
path("portal/classwork/<int:item_id>/attachment/", classwork_attachment, name="classwork_attachment"),
path("portal/classwork/submissions/<int:submission_id>/attachment/", classwork_submission_file, name="classwork_submission_file"),
path("portal/gradebook/", gradebook, name="gradebook"),
path("api/portal/notifications", notification_feed, name="notification_feed"),
path("api/portal/notifications/<int:notification_id>/read", notification_mark_read, name="notification_mark_read"),
path("portal/tests/", portal_views.portal_tests, name="portal_tests"),
path('portal/sandbox/<str:kind>/<int:item_id>/',assessment_page,name='assessment_sandbox'),
path('api/portal/sandbox/<str:kind>/<int:item_id>',assessment_action,name='assessment_sandbox_action'),
path("portal/daily-tasks/", daily_tasks, name="daily_tasks"),
path("api/portal/daily-tasks/available", student_daily_task_feed, name="student_daily_task_feed"),
path("api/portal/daily-tasks/submit-latest-sqlcl", submit_latest_sqlcl_daily_task_answer, name="submit_latest_sqlcl_daily_task_answer"),
path("api/portal/daily-tasks/submit-answer", submit_daily_task_answer, name="submit_daily_task_answer"),
path("api/portal/daily-tasks/submit-group/<int:task_id>", submit_daily_task_group, name="submit_daily_task_group"),
path("api/portal/daily-tasks/save-group/<int:task_id>", save_daily_task_group, name="save_daily_task_group"),
path("api/portal/daily-tasks/history", daily_task_history, name="daily_task_history"),
path("api/portal/tests/available", student_test_feed, name="student_test_feed"),
path("api/portal/tests/submit-history", submit_test_history_answer, name="submit_test_history_answer"),
path("api/portal/tests/submit-latest-sqlcl", submit_latest_sqlcl_test_answer, name="submit_latest_sqlcl_test_answer"),
path('api/teacher/session-limits', portal_views.teacher_session_limits),
path("api/portal/activity/heartbeat", portal_views.compiler_activity_heartbeat, name="compiler_activity_heartbeat"),
path("api/teacher/compiler-activity", portal_views.teacher_compiler_activity, name="teacher_compiler_activity"),
path("api/teacher/presence-timeout", portal_views.teacher_presence_timeout, name="teacher_presence_timeout"),
path("api/teacher/attendance-report", portal_views.teacher_attendance_report, name="teacher_attendance_report"),
path("api/teacher/attendance-schedule", portal_views.teacher_attendance_schedule, name="teacher_attendance_schedule"),
path("api/teacher/compiler-activity/student/<int:student_id>", portal_views.teacher_compiler_activity_student, name="teacher_compiler_activity_student"),
path("portal/teacher/activity/", portal_views.teacher_activity_dashboard, name="teacher_activity_dashboard"),
path("portal/teacher/attendance/", portal_views.teacher_attendance_dashboard, name="teacher_attendance_dashboard"),
path("portal/teacher/history/", portal_views.teacher_history_dashboard, name="teacher_history_dashboard"),
path("portal/teacher/project-runs/", project_runner_page, name="project_runner_page"),
path("portal/teacher/attendance/project-runs/", project_runner_page, name="teacher_project_runner_legacy"),
path("portal/teacher/announcements/", portal_views.teacher_announcements, name="teacher_announcements"),
path("portal/teacher/remote-code/", portal_views.teacher_remote_code_dashboard, name="teacher_remote_code_dashboard")
]
