from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.test import Client, TestCase
from workbench.models import PortalUser
from workbench.tab_auth import TOKEN_KEY,digest

class AccountMenuTests(TestCase):
    pages=['/online-compiler/','/portal/compiler/C/','/portal/compiler/CPP/','/portal/compiler/PYTHON/','/oracle-sql/','/compiler/file-checker/','/compiler/shared-code/','/accounts/password/']

    def setUp(self):
        self.user=PortalUser.objects.create_user(username='logout-student',first_name='Jeetendra',role='STUDENT')

    def authenticated_client(self):
        client=Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        session=client.session;session[TOKEN_KEY]=digest('a'*64);session.save()
        return client

    def test_account_and_post_logout_available_on_every_student_page(self):
        for url in self.pages:
            with self.subTest(page=url):
                client=self.authenticated_client()
                page=client.get(url,HTTP_X_COMPILER_TAB='a'*64)
                self.assertEqual(page.status_code,200)
                html=page.content.decode()
                self.assertTrue('data-compiler-account-menu' in html or 'data-global-profile-menu' in html)
                self.assertIn('action="/accounts/logout/"',html)
                self.assertIn('csrfmiddlewaretoken',html)
                response=client.post('/accounts/logout/',{'csrfmiddlewaretoken':client.cookies[settings.CSRF_COOKIE_NAME].value})
                self.assertEqual(response.status_code,302)
                self.assertEqual(response['Location'],'/accounts/login/')
                self.assertNotIn(SESSION_KEY,client.session)
                self.assertEqual(client.get('/online-compiler/').status_code,302)

    def test_logout_still_requires_post_and_csrf(self):
        client=self.authenticated_client()
        self.assertEqual(client.get('/accounts/logout/').status_code,405)
        self.assertEqual(client.post('/accounts/logout/').status_code,403)
        self.assertIn(SESSION_KEY,client.session)

    def test_oracle_views_include_fullscreen_account_access(self):
        for view in ['sqlplus','settings','history']:
            with self.subTest(view=view):
                client=self.authenticated_client()
                response=client.get('/oracle-sql/?view='+view,HTTP_X_COMPILER_TAB='a'*64)
                self.assertEqual(response.status_code,200)
                html=response.content.decode()
                self.assertIn('class="oracle-workspace-account"',html)
                self.assertIn('data-compiler-account-menu',html)
                self.assertIn('action="/accounts/logout/"',html)
