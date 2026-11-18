"""No database server or native Oracle client is needed for these regressions."""
from collections import deque
from types import SimpleNamespace
from unittest.mock import patch
import os

from django.test import SimpleTestCase
from django.utils import timezone

from .project_python import PythonProjectSession
from .project_sqlplus import SQLPlusError, SQLPlusInputRequired, project_backend, project_session, session_alive
from .project_runner import project_file_statements


class Variable:
    def __init__(self):
        self.value = None
    def getvalue(self):
        return self.value
    def setvalue(self, index, value):
        self.value = value


class Cursor:
    def __init__(self, connection):
        self.connection = connection
        self.description = None
        self.sql = ''
        self.rowcount = 1
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def execute(self, sql, parameters=None):
        self.sql = sql
        self.connection.executed.append((sql, parameters))
        self.description = [('N',)] if sql.upper().startswith('SELECT') else None
        if 'BROKEN' in sql and 'user_errors' not in sql:
            raise RuntimeError('ORA-00900: invalid SQL')
    def fetchmany(self, count):
        if 'user_errors' in self.sql:
            return self.connection.errors[:count]
        return self.connection.rows[:count]
    def var(self, *args, **kwargs):
        return Variable()
    def callproc(self, name, args=None):
        if name == 'DBMS_OUTPUT.GET_LINE':
            if self.connection.output:
                args[0].value, args[1].value = self.connection.output.popleft(), 0
            else:
                args[1].value = 1
        if name == 'DBMS_OUTPUT.DISABLE':
            self.connection.output.clear()
    def getimplicitresults(self):
        if self.connection.no_implicit:
            raise RuntimeError('DPY-1004: no statement executed')
        return []
    def close(self):
        pass


class Connection:
    def __init__(self):
        self.executed = []
        self.rows = [(1,)]
        self.errors = []
        self.output = deque()
        self.autocommit = True
        self.closed = False
        self.commits = 0
        self.rollbacks = 0
        self.no_implicit = False
    def cursor(self):
        return Cursor(self)
    def commit(self):
        self.commits += 1
    def rollback(self):
        self.rollbacks += 1
    def close(self):
        self.closed = True
    def is_healthy(self):
        return not self.closed


class PythonProjectTests(SimpleTestCase):
    def setUp(self):
        self.client = PythonProjectSession()
        self.connection = Connection()
        self.client.connection = self.connection
        self.client.schema_username = 'PCHK_TEST'

    def test_mixed_project_preserves_trigger_and_cursor_blocks(self):
        source = """CREATE TABLE demo (id NUMBER);
CREATE OR REPLACE TRIGGER demo_trigger BEFORE INSERT ON demo FOR EACH ROW
BEGIN
  :new.id := :new.id + 1;
END;
/
INSERT INTO demo VALUES (1);
DECLARE
  CURSOR rows_in_demo IS SELECT id FROM demo;
BEGIN
  FOR row_in_demo IN rows_in_demo LOOP
    DBMS_OUTPUT.PUT_LINE(row_in_demo.id);
  END LOOP;
END;
/
"""
        statements = project_file_statements(source)
        self.assertEqual(len(statements), 4)
        for statement in statements:
            self.client.execute(statement)
        self.assertEqual(self.client.pending_inputs, [])
        sent = [sql for sql, _ in self.connection.executed if not sql.startswith('SELECT line')]
        self.assertEqual(len(sent), 4)
        self.assertIn(':new.id := :new.id + 1;', sent[1])
        self.assertTrue(sent[3].endswith('END;'))
        self.assertFalse(sent[0].endswith(';'))

    def test_query_captures_bounded_json_safe_table(self):
        self.connection.rows = [(i,) for i in range(501)]
        output, exited = self.client.execute('SELECT 1 AS n FROM dual; -- trailing note')
        self.assertFalse(exited)
        self.assertEqual(len(self.client.last_table['rows']), 500)
        self.assertTrue(self.client.last_table['truncated'])
        self.assertIn('limited to 500', output)
        self.assertEqual(self.connection.executed[0][0], 'SELECT 1 AS n FROM dual')

    def test_dbms_output_is_drained_after_plsql(self):
        self.connection.output.extend(['cursor row 1', 'cursor row 2'])
        self.connection.no_implicit = True
        output, exited = self.client.execute('BEGIN NULL; END;\n/')
        self.assertEqual(output, 'cursor row 1\ncursor row 2')
        self.assertTrue(self.connection.executed[0][0].endswith('END;'))
        self.assertEqual(self.client.execute('SELECT 1 FROM dual')[0], 'N\n1')

    def test_trigger_compilation_errors_are_failures_and_can_be_corrected(self):
        self.connection.errors = [(3, 5, 'PLS-00049: bad bind variable')]
        with self.assertRaisesRegex(SQLPlusError, 'Line 3, column 5'):
            self.client.execute('CREATE OR REPLACE TRIGGER t BEFORE INSERT ON demo BEGIN NULL; END;')
        query, binds = self.connection.executed[1]
        self.assertIn('user_errors', query)
        self.assertEqual(binds, {'name': 'T', 'type': 'TRIGGER'})
        self.connection.errors = []
        self.client.execute('CREATE OR REPLACE TRIGGER t BEFORE INSERT ON demo BEGIN NULL; END;')
        self.assertTrue(session_alive(self.client))

    def test_bind_input_round_trip_and_exec_output(self):
        with self.assertRaises(SQLPlusInputRequired) as error:
            self.client.execute('SELECT :amount FROM dual')
        self.assertEqual(error.exception.requests, [{'kind': 'bind', 'name': 'AMOUNT'}])
        self.client.provide_inputs([{'kind': 'bind', 'name': 'AMOUNT', 'datatype': 'NUMBER', 'value': '12.5'}])
        self.client.execute('SELECT :amount FROM dual')
        self.assertEqual(str(self.connection.executed[-1][1]['AMOUNT'].getvalue()), '12.5')
        self.client.execute('VARIABLE answer NUMBER')
        self.client.execute('EXEC :answer := 42')
        self.assertEqual(self.connection.executed[-1][0], 'BEGIN :answer := 42; END;')
        self.assertIn('ANSWER', self.client.execute('PRINT answer')[0])

    def test_substitution_prompt_and_revalidation(self):
        with self.assertRaises(SQLPlusInputRequired):
            self.client.execute('SELECT &value FROM dual;')
        self.client.provide_inputs([{'kind': 'substitution', 'name': 'VALUE', 'value': '1'}])
        self.client.execute('SELECT &value FROM dual;')
        self.assertEqual(self.connection.executed[0][0], 'SELECT 1 FROM dual')
        self.client.substitution_inputs['VALUE'] = '1 FROM dual; DROP TABLE demo; SELECT 2'
        with self.assertRaisesRegex(SQLPlusError, 'extra statements'):
            self.client.execute('SELECT &value FROM dual;')
        self.assertEqual(len(self.connection.executed), 1)

    def test_substitution_cannot_change_connection(self):
        self.client.substitution_inputs['COMMAND'] = 'CONNECT attacker/password@elsewhere'
        with self.assertRaises(ValueError):
            self.client.execute('&command')
        self.assertEqual(self.connection.executed, [])

    def test_transaction_control_and_exit(self):
        self.client.execute('SET AUTOCOMMIT OFF')
        self.assertFalse(self.connection.autocommit)
        self.client.execute('INSERT INTO demo VALUES (1)')
        self.client.execute('SET AUTOCOMMIT ON')
        self.assertTrue(self.connection.autocommit)
        self.assertEqual(self.connection.commits, 1)
        self.assertTrue(self.client.execute('EXIT ROLLBACK')[1])
        self.assertEqual(self.connection.rollbacks, 1)

    def test_native_commands_fail_explicitly_without_execution(self):
        with self.assertRaisesRegex(SQLPlusError, 'not supported'):
            self.client.execute('SPOOL report.txt')
        self.assertEqual(self.connection.executed, [])

    def test_failure_keeps_session_and_does_not_leak_output(self):
        self.connection.output.append('before failure')
        with self.assertRaisesRegex(SQLPlusError, 'before failure'):
            self.client.execute('SELECT BROKEN FROM dual')
        output, _ = self.client.execute('SELECT 1 FROM dual')
        self.assertNotIn('before failure', output)
        self.assertTrue(self.client.is_alive())

    def test_serveroutput_off_drains_output(self):
        self.client.execute('SET SERVEROUTPUT OFF')
        self.connection.output.append('hidden')
        self.assertEqual(self.client.execute('BEGIN NULL; END;')[0], '')
        self.assertFalse(self.connection.output)

    def test_python_connection_uses_existing_host_and_privilege_checks(self):
        self.client.close()
        with patch('workbench.views.open_oracle_connection', return_value=self.connection) as opened, patch('workbench.views.connect_info') as info, patch('oracledb.is_thin_mode', return_value=True):
            self.client.connect('PCHK_TEST', 'private-password', 'db/service')
        opened.assert_called_once_with({'user': 'PCHK_TEST', 'password': 'private-password', 'dsn': 'db/service'})
        info.assert_called_once_with(self.connection, 'db/service', 'PCHK_TEST')
        self.assertFalse(self.connection.autocommit)

    def test_secret_is_redacted_from_driver_error(self):
        self.client.secret = 'secret-password'
        with patch.object(Cursor, 'execute', side_effect=RuntimeError('secret-password')):
            with self.assertRaisesRegex(SQLPlusError, 'redacted') as error:
                self.client.execute('SELECT 1 FROM dual')
        self.assertNotIn('secret-password', str(error.exception))

    def test_close_releases_connection(self):
        self.client.close()
        self.assertTrue(self.connection.closed)
        self.assertFalse(self.client.is_alive())

    def test_missing_in_progress_session_is_not_replayed_after_restart(self):
        run = SimpleNamespace(pk=-123, next_index=1, activity_kind='file', schema_name='PCHK_TEST')
        with patch('workbench.project_sqlplus._sessions', {}):
            with self.assertRaisesRegex(SQLPlusError, 'successful SQL will not be replayed'):
                project_session(run)

    def test_registry_creates_python_session_with_broker_credentials(self):
        run = SimpleNamespace(pk=-123, next_index=0, activity_kind='file', schema_name='')
        with patch('workbench.project_sqlplus._sessions', {}), patch('workbench.project_sqlplus.active_file_limit', return_value=2), patch('workbench.project_schemas.file_credentials', return_value=('PCHK_TEST', 'secret', 'db/service')), patch.object(PythonProjectSession, 'connect') as connect, patch.dict(os.environ, {'PROJECT_EXECUTION_BACKEND': 'python'}):
            session = project_session(run)
            self.assertIsInstance(session, PythonProjectSession)
            connect.assert_called_once_with('PCHK_TEST', 'secret', 'db/service')

    def test_no_sqlplus_binary_is_required_in_python_mode(self):
        from compiler_portal.checker import prerequisite
        with patch.dict(os.environ, {'PROJECT_EXECUTION_BACKEND': 'python'}), patch('oracledb.is_thin_mode', return_value=True), patch('shutil.which', return_value=None) as which:
            self.assertEqual(prerequisite(), '')
            which.assert_not_called()

    def test_invalid_backend_is_rejected(self):
        with patch.dict(os.environ, {'PROJECT_EXECUTION_BACKEND': 'invalid'}):
            with self.assertRaisesRegex(SQLPlusError, 'must be python or sqlplus'):
                project_backend()


from contextlib import ExitStack
from django.test import TestCase
from .models import OracleConnectionProfile, PortalUser, ProjectExecution
from .project_runner import execute_project_run


class PythonRunnerIntegrationTests(TestCase):
    def setUp(self):
        owner = PortalUser.objects.create_user(username='python-check-owner')
        profile = OracleConnectionProfile.objects.create(owner=owner, name='Sandbox broker', username='BROKER', connect_string='db/service')
        self.run = ProjectExecution.objects.create(owner=owner, sandbox_connection=profile, name='Mixed project',
            statements=['CREATE TABLE demo (id NUMBER);', 'SELECT BROKEN FROM demo;', 'SELECT id FROM demo;'])
        self.session = PythonProjectSession()
        self.session.connection = Connection()
        self.session.schema_username = 'PCHK_TEST'
        self.session.secret = 'private-password'
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch('workbench.project_runner.project_session', return_value=self.session))
        self.stack.enter_context(patch('workbench.project_runner.renew_schema'))
        self.cleanup_schema = self.stack.enter_context(patch('workbench.project_runner.remove_schema'))
        self.close_session = self.stack.enter_context(patch('workbench.project_runner.close_project_session'))
        metadata = Connection()
        cursor = Cursor(metadata)
        cursor.fetchone = lambda: ('DB', 'SERVICE', 'PDB', 'PCHK_TEST', 'PCHK_TEST')
        metadata.cursor = lambda: cursor
        self.stack.enter_context(patch('workbench.project_runner.open_oracle_connection', return_value=metadata))
        self.stack.enter_context(patch('workbench.project_runner.connect_info'))

    def test_error_correction_continues_without_replaying_successful_sql(self):
        response = execute_project_run(self.run, {})
        self.assertEqual(response.status_code, 422)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, 'paused')
        self.assertEqual(self.run.next_index, 1)
        self.assertEqual(self.session.next_index, 1)
        self.cleanup_schema.assert_not_called()
        response = execute_project_run(self.run, {'correction': 'SELECT id FROM demo;'})
        self.assertEqual(response.status_code, 200)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, 'completed')
        self.assertEqual(self.run.next_index, 3)
        sent = [sql for sql, _ in self.session.connection.executed]
        self.assertEqual(sum(sql.startswith('CREATE TABLE') for sql in sent), 1)
        self.cleanup_schema.assert_called_once()
        self.close_session.assert_called_once()

    def test_variable_prompt_resumes_same_statement(self):
        self.run.statements = ['SELECT :value FROM dual;']
        self.run.save(update_fields=['statements'])
        response = execute_project_run(self.run, {})
        self.assertEqual(response.status_code, 422)
        self.run.refresh_from_db()
        self.assertEqual(self.run.next_index, 0)
        self.assertEqual(self.run.results[-1]['status'], 'input')
        response = execute_project_run(self.run, {'variables': [{'kind': 'bind', 'name': 'VALUE', 'datatype': 'NUMBER', 'value': '7'}]})
        self.assertEqual(response.status_code, 200)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, 'completed')
        self.assertEqual(self.run.next_index, 1)


class CheckerReadinessTests(TestCase):
    def setUp(self):
        from django.test import RequestFactory
        self.user = PortalUser.objects.create_superuser(username='checker-admin', email='checker@example.test', password='private-test-password')
        self.request = RequestFactory().get('/compiler/file-checker/')
        self.request.user = self.user
        self.request.session = {}

    def test_shared_renderer_enables_configured_python_checker(self):
        from .models import ProjectRunnerConfiguration
        from .project_runner import render_project_checker
        profile = OracleConnectionProfile.objects.create(owner=self.user, name='Broker', username='BROKER', connect_string='db/service')
        ProjectRunnerConfiguration.objects.create(sandbox_connection=profile)
        with patch('compiler_portal.checker.prerequisite', return_value=''), patch('workbench.project_runner.render', side_effect=lambda request, template, context: context):
            context = render_project_checker(self.request)
        self.assertTrue(context['checker_ready'])

    def test_unconfigured_page_explains_disabled_button(self):
        from compiler_portal.checker import page
        with patch('compiler_portal.checker.prerequisite', return_value=''):
            response = page(self.request)
        self.assertContains(response, 'id="projectCheckUnavailable"')
        self.assertContains(response, 'Open Sandbox settings and save the provisioning account')
        self.assertNotContains(response, 'Ready to check your file')

    def test_backend_failure_is_not_reported_as_ready(self):
        from .models import ProjectRunnerConfiguration
        from compiler_portal.checker import page
        profile = OracleConnectionProfile.objects.create(owner=self.user, name='Broker', username='BROKER', connect_string='db/service')
        ProjectRunnerConfiguration.objects.create(sandbox_connection=profile)
        with patch('compiler_portal.checker.prerequisite', return_value='Selected backend is unavailable'):
            response = page(self.request)
        self.assertContains(response, 'Selected backend is unavailable')
        self.assertNotContains(response, 'Ready to check your file')


class AdminSandboxEntryTests(TestCase):
    def test_superuser_admin_pages_include_sandbox_link(self):
        user = PortalUser.objects.create_superuser(username='sandbox-admin-entry', email='entry@example.test', password='private-test-password')
        self.client.force_login(user)
        for path in ['/admin/', '/admin/workbench/']:
            response = self.client.get(path)
            self.assertContains(response, '/compiler/file-checker/?view=sandbox-settings')
            self.assertContains(response, 'Sandbox settings')

    def test_staff_user_does_not_get_superuser_sandbox_link(self):
        user = PortalUser.objects.create_user(username='sandbox-staff-entry', is_staff=True)
        self.client.force_login(user)
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 302)
        self.assertNotIn(b'/compiler/file-checker/?view=sandbox-settings', response.content)
