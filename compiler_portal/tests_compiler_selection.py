from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from django.conf import settings
from django.test import SimpleTestCase, RequestFactory, override_settings
from .views import CompilerLogin, home, workspace
from oraplay.native_isolation import isolated_response

@override_settings(ALLOWED_HOSTS=['testserver'])
class CompilerSelectionTests(SimpleTestCase):
    def setUp(self):
        self.user=SimpleNamespace(username='student',first_name='Jeetendra',get_full_name=lambda:'Jeetendra',avatar_image=None,is_authenticated=True,is_active=True,is_staff=False,is_superuser=False,role='STUDENT',has_portal_role=lambda role:role=='STUDENT')
        self.request=RequestFactory().get('/online-compiler/');self.request.user=self.user

    def test_four_compilers_on_authenticated_home(self):
        response=home(self.request)
        self.assertEqual(response.status_code,200)
        html=response.content.decode()
        self.assertEqual(html.count('class="compiler-choice"'),4)
        for url in ['/oracle-sql/','/portal/compiler/C/','/portal/compiler/CPP/','/portal/compiler/PYTHON/']:
            self.assertIn('href="'+url+'"',html)

    def test_student_login_destination(self):
        view=CompilerLogin();view.request=self.request
        self.assertEqual(view.get_success_url(),'/online-compiler/')

    def test_teacher_and_admin_destinations_preserved(self):
        view=CompilerLogin();view.request=self.request
        self.user.has_portal_role=lambda role:role=='TEACHER'
        self.assertEqual(view.get_success_url(),'/portal/teacher/')
        self.user.is_staff=True;self.user.is_superuser=True
        self.assertEqual(view.get_success_url(),'/admin/')

    def test_anonymous_home_requires_login(self):
        self.request.user=SimpleNamespace(is_authenticated=False)
        self.assertEqual(home(self.request).status_code,302)

    def test_oracle_templates_do_not_contain_language_shortcuts(self):
        for name in ['oracle_sql_workspace.html','compiler_tool_base.html']:
            html=(settings.BASE_DIR/'templates'/name).read_text(encoding='utf-8')
            for language in ['C','CPP','PYTHON']:
                self.assertNotIn('href="/portal/compiler/'+language+'/"',html)
            self.assertIn('href="/online-compiler/"',html)

    def test_fingerprinted_python_worker_keeps_isolation(self):
        headers=[]
        isolated_response(lambda status,values:headers.extend(values),'/portal/assets/fingerprinted/abc123/python-worker.js')('200 OK',[])
        self.assertIn(('Cross-Origin-Embedder-Policy','require-corp'),headers)
        self.assertIn(('Cross-Origin-Resource-Policy','same-origin'),headers)

    def test_deployment_requires_complete_python_runtime(self):
        import runpy
        from contextlib import redirect_stdout
        from io import StringIO
        script=settings.BASE_DIR/'verify_python_runtime.py'
        with redirect_stdout(StringIO()):runpy.run_path(str(script))
        original=Path.is_file
        with patch.object(Path,'is_file',lambda path:False if path.name=='python_stdlib.zip' else original(path)):
            with self.assertRaisesRegex(SystemExit,'Missing Python runtime file: python_stdlib.zip'):
                runpy.run_path(str(script))
