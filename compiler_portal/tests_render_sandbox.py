import json
import os
from queue import Queue
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from django.test import SimpleTestCase, TestCase, Client
from django.conf import settings
from workbench.models import PortalUser
from workbench.tab_auth import TOKEN_KEY, digest
from . import render_sandbox as cloud


def wait_for(predicate):
    deadline=time.monotonic()+4
    while time.monotonic()<deadline:
        if predicate(): return
        time.sleep(.01)
    raise AssertionError('Timed out waiting for sandbox test state')


class FakeProvider:
    def __init__(self):
        self.queue=Queue();self.removed=[];self.calls=[]
    def create(self,name):
        self.calls.append(('create',name));return 'remote-private-id'
    def prepare(self,sandbox_id,program):self.calls.append(('prepare',program))
    def events(self,sandbox_id):
        yield {'type':'state','state':'compiling'}
        yield {'type':'state','state':'running'}
        yield {'type':'output','text':'Value: '}
        action,text=self.queue.get(timeout=4)
        if action=='stop':return
        yield {'type':'output','text':'Received: '+text}
        yield {'type':'done','status':'success','exitCode':0,'reason':'Program finished.'}
    def input(self,sandbox_id,action,text=''):self.queue.put((action,text))
    def terminate(self,sandbox_id):
        self.removed.append(sandbox_id);self.queue.put(('stop',''))


class ProgramValidationTests(SimpleTestCase):
    def test_valid_languages_and_explicit_compilers(self):
        for language,source in [('C','int main(){return 0;}'),('CPP','int main(){return 0;}'),('PYTHON','print(1)')]:
            result=cloud.validate_program({'language':language,'source':source})
            self.assertEqual(result['language'],language)
            self.assertEqual(result['run_seconds'],120)
        self.assertEqual(cloud.validate_program({'language':'C','source':'int main(){}','options':{'standard':'c23'}})['flags'][0],'-std=c2x')

    def test_unsafe_paths_flags_and_oversized_payloads_rejected(self):
        for payload in [
            {'language':'JAVA','source':'a'},
            {'language':'C','files':[{'path':'../main.c','contents':'x'}]},
            {'language':'CPP','source':'x','options':{'standard':'c++20; curl bad'}},
            {'language':'C','source':'x'*65537},
            {'language':'PYTHON','source':'\0'},
            {'language':'PYTHON','source':' '},
            {'language':'C','files':[{'path':'main.c','contents':'x'},{'path':'MAIN.c','contents':'x'}]},
        ]:
            with self.subTest(payload=str(payload)[:80]),self.assertRaises(ValueError):cloud.validate_program(payload)

    def test_config_does_not_expose_secret_values(self):
        with patch.dict(os.environ,{name:'secret-value' for name in cloud.NAMES}):
            result=cloud.capabilities();self.assertTrue(result['ready']);self.assertNotIn('secret-value',json.dumps(result))


class BrokerTests(SimpleTestCase):
    def setUp(self):
        self.provider=FakeProvider();self.manager=cloud.RunManager(lambda:self.provider)
        self.program=cloud.validate_program({'language':'C','source':'int main(){}'})
    def tearDown(self):
        for run in self.manager.runs.values():
            if run.lease:self.manager.stop(run)

    def test_live_input_output_and_cleanup(self):
        run=self.manager.start(1,'login-A',self.program)
        wait_for(lambda:run.output=='Value: ')
        self.assertEqual(cloud.snapshot(run)['terminal'],'Value: ')
        self.provider.input(run.sandbox_id,'input','42\n')
        wait_for(lambda:run.state=='ended')
        self.assertEqual(run.status,'success');self.assertFalse(run.lease)
        self.assertEqual(cloud.snapshot(run,7)['terminal'],'Received: 42\n')
        self.assertNotIn('remote-private-id',json.dumps(cloud.snapshot(run)))

    def test_user_and_login_boundaries_and_cursor_validation(self):
        run=self.manager.start(1,'login-A',self.program)
        for user,login in [(2,'login-A'),(1,'login-B')]:
            with self.assertRaises(LookupError):self.manager.get(run.id,user,login)
        for value in [-1,True,100000]:
            with self.assertRaises(ValueError):cloud.snapshot(run,value)
        with self.assertRaises(ValueError):self.manager.start(1,'login-A',self.program)

    def test_stop_cleans_and_does_not_turn_into_runner_error(self):
        run=self.manager.start(1,'login-A',self.program)
        wait_for(lambda:run.state=='running');self.manager.stop(run)
        wait_for(lambda:not run.lease)
        self.assertEqual(run.status,'stopped');self.assertEqual(run.state,'ended')
        self.assertTrue(self.provider.removed)

    def test_prepare_failure_still_terminates(self):
        self.provider.prepare=MagicMock(side_effect=RuntimeError('secret-provider-detail'))
        run=self.manager.start(1,'login-A',self.program)
        wait_for(lambda:run.state=='ended')
        self.assertEqual(run.status,'runner_error');self.assertFalse(run.lease)
        self.assertNotIn('secret-provider-detail',run.output)

    def test_stop_during_creation_cleans_late_sandbox(self):
        release=threading.Event();entered=threading.Event()
        def create(name):entered.set();release.wait(3);return 'late-sandbox'
        self.provider.create=create
        run=self.manager.start(1,'login-A',self.program);entered.wait(1)
        self.manager.stop(run);release.set()
        wait_for(lambda:not run.lease)
        self.assertIn('late-sandbox',self.provider.removed)
        self.assertFalse(any(call[0]=='prepare' for call in self.provider.calls))

    def test_concurrency_cap(self):
        with patch.dict(os.environ,{'RENDER_SANDBOX_MAX_ACTIVE':'1'}):
            self.manager.start(1,'login-A',self.program)
            with self.assertRaises(ValueError):self.manager.start(2,'login-B',self.program)


class CloudAPITests(TestCase):
    def setUp(self):
        self.user=PortalUser.objects.create_user(username='cloud-student',role='STUDENT')
        self.client=Client(enforce_csrf_checks=True);self.client.force_login(self.user)
        session=self.client.session;session[TOKEN_KEY]=digest('a'*64);session.save()
        self.client.get('/online-compiler/',HTTP_X_COMPILER_TAB='a'*64)
        self.csrf=self.client.cookies[settings.CSRF_COOKIE_NAME].value
        self.provider=FakeProvider();self.manager=cloud.RunManager(lambda:self.provider)
    def tearDown(self):
        for run in self.manager.runs.values():
            if run.lease:self.manager.stop(run)
    def post(self,data,**kwargs):
        return self.client.post('/api/compiler/sandbox/terminal',json.dumps(data),content_type='application/json',HTTP_X_COMPILER_TAB='a'*64,HTTP_X_CSRFTOKEN=self.csrf,**kwargs)

    @patch('compiler_portal.render_sandbox.capabilities',return_value={'ready':True,'message':'Ready'})
    def test_authenticated_live_api(self,cap):
        with patch.object(cloud,'manager',self.manager):
            response=self.post({'action':'start','language':'PYTHON','source':'print(input())'})
            self.assertEqual(response.status_code,200,response.content)
            run=self.manager.runs[response.json()['sessionId']];wait_for(lambda:run.state=='running')
            self.assertEqual(self.post({'action':'input','sessionId':run.id,'text':'Asha\n'}).status_code,200)
            wait_for(lambda:run.state=='ended')
            result=self.post({'action':'status','sessionId':run.id}).json()
            self.assertEqual(result['status'],'success');self.assertIn('Asha',result['terminal'])
            self.assertEqual(self.post({'action':'status','sessionId':'not-owned'}).status_code,404)

    def test_csrf_tab_and_configuration_checks(self):
        self.assertEqual(self.client.post('/api/compiler/sandbox/terminal','{}',content_type='application/json',HTTP_X_COMPILER_TAB='a'*64).status_code,403)
        self.assertEqual(self.client.post('/api/compiler/sandbox/terminal','{}',content_type='application/json',HTTP_X_CSRFTOKEN=self.csrf).status_code,401)
        with patch('compiler_portal.render_sandbox.capabilities',return_value={'ready':False,'message':'Configure Render'}):
            self.assertEqual(self.post({'action':'start','language':'C','source':'x'}).status_code,503)

    @patch('compiler_portal.render_sandbox.capabilities',return_value={'ready':True,'message':'Ready'})
    def test_logout_stops_owned_runs(self,cap):
        with patch.object(cloud,'manager',self.manager):
            response=self.post({'action':'start','language':'C','source':'int main(){}'})
            run=self.manager.runs[response.json()['sessionId']]
            wait_for(lambda:run.state=='running')
            response=self.client.post('/accounts/logout/',{'csrfmiddlewaretoken':self.csrf})
            self.assertEqual(response.status_code,302)
            wait_for(lambda:run.stopped)


    @patch('compiler_portal.render_sandbox.capabilities',return_value={'ready':True,'message':'Ready'})
    def test_tab_session_end_stops_owned_runs(self,cap):
        with patch.object(cloud,'manager',self.manager):
            result=self.post({'action':'start','language':'C','source':'int main(){}'})
            run=self.manager.runs[result.json()['sessionId']]
            wait_for(lambda:run.state=='running')
            response=self.client.post('/compiler-tab/end',HTTP_ORIGIN='http://testserver')
            self.assertEqual(response.status_code,200)
            wait_for(lambda:run.stopped)

    @patch('compiler_portal.render_sandbox.capabilities',return_value={'ready':True,'message':'Ready'})
    def test_bad_cursor_and_long_input_have_no_remote_side_effect(self,cap):
        with patch.object(cloud,'manager',self.manager):
            result=self.post({'action':'start','language':'C','source':'int main(){}','after':1})
            self.assertEqual(result.status_code,400);self.assertEqual(len(self.manager.runs),0)
            result=self.post({'action':'start','language':'C','source':'int main(){}'})
            run=self.manager.runs[result.json()['sessionId']];wait_for(lambda:run.state=='running')
            self.assertEqual(self.post({'action':'input','sessionId':run.id,'text':'ignored','after':99999}).status_code,400)
            self.assertEqual(self.post({'action':'input','sessionId':run.id,'text':'x'*5000}).status_code,400)
            self.assertEqual(run.state,'running')


class SDKContractTests(SimpleTestCase):
    def test_create_policy_and_no_forwarded_secrets(self):
        from render import Render
        from render.sandbox import NetworkPolicy
        fake=MagicMock();fake.sandboxes.create.return_value=SimpleNamespace(id='remote')
        with patch('render.Render',return_value=fake),patch.dict(os.environ,{name:'configuration' for name in cloud.NAMES}):
            provider=cloud.RenderProvider();self.assertEqual(provider.create('test'),'remote')
        options=fake.sandboxes.create.call_args.kwargs
        self.assertEqual(options['network_policy'].type,'deny-all')
        self.assertEqual(options['expose_ports'],[]);self.assertEqual(options['env'],{})
        self.assertEqual(options['timeout_seconds'],300);self.assertFalse(options['wait'])

    def test_input_is_uploaded_as_data_and_helper_uses_isolated_mode(self):
        from render.sandbox import SandboxExecExit
        uploaded=[];fake=MagicMock()
        fake.sandboxes.exec.return_value=iter([SandboxExecExit(exit_code=0)])
        fake.sandboxes.copy_to.side_effect=lambda sid,local,remote:uploaded.append((remote,__import__('pathlib').Path(local).read_text(encoding='utf-8')))
        with patch('render.Render',return_value=fake),patch.dict(os.environ,{name:'configuration' for name in cloud.NAMES}):
            provider=cloud.RenderProvider();provider.input('remote','input',"Asha; $(echo unsafe)\n")
        self.assertEqual(json.loads(uploaded[0][1])['text'],"Asha; $(echo unsafe)\n")
        command=fake.sandboxes.exec.call_args.args[1]
        self.assertIn('python3 -I -c',command)
        self.assertNotIn('Asha',command)


class OperatorCommandTests(SimpleTestCase):
    def test_missing_config_never_creates_cloud_compute(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError
        with patch.dict(os.environ,{name:'' for name in cloud.NAMES}),patch('compiler_portal.management.commands.configure_render_sandbox.RenderProvider') as provider:
            with self.assertRaises(CommandError):call_command('configure_render_sandbox')
            provider.assert_not_called()
