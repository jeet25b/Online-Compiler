from workbench.python_compiler import compiler_page as python_compiler_page
from django.urls import path, re_path, include
from django.conf import settings
from django.http import FileResponse
from workbench import views, portal_views
from compiler_portal import views as compiler
from compiler_portal import files as saved_files
from compiler_portal import accounts, sharing, checker
from workbench import project_runner
from django.contrib.auth import views as auth_views
from .asset_manifest import fingerprinted_asset
from compiler_portal import native_browser, render_sandbox
from workbench.assessment_guard import guard_action,paste_policy
def google_site_verification(request):
    file_path = settings.BASE_DIR / 'google6b5679e8b2de4772.html'
    return FileResponse(file_path.open('rb'), content_type='text/html; charset=utf-8')


urlpatterns = [
    path('google6b5679e8b2de4772.html', google_site_verification, name='google_site_verification'),
    path('robots.txt', compiler.robots_txt, name='robots_txt'),
    path('sitemap.xml', compiler.sitemap_xml, name='sitemap_xml'),
    path('portal/compiler/PYTHON/', python_compiler_page, name='python_compiler'),
    path('api/portal/assessment-paste-policy/<str:kind>/<int:item_id>',paste_policy,name='assessment_paste_policy'),
    path('api/portal/assessment-guard/<str:kind>/<int:item_id>',guard_action,name='assessment_guard'),
    path('portal/compiler/<str:language>/', native_browser.compiler_page, name='native_compiler'),
    path('api/compiler/native/debug/status', native_browser.browser_status, name='native_debug_status'),
    path('api/compiler/sandbox/status',render_sandbox.status,name='render_sandbox_status'),
    path('api/compiler/sandbox/terminal',render_sandbox.terminal,name='render_sandbox_terminal'),
    path('api/compiler/native/status', render_sandbox.status, name='native_browser_status'),
    path('portal/assets/fingerprinted/<str:digest>/<str:asset>', fingerprinted_asset, name='fingerprinted_asset'),
    path('compiler/shared-code/',sharing.shared_code,name='compiler_shared_page'),
    path('compiler/file-checker/',checker.page,name='compiler_file_checker'),
    path('api/teacher/project-runs',checker.start,name='project_start'),
    path('api/teacher/project-runs/config',checker.configure,name='project_runner_configure'),
    path('api/teacher/project-runs/capacity',checker.capacity,name='project_runner_capacity'),
    path('api/teacher/project-runs/<int:run_id>/resume',project_runner.project_resume,name='project_resume'),
    path('api/teacher/project-runs/<int:run_id>',project_runner.project_run_detail,name='project_run_detail'),
    path('api/teacher/project-reports',checker.reports,name='project_reports'),
    path('accounts/resend-verification/',accounts.resend_activation,name='compiler_resend_activation'),
    path('accounts/admin/reset-password/', accounts.admin_reset_password, name='compiler_admin_reset_password'),
    path('accounts/verify-email/', accounts.verify_otp, name='compiler_verify_otp'),
    path('accounts/register/', accounts.register, name='compiler_register'),
    path('accounts/activate/<str:token>/', accounts.activate, name='compiler_activate'),
    path('accounts/password-reset/', accounts.CompilerReset.as_view(), name='password_reset'),
    path('accounts/password-reset/sent/', auth_views.PasswordResetDoneView.as_view(template_name='compiler_account_notice.html', extra_context={'heading':'Check your email','notice':'If an active account matches your email, a password reset link has been sent.'}), name='password_reset_done'),
    path('accounts/reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='compiler_reset_confirm.html',success_url='/accounts/password-reset/complete/'), name='password_reset_confirm'),
    path('accounts/password-reset/complete/', auth_views.PasswordResetCompleteView.as_view(template_name='compiler_account_notice.html',extra_context={'heading':'Password updated','notice':'Sign in with your new portal password.'}), name='password_reset_complete'),
    path('', compiler.public_home, name='home'),
    path('portal/', compiler.home, name='portal_home'),
    path('accounts/teacher/login/', compiler.TeacherLogin.as_view(), name='teacher_login'),
    path('accounts/admin/login/', compiler.AdminLogin.as_view(), name='admin_login'),
    path('accounts/login/', compiler.CompilerLogin.as_view(), name='login'),
    path('accounts/password/', compiler.CompilerPassword.as_view(), name='password_change'),
    path('accounts/logout/', compiler.sign_out, name='logout'),
    path('api/portal/logout', compiler.sign_out),
    path('oracle-sql/', compiler.workspace, name='oracle_sql_workspace'),
    path('oraclesql/workspace/', compiler.workspace),
    path('online-compiler/', compiler.home, name='compiler_selection'),
    path('LabVerse/', compiler.home, name='labverse_selection'),
    path('portal/student/',compiler.home,name='student_home'),
    path('health/', compiler.health),
    path("portal/assets/<str:asset>", portal_views.portal_asset, name="portal_asset"),
    path("api/compiler/history", views.compiler_history, name="compiler_history"),
    path("api/compiler/settings", views.compiler_settings, name="compiler_settings"),
    path("api/compiler/shared-code", sharing.shared_api, name="compiler_shared_code"),
    path("api/compiler/history/clear", views.compiler_history_clear_scope, name="compiler_history_clear_scope"),
    path("api/compiler/history/<int:history_id>", views.compiler_history_item, name="compiler_history_item"),
    path("api/portal/preferences", portal_views.portal_preferences, name="portal_preferences"),
    path("api/portal/profile", portal_views.portal_profile_api, name="portal_profile"),
    path("api/portal/profile/update", portal_views.portal_profile_update_api, name="portal_profile_update"),
    path("api/portal/avatar", portal_views.portal_avatar_api, name="portal_avatar"),
    path("api/portal/avatar/update", portal_views.portal_avatar_update_api, name="portal_avatar_update"),
    path("api/portal/password/update", portal_views.portal_password_update_api, name="portal_password_update"),
    path("api/connect", views.connect_oracle),
    path("api/connect-saved", views.connect_saved_oracle),
    path("api/disconnect", views.disconnect_oracle),
    path("api/status", views.oracle_status),
    path("api/execute", views.execute_sql),
    path("api/explain", views.explain_sql),
    path("api/objects", views.list_objects),
    re_path(r"^api/objects/(?P<owner>[^/]+)/(?P<name>[^/]+)$", views.object_details),
    path("api/files", saved_files.sql_files),
    re_path(r"^api/files/(?P<name>[^/]+)$", saved_files.sql_file),
    re_path(r"^(?P<asset>app\.js|styles\.css|output\.css|global-controls\.js|global-controls\.css)$", views.frontend_asset),
]

urlpatterns += [path('', include('oraplay.management_urls'))]
