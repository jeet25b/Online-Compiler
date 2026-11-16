import re
from urllib.parse import urlparse
from unittest.mock import patch
from django.core import mail
from django.test import TestCase, override_settings
from workbench.models import PortalUser, OracleConnectionProfile, SharedCompilerCode, ProjectExecution
from workbench.tab_auth import digest

@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',DEFAULT_FROM_EMAIL='compiler@example.test')
class AccountFlowTests(TestCase):
    def signup(self):
        return self.client.post('/accounts/register/',{'username':'newlearner','email':'learner@example.test','password1':'Long-new-portal-password-9327','password2':'Long-new-portal-password-9327','is_superuser':'true','role':'ADMIN'})
    def test_signup_requires_verification_and_never_assigns_admin(self):
        self.assertEqual(self.signup().status_code,200)
        user=PortalUser.objects.get(username='newlearner')
        self.assertTrue(user.check_password('Long-new-portal-password-9327'))
        self.assertNotEqual(user.password,'Long-new-portal-password-9327')
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.role,'STUDENT')
        self.assertFalse(self.client.login(username=user.username,password='Long-new-portal-password-9327'))
        path=urlparse(re.search(r'https?://[^\s]+',mail.outbox[0].body).group()).path
        self.assertEqual(self.client.get(path).status_code,200)
        user.refresh_from_db(); self.assertFalse(user.is_active)
        self.assertEqual(self.client.post(path).status_code,200)
        user.refresh_from_db(); self.assertTrue(user.is_active); self.assertTrue(user.email_verified)
        self.assertEqual(self.client.post(path).status_code,400)
    def test_email_failure_does_not_leave_an_unusable_account(self):
        with patch('compiler_portal.accounts.send_mail',side_effect=RuntimeError('unavailable')):
            response=self.signup()
        self.assertContains(response,'could not deliver')
        self.assertFalse(PortalUser.objects.filter(username='newlearner').exists())
    def test_email_unconfigured_has_visible_setup_message(self):
        with override_settings(EMAIL_BACKEND='compiler_portal.email_backend.ResendBackend',RESEND_API_KEY='',DEFAULT_FROM_EMAIL=''):
            response=self.signup()
        self.assertContains(response,'not configured')
        self.assertFalse(PortalUser.objects.filter(username='newlearner').exists())
    def test_password_reset_changes_login_but_preserves_database_password(self):
        user=PortalUser.objects.create_user(username='recovery',email='recovery@example.test',password='Old-password-38521')
        user.set_oracle_credentials('DEMO','private-db-password','db.invalid/service')
        user.save()
        self.assertEqual(self.client.post('/accounts/password-reset/',{'email':user.email}).status_code,302)
        path=urlparse(re.search(r'https?://[^\s]+',mail.outbox[0].body).group()).path
        response=self.client.get(path)
        self.assertEqual(response.status_code,302)
        response=self.client.post(response.url,{'new_password1':'New-portal-password-65284','new_password2':'New-portal-password-65284'})
        self.assertEqual(response.status_code,302)
        user.refresh_from_db()
        self.assertTrue(user.check_password('New-portal-password-65284'))
        self.assertEqual(user.get_oracle_password(),'private-db-password')
        self.assertContains(self.client.get(path),'invalid, expired, or already used')
    def test_unknown_email_receives_same_success_redirect_without_email(self):
        response=self.client.post('/accounts/password-reset/',{'email':'unknown@example.test'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(len(mail.outbox),0)
    def test_duplicate_email_case_is_rejected(self):
        self.signup()
        response=self.client.post('/accounts/register/',{'username':'another','email':'LEARNER@example.test','password1':'Another-portal-pass-8934','password2':'Another-portal-pass-8934'})
        self.assertContains(response,'already registered')
        self.assertEqual(PortalUser.objects.count(),1)
    def test_login_shows_registration_recovery_and_password_control(self):
        response=self.client.get('/accounts/login/')
        self.assertContains(response,'Create account')
        self.assertContains(response,'Forgot password?')
        self.assertContains(response,'password-reveal')
        self.assertContains(response,'Show password')

class ToolPermissionTests(TestCase):
    def setUp(self):
        self.admin=PortalUser.objects.create_superuser(username='publisher',email='admin@example.test',password='Admin-private-8527')
        self.user=PortalUser.objects.create_user(username='reader',password='Reader-private-8527')
        self.other=PortalUser.objects.create_user(username='other-reader',password='Other-private-8527')
        self.headers={'HTTP_X_COMPILER_TAB':'a'*64,'HTTP_ORIGIN':'http://testserver'}
    def login(self,user):
        self.client.force_login(user)
        session=self.client.session;session['compiler_tab_hash']=digest('a'*64);session['portal_active_role']=user.role;session.save()
    def test_admin_publishes_and_regular_users_only_read_escaped_code(self):
        self.login(self.admin)
        response=self.client.post('/compiler/shared-code/',{'title':'Global example','editor_kind':'worksheet','code':'<img src=x onerror=alert(1)>'},**self.headers)
        self.assertEqual(response.status_code,302)
        self.login(self.user)
        response=self.client.get('/compiler/shared-code/',**self.headers)
        self.assertContains(response,'Global example')
        self.assertNotContains(response,'<img src=x onerror=alert(1)>')
        self.assertContains(response,'&lt;img')
        response=self.client.post('/compiler/shared-code/',{'title':'Unauthorized','editor_kind':'worksheet','code':'select 1 from dual'},**self.headers)
        self.assertEqual(response.status_code,403)
        self.assertFalse(SharedCompilerCode.objects.filter(title='Unauthorized').exists())
    def test_unpublished_code_is_not_exposed_through_api(self):
        SharedCompilerCode.objects.create(created_by=self.admin,all_students=True,title='Private draft',code='select 1 from dual',editor_kind='worksheet',published=False)
        self.login(self.user)
        response=self.client.get('/api/compiler/shared-code',**self.headers)
        self.assertEqual(response.json()['items'],[])
    def test_checker_page_restores_original_controls_and_prerequisites(self):
        self.login(self.user)
        response=self.client.get('/compiler/file-checker/',**self.headers)
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'id="projectForm"')
        self.assertContains(response,'fresh Oracle schema')
        self.assertNotContains(response,'id="sandboxForm"')
    def test_checker_cannot_run_without_backend_prerequisites(self):
        self.login(self.user)
        with patch('compiler_portal.checker.prerequisite',return_value='Selected checker backend is unavailable'):
            response=self.client.post('/api/teacher/project-runs',{'source':'select 1 from dual'},content_type='application/json',**self.headers)
        self.assertEqual(response.status_code,503)
        self.assertEqual(ProjectExecution.objects.count(),0)
    def test_nonadmin_cannot_configure_checker(self):
        self.login(self.user)
        self.assertEqual(self.client.post('/api/teacher/project-runs/config',{},content_type='application/json',**self.headers).status_code,403)
    def test_checker_reports_are_owned(self):
        profile=OracleConnectionProfile.objects.create(owner=self.other,name='broker',username='broker',connect_string='db.invalid/service')
        run=ProjectExecution.objects.create(owner=self.other,sandbox_connection=profile,name='Private check',source_text='select 1 from dual',statements=['select 1 from dual'])
        self.login(self.user)
        self.assertEqual(self.client.get(f'/api/teacher/project-runs/{run.pk}',**self.headers).status_code,404)
    def test_new_tool_routes_require_tab_capability(self):
        self.login(self.user)
        for path in ['/compiler/file-checker/','/compiler/shared-code/']:
            self.assertContains(self.client.get(path),'Verify compiler session')
        self.assertEqual(self.client.get('/api/teacher/project-reports').status_code,401)


class EmailTransportTests(TestCase):
    @override_settings(BREVO_API_KEY='example-brevo-key',RESEND_API_KEY='',DEFAULT_FROM_EMAIL='Compiler <sender@example.test>')
    def test_brevo_sends_over_https_with_verified_sender_identity(self):
        import json
        from django.core.mail import EmailMessage
        from compiler_portal.email_backend import HttpsEmailBackend
        with patch('compiler_portal.email_backend.urlopen') as opened:
            opened.return_value.__enter__.return_value.status=201
            self.assertEqual(HttpsEmailBackend().send_messages([EmailMessage('Recovery','A private reset link','Compiler <sender@example.test>',['recipient@example.test'])]),1)
        request=opened.call_args.args[0]
        self.assertEqual(request.full_url,'https://api.brevo.com/v3/smtp/email')
        self.assertEqual(json.loads(request.data)['sender']['email'],'sender@example.test')
    @override_settings(BREVO_API_KEY='',RESEND_API_KEY='example-resend-key',DEFAULT_FROM_EMAIL='sender@example.test')
    def test_mail_failure_does_not_expose_provider_secrets(self):
        from django.core.mail import EmailMessage
        from compiler_portal.email_backend import HttpsEmailBackend
        with patch('compiler_portal.email_backend.urlopen',side_effect=RuntimeError('example-resend-key')):
            with self.assertRaises(RuntimeError) as raised:
                HttpsEmailBackend().send_messages([EmailMessage('Recovery','body',to=['recipient@example.test'])])
        self.assertNotIn('example-resend-key',str(raised.exception))
