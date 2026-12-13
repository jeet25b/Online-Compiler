from unittest.mock import patch
from django.test import TestCase, SimpleTestCase, override_settings
from django.urls import resolve, Resolver404
from workbench.models import PortalUser
from compiler_portal.connections import validate_destination

class CompilerBoundaryTests(TestCase):
    def test_unsupported_legacy_routes_are_not_exposed(self):
        for route in ['/api/legacy/connect', '/api/compiler/native/run', '/api/compiler/native/terminal']:
            with self.assertRaises(Resolver404):
                resolve(route)
    def test_api_requires_portal_login(self):
        self.assertEqual(self.client.get('/api/status').status_code, 401)
    def test_assets_and_csrf(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post('/accounts/login/', {'username':'x', 'password':'x'}).status_code, 403)
        for asset in ['palette.css', 'theme.css', 'oracle-sql-ide.js', 'workspace-session-ui.js', 'compiler-tool-header.css', 'compiler-tool-header.js']:
            response = self.client.get('/portal/assets/' + asset)
            self.assertEqual(response.status_code, 200)
            response.close()

    def test_login_and_workspace(self):
        user = PortalUser.objects.create_user(username='compiler-test', password='VeryStrong-test-password-8351')
        result = self.client.post('/accounts/login/', {'username':user.username, 'password':'VeryStrong-test-password-8351', 'compiler_tab_token':'a'*64})
        self.assertRedirects(result, '/online-compiler/', fetch_redirect_response=False)
        chooser=self.client.get('/online-compiler/', HTTP_X_COMPILER_TAB='a'*64)
        self.assertEqual(chooser.status_code,200)
        self.assertEqual(chooser.content.decode().count('class="compiler-choice"'),4)
        page = self.client.get('/oracle-sql/', HTTP_X_COMPILER_TAB='a'*64)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'href="/portal/daily-tasks/"')
        self.assertNotContains(page, 'workspace-daily-task.js')
    def test_logout_requires_csrf_and_post(self):
        self.assertEqual(self.client.get('/accounts/logout/').status_code, 405)
    @override_settings(DB_CREDENTIALS_ENCRYPTION_KEY='connection-key-separate-from-login-signing-key')
    def test_saved_database_password_is_encrypted(self):
        user = PortalUser(username='cipher-test')
        user.set_oracle_credentials('demo', 'database-password-example', 'localhost/service')
        self.assertNotIn('database-password-example', user.oracle_password_encrypted)
        self.assertEqual(user.get_oracle_password(), 'database-password-example')

class ConnectionPolicyTests(SimpleTestCase):
    @patch.dict('os.environ', {'ORACLE_ALLOWED_HOSTS':'db.example.com,localhost'})
    def test_only_approved_destinations(self):
        validate_destination('db.example.com:1521/service')
        validate_destination('localhost:1521/service')
        with self.assertRaises(ValueError):
            validate_destination('169.254.169.254:1521/service')
