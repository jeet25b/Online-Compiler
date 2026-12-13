from unittest.mock import patch
from django.test import TestCase, Client, override_settings, SimpleTestCase
from django.http import HttpResponse
from django.contrib.auth import get_user_model
from workbench.tab_auth import digest

@override_settings(ROOT_URLCONF='oraplay.urls')
class CompilerTabTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(username='tab-policy-user',password='Secure-tab-test-82753',role='ADMIN')
        self.client.force_login(self.user)
        session=self.client.session
        session['compiler_tab_hash']=digest('a'*64)
        session.save()
    def test_cookie_alone_gets_gate_not_compiler(self):
        response=self.client.get('/oracle-sql/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'Opening your workspace')
        self.assertContains(response,'ooc-color-mode')
        self.assertContains(response,'role="status"')
        self.assertNotIn('X-Compiler-Tab-Verified',response.headers)
        self.assertNotContains(response,'id="ideShell"')
    def test_tab_key_allows_refresh(self):
        for _ in range(2):
            response=self.client.get('/oracle-sql/',HTTP_X_COMPILER_TAB='a'*64)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['X-Compiler-Tab-Verified'],'1')
            self.assertContains(response,'id="ideShell"')
    def test_cookie_alone_cannot_use_execution_api(self):
        response=self.client.post('/api/execute',data='{}',content_type='application/json')
        self.assertEqual(response.status_code,401)
    def test_wrong_tab_key_is_rejected(self):
        self.assertEqual(self.client.get('/api/status',HTTP_X_COMPILER_TAB='b'*64).status_code,401)
    def test_valid_tab_key_reaches_status(self):
        response=self.client.get('/api/status',HTTP_X_COMPILER_TAB='a'*64,HTTP_ORIGIN='https://testserver',secure=True)
        self.assertEqual(response.status_code,200)
    def test_new_tab_can_end_old_session_only_same_origin(self):
        self.assertEqual(self.client.post('/compiler-tab/end',HTTP_ORIGIN='https://evil.example').status_code,403)
        with patch('workbench.views._close_oracle_session'), patch('oraplay.oracle_service.close_remote_oracle_session'):
            response=self.client.post('/compiler-tab/end',HTTP_ORIGIN='http://testserver')
        self.assertEqual(response.status_code,200)
        self.assertNotIn('_auth_user_id',self.client.session)
    def test_anonymous_compiler_cannot_use_independent_cookie(self):
        client=Client()
        client.cookies['ora_compiler_session']='obsolete-independent-token'
        self.assertEqual(client.get('/oracle-sql/').status_code,302)

    def test_login_binds_tab_token(self):
        from django.urls import resolve, Resolver404
        client=Client()
        try:
            resolve('/accounts/login/')
            response=client.post('/accounts/login/',{'username':self.user.username,'password':'Secure-tab-test-82753','compiler_tab_token':'c'*64})
            self.assertEqual(response.status_code,302)
        except Resolver404:
            response=client.post('/api/portal/login',data={'username':self.user.username,'password':'Secure-tab-test-82753'},content_type='application/json',HTTP_X_COMPILER_TAB='c'*64,HTTP_ORIGIN='https://testserver',secure=True)
            self.assertEqual(response.status_code,200)
        self.assertEqual(client.session['compiler_tab_hash'],digest('c'*64))

    def test_bootstrap_javascript_success_does_not_redirect(self):
        import json, re, shutil, subprocess
        if not shutil.which('node'): self.skipTest('Node is required for browser-script regression check')
        response=self.client.get('/oracle-sql/')
        script=next(code for code in re.findall(r'<script>(.*?)</script>',response.content.decode(),re.S) if 'document.write(html)' in code)
        harness = r"""
const vm=require('vm');
const script=JSON.parse(process.argv[1]);
async function check(valid, resetOk){
 let writes=0, redirects=0, resets=0, stylesReady=false;
 const context={URL,setTimeout,clearTimeout,DOMParser:class{parseFromString(){return {querySelectorAll:()=>[{getAttribute:()=>'/portal/assets/theme.css'}]};}},sessionStorage:{getItem:()=>valid?'a'.repeat(64):null},
 location:{href:'https://compiler.example/oracle-sql/',origin:'https://compiler.example',replace:()=>redirects++},
 document:{head:{append(link){Promise.resolve().then(()=>{stylesReady=true;link.onload();});}},createElement:()=>({}),body:{textContent:''},open:()=>{},write:()=>{if(!stylesReady)throw Error('Mounted before styles loaded');writes++;},close:()=>{}},
 fetch:async url=>{if(url==='/compiler-tab/end'){resets++;return {ok:resetOk};}return {ok:true,headers:{get:()=>'1'},text:async()=>'<html>Compiler</html>'};}};
 await vm.runInNewContext(script,context);
 if(valid && (writes!==1||redirects!==0||resets!==0))throw Error('Successful mount redirected');
 if(!valid&&resetOk&&(redirects!==1||resets!==1))throw Error('Missing tab key did not sign out');
 if(!valid&&!resetOk&&(redirects!==0||!context.document.body.textContent))throw Error('Reset failure loops instead of showing a message');
}
(async()=>{await check(true,true);await check(false,true);await check(false,false);})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        result=subprocess.run(['node','-e',harness,json.dumps(script)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)


class ProtectedFormTokenTests(SimpleTestCase):
    def test_publish_post_keeps_method_and_body(self):
        from django.test import RequestFactory
        from types import SimpleNamespace
        from workbench.tab_auth import CompilerTabMiddleware
        request=RequestFactory().post('/compiler/shared-code/',{'compiler_tab_token':'a'*64,'title':'Example','code':'select 1 from dual'})
        request.user=SimpleNamespace(is_authenticated=True)
        request.session={'compiler_tab_hash':digest('a'*64)}
        def handler(request):
            self.assertEqual(request.method,'POST')
            self.assertEqual(request.POST['title'],'Example')
            return HttpResponse('Published')
        response=CompilerTabMiddleware(handler)(request)
        self.assertEqual(response.content,b'Published')
    def test_stale_navigation_token_recovers_to_bootstrap_without_signout(self):
        from django.test import RequestFactory
        from types import SimpleNamespace
        from workbench.tab_auth import CompilerTabMiddleware
        request=RequestFactory().post('/portal/compiler/CPP/',{'compiler_navigation':'1','compiler_tab_token':'b'*64},HTTP_ORIGIN='http://testserver')
        request.user=SimpleNamespace(is_authenticated=True)
        request.session={'compiler_tab_hash':digest('a'*64)}
        response=CompilerTabMiddleware(lambda r:self.fail('Stale navigation must not reach the page view'))(request)
        self.assertEqual(response.status_code,200)
        self.assertIn(b'location.replace',response.content)
        self.assertIn(b'/portal/compiler/CPP/',response.content)
        self.assertIn('no-store',response['Cache-Control'])

    def test_invalid_form_token_is_not_silently_reloaded(self):
        from django.test import RequestFactory
        from types import SimpleNamespace
        from workbench.tab_auth import CompilerTabMiddleware
        request=RequestFactory().post('/compiler/shared-code/',{'compiler_tab_token':'b'*64})
        request.user=SimpleNamespace(is_authenticated=True)
        request.session={'compiler_tab_hash':digest('a'*64)}
        response=CompilerTabMiddleware(lambda r: self.fail('Invalid POST reached view'))(request)
        self.assertEqual(response.status_code,403)


class NavigationCookieTests(SimpleTestCase):
    def test_cookie_only_navigation_avoids_extra_fetch(self):
        import shutil, subprocess
        from .tab_auth import BOOT
        if not shutil.which('node'):
            self.skipTest('Node required')
        harness = r'''
const vm=require('vm'),assert=require('assert/strict');
const handlers={},forms=[];
class Element { closest(){return this;} hasAttribute(){return false;} }
const link=new Element();link.href='https://compiler.example/compiler/file-checker/';link.target='';
const document={
 cookie:'ora_csrf=csrf-cookie-value',body:{append(form){forms.push(form);}},
 querySelector(){return null;},
 addEventListener(name,fn){handlers[name]=fn;},
 createElement(){return {append(input){(this.fields||=[]).push(input);},submit(){this.submitted=true;}};}
};
const window={fetch(){throw Error('Navigation should not fetch');},addEventListener(){}};
vm.runInNewContext(process.argv[1],{window,document,sessionStorage:{getItem:()=>'a'.repeat(64)},Element,URL,
 location:{href:'https://compiler.example/oracle-sql/',origin:'https://compiler.example'},Request,Headers});
let prevented=false;
handlers.click({defaultPrevented:false,button:0,target:link,preventDefault(){prevented=true;}});
assert.equal(prevented,true);assert.equal(forms.length,1);assert.equal(forms[0].submitted,true);
assert.equal(forms[0].method,'POST');
assert.equal(forms[0].fields.find(x=>x.name==='csrfmiddlewaretoken').value,'csrf-cookie-value');
assert.equal(forms[0].fields.find(x=>x.name==='compiler_tab_token').value,'a'.repeat(64));
'''
        code = BOOT.removeprefix('<script>').removesuffix('</script>')
        result = subprocess.run(['node', '-e', harness, code], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
