from django.conf import settings
from django.test import TestCase, Client
from django.urls import resolve, Resolver404
from workbench.models import PortalUser
from workbench.tab_auth import digest

class NativeBrowserPagesTests(TestCase):
    def setUp(self):
        self.user = PortalUser.objects.create_user(username='native-browser-test', password='Test-password-8912', role='STUDENT')
        self.client.force_login(self.user)
        self.token = 'a' * 64
        session = self.client.session
        session['compiler_tab_hash'] = digest(self.token)
        session.save()
        self.headers = {'HTTP_X_COMPILER_TAB': self.token}

    def test_anonymous_pages_require_sign_in(self):
        self.client.logout()
        for language in ['C','CPP']:
            response = self.client.get(f'/portal/compiler/{language}/')
            self.assertEqual(response.status_code, 302)
            self.assertIn('/accounts/login/', response.url)

    def test_cookie_alone_returns_gate_without_source_workspace(self):
        response = self.client.get('/portal/compiler/C/')
        self.assertContains(response, 'Opening your workspace')
        self.assertNotContains(response, 'data-language="C"')

    def test_both_languages_have_terminal_controls_and_isolation(self):
        for language in ['C','CPP']:
            response = self.client.get(f'/portal/compiler/{language}/', **self.headers)
            self.assertEqual(response.status_code, 200)
            for marker in ['data-browser-only="true"', 'native-terminal-ui.js', 'native-editor-controls.js', 'data-native-edit="cut"', 'data-native-edit="copy"', 'data-native-edit="paste"', 'data-native-font="editor:increase"', 'data-native-font="terminal:decrease"']:
                self.assertContains(response, marker)
            self.assertNotContains(response, '<option value="server">')
            self.assertEqual(response['Cross-Origin-Opener-Policy'], 'same-origin')
            self.assertEqual(response['Cross-Origin-Embedder-Policy'], 'require-corp')
            self.assertEqual(response['X-Compiler-Tab-Verified'], '1')

    def test_navigation_post_preserves_csrf_and_tab_protection(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        session = client.session
        session['compiler_tab_hash'] = digest(self.token)
        session.save()
        client.get('/portal/compiler/C/', **self.headers)
        token = client.cookies[settings.CSRF_COOKIE_NAME].value
        data = {'compiler_navigation':'1', 'compiler_tab_token':self.token}
        response = client.post('/portal/compiler/CPP/', data, HTTP_ORIGIN='http://testserver')
        self.assertEqual(response.status_code, 403)
        data['csrfmiddlewaretoken'] = token
        response = client.post('/portal/compiler/CPP/', data, HTTP_ORIGIN='http://testserver')
        self.assertEqual(response.status_code, 200)

    def test_api_is_tab_protected_and_host_execution_is_not_exposed(self):
        self.assertEqual(self.client.get('/api/compiler/native/status').status_code, 401)
        response = self.client.get('/api/compiler/native/debug/status', **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['ready'])
        for path in ['/api/compiler/native/run','/api/compiler/native/terminal']:
            with self.assertRaises(Resolver404): resolve(path)

    def test_worker_and_ui_assets_are_public_with_required_headers(self):
        for asset in ['native-workspace.js','native-editor-controls.js','native-terminal-ui.js','native-wasm-worker.js']:
            response = self.client.get('/portal/assets/' + asset)
            self.assertEqual(response.status_code, 200)
            if asset == 'native-wasm-worker.js':
                self.assertEqual(response['Cross-Origin-Embedder-Policy'], 'require-corp')
            response.close()

    def test_python_page_preserves_tab_capability(self):
        response=self.client.get('/portal/compiler/PYTHON/')
        self.assertContains(response,'Opening your workspace')
        self.assertNotContains(response,'Python programming workspace')
        response=self.client.get('/portal/compiler/PYTHON/',**self.headers)
        self.assertContains(response,'Python programming workspace')
        self.assertEqual(response['X-Compiler-Tab-Verified'],'1')
