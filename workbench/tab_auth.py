"""Require a tab-held capability in addition to the shared portal cookie."""
import hashlib
import re
from django.contrib.auth import logout
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect

HEADER = 'X-Compiler-Tab'
TOKEN_KEY = 'compiler_tab_hash'
COMPILER_PAGES = {'/portal/compiler/PYTHON/', '/portal/compiler/C/', '/portal/compiler/CPP/', '/portal/compiler/c/', '/portal/compiler/cpp/', '/oracle-sql/', '/oraclesql/workspace/', '/LabVerse', '/LabVerse/', '/oraclesql/', '/compiler/file-checker/', '/compiler/shared-code/'}
LOGIN_PATHS = {'/accounts/teacher/login/', '/accounts/admin/login/', '/api/portal/login', '/accounts/login/', '/admin/login/'}

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest() if re.fullmatch(r'[a-f0-9]{64}', value or '') else ''

BOOT = r"""<script>
(()=>{
 if(window.compilerTabInstalled)return;window.compilerTabInstalled=true;
 const key='compiler-tab-key-v1';
 const read=()=>{try{return sessionStorage.getItem(key)||'';}catch{return '';}};
 const make=()=>{let token=read();if(!token){token=Array.from(crypto.getRandomValues(new Uint8Array(32)),b=>b.toString(16).padStart(2,'0')).join('');sessionStorage.setItem(key,token);}return token;};
 const original=window.fetch.bind(window);
 window.fetch=(input,options)=>{const req=new Request(input,options);if(new URL(req.url).origin===location.origin){const headers=new Headers(req.headers);headers.set('X-Compiler-Tab',make());return original(new Request(req,{headers}));}return original(req);};
 document.addEventListener('submit',event=>{const form=event.target;if(!(form instanceof HTMLFormElement)||form.method.toLowerCase()!=='post')return;if(new URL(form.action).origin!==location.origin)return;let field=form.querySelector('input[name="compiler_tab_token"]');if(!field){field=document.createElement('input');field.type='hidden';field.name='compiler_tab_token';form.append(field);}field.value=make();},true);
 window.addEventListener('pageshow',event=>{if(event.persisted&&document.body?.dataset.compilerTabProtected==='true')location.reload();});

 const protectedPaths=new Set(['/portal/compiler/PYTHON/', '/portal/compiler/C/','/portal/compiler/CPP/','/portal/compiler/c/','/portal/compiler/cpp/','/oracle-sql/','/compiler/file-checker/','/compiler/shared-code/']);
 document.addEventListener('click',event=>{
  if(event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  const link=event.target instanceof Element?event.target.closest('a[href]'):null;
  if(!link||link.hasAttribute('download')||(link.target&&link.target!=='_self'))return;
  const url=new URL(link.href,location.href);
  const csrf=document.querySelector('[name=csrfmiddlewaretoken]')?.value||decodeURIComponent(document.cookie.match(/(?:^|; )ora_csrf=([^;]*)/)?.[1]||'');
  if(url.origin!==location.origin||!protectedPaths.has(url.pathname)||!read()||!csrf)return;
  event.preventDefault();
  if(url.href===location.href)return;
  const form=document.createElement('form');form.method='POST';form.action=url.href;form.hidden=true;
  for(const [name,value] of Object.entries({compiler_tab_token:read(),csrfmiddlewaretoken:csrf,compiler_navigation:'1'})){
   const input=document.createElement('input');input.type='hidden';input.name=name;input.value=value;form.append(input);
  }
  document.body.append(form);form.submit();
 });

})();
</script>"""


LOADING_SHELL = r"""<!doctype html><html lang="en" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Opening workspace · Online Oracle Compiler</title>""" + "<script>try{document.documentElement.dataset.theme=localStorage.getItem('ooc-color-mode')==='light'?'light':'dark';}catch{document.documentElement.dataset.theme='dark';}</script><style>html{background:#0b1220;color:#e8eef8;color-scheme:dark}html[data-theme=light]{background:#f7f9fc;color:#172033;color-scheme:light}body{background:inherit}html[data-theme=dark]{--surface:#0b1220;--surface-2:#131f30;--text:#e8eef8;--muted:#9caec4;--border:#2a3b52}html[data-theme=light]{--surface:#fff;--surface-2:#f3f6fb;--text:#172033;--muted:#52647a;--border:#d9e1ec}</style>" + r"""<style>body{margin:0;min-height:100vh;display:grid;place-items:center;font:14px/1.6 system-ui;background:var(--surface);color:var(--text)}.page-loading{display:flex;align-items:center;gap:14px;padding:24px}.page-loading-mark{display:grid;place-items:center;width:44px;height:44px;border:1px solid var(--border);border-radius:13px;font-size:22px}.page-loading strong{display:block;font-size:14px}.page-loading p{margin:2px 0;color:var(--muted);font-size:13px}</style></head><body><div class="page-loading" role="status" aria-live="polite"><span class="page-loading-mark" aria-hidden="true">O</span><div><strong>Online Oracle Compiler</strong><p>Opening your workspace…</p></div></div></body></html>"""

class CompilerTabMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    def process_view(self, request, view_func, view_args, view_kwargs):
        if getattr(request, '_compiler_navigation', False):
            request.method = 'GET'
        return None

    def close(self, request):
        if request.user.is_authenticated:
            from compiler_portal.render_sandbox import manager
            login=hashlib.sha256((request.session.session_key or '').encode()).hexdigest()
            manager.stop_owner(request.user.pk,login)
        from .views import _oracle_sessions, _close_oracle_session, _lock
        with _lock:
            state = _oracle_sessions.get(request.session.session_key)
        _close_oracle_session(state)
        from oraplay.oracle_service import close_remote_oracle_session
        close_remote_oracle_session(request.session.session_key)
        logout(request)
    def __call__(self, request):
        from django.conf import settings
        login = getattr(settings, 'COMPILER_TAB_LOGIN_URL', '/portal/')
        if request.path == '/compiler-tab/end':
            # This endpoint accepts only same-origin scripted POSTs; no GET logout.
            expected = request.build_absolute_uri('/').rstrip('/')
            if request.method != 'POST' or request.headers.get('Origin') != expected:
                return HttpResponse(status=403)
            self.close(request)
            response = JsonResponse({'next': login})
            response.delete_cookie('ora_compiler_session', samesite='Strict')
            response['Cache-Control'] = 'no-store'
            return response
        was_authenticated = request.user.is_authenticated
        page = request.path in COMPILER_PAGES
        api = request.path.startswith(('/api/compiler/', '/api/teacher/project-')) or request.path in {'/api/connect', '/api/connect-saved', '/api/disconnect', '/api/status', '/api/execute', '/api/explain', '/api/objects', '/api/files'} or request.path.startswith(('/api/objects/', '/api/files/'))
        navigation = (page and request.method == 'POST' and request.POST.get('compiler_navigation') == '1'
                      and request.headers.get('Origin') == request.build_absolute_uri('/').rstrip('/'))
        supplied = request.headers.get(HEADER, '') or (request.POST.get('compiler_tab_token', '') if page and request.method == 'POST' else '')
        token_digest = digest(supplied)
        bound = request.session.get(TOKEN_KEY, '')
        bound_digests = set(bound if isinstance(bound, (list, tuple, set)) else ([bound] if bound else []))
        valid = bool(token_digest and token_digest in bound_digests)
        # A same-origin bootstrap GET can bind a fresh capability for a newly
        # opened tab. Keep earlier tab capabilities valid in the same login.
        if page and request.method == 'GET' and was_authenticated and token_digest and not valid and len(bound_digests) < 20:
            bound_digests.add(token_digest)
            request.session[TOKEN_KEY] = sorted(bound_digests)
            valid = True
        if page and not was_authenticated:
            response = redirect(login)
            response.delete_cookie('ora_compiler_session', samesite='Strict')
            return response
        if api and (not was_authenticated or not valid):
            return JsonResponse({'error': 'Open the compiler in the signed-in tab, or sign in again.', 'sessionExpired': True, 'next': login}, status=401)
        if page and request.method == 'POST' and not valid:
            if navigation and was_authenticated:
                # A protected-link POST has no side effects. If browser session
                # rotation raced the sessionStorage token, discard the body and
                # serve the normal tab bootstrap shell; never reset the login.
                response = HttpResponse(LOADING_SHELL.replace('</body>', '<script>location.replace('+repr(request.path)+');</script></body>'))
                response['Cache-Control'] = 'no-store'
                return response
            return HttpResponse('Your tab session could not be verified. Refresh the page and submit again.', status=403)
        if page and not valid:
            # Navigation cannot attach a custom header. Bootstrap from tab-only
            # storage before returning any authenticated compiler document.
            script = r"""<script>(async()=>{try{
const key='compiler-tab-key-v1';let token=sessionStorage.getItem(key);
if(!token){token=Array.from(crypto.getRandomValues(new Uint8Array(32)),b=>b.toString(16).padStart(2,'0')).join('');sessionStorage.setItem(key,token);}
const response=await fetch(location.href,{headers:{'X-Compiler-Tab':token},cache:'no-store',credentials:'same-origin'});
if(!response.ok||response.headers.get('X-Compiler-Tab-Verified')!=='1')throw new Error('Workspace verification failed');
const html=await response.text(),page=new DOMParser().parseFromString(html,'text/html');
await Promise.all([...page.querySelectorAll('link[rel="stylesheet"][href]')].map(source=>new Promise(resolve=>{
 const href=new URL(source.getAttribute('href'),location.href);if(href.origin!==location.origin){resolve();return;}
 const link=document.createElement('link');link.rel='preload';link.as='style';link.href=href.href;let timer;
 const finish=()=>{clearTimeout(timer);resolve();};link.onload=finish;link.onerror=finish;timer=setTimeout(finish,8000);document.head.append(link);
})));
document.open();document.write(html);document.close();
}catch(error){document.body.textContent='Unable to open this workspace tab. Refresh this page or open it from the signed-in workspace.';}})();</script>"""
            response = HttpResponse(LOADING_SHELL.replace('</body>',script+'</body>'))
            response['Cache-Control'] = 'no-store'
            return response
        if navigation:
            # CsrfViewMiddleware still validates this POST via process_view.
            # Only after CSRF passes do we expose a GET to the read-only page.
            request._compiler_navigation = True
        response = self.get_response(request)
        if not was_authenticated and request.user.is_authenticated and request.path in LOGIN_PATHS:
            token = supplied or request.POST.get('compiler_tab_token', '')
            if not digest(token):
                self.close(request)
                return HttpResponse('Enable JavaScript and sign in again.',status=403)
            request.session[TOKEN_KEY] = digest(token)
        if response.status_code == 200 and not response.streaming and 'text/html' in response.get('Content-Type','') and not response.get('Content-Encoding'):
            content=response.content
            position=content.lower().find(b'>',content.lower().find(b'<head'))
            if position>=0:
                content=content[:position+1]+BOOT.encode()+content[position+1:]
                if page:
                    content=re.sub(br'<body\b',b'<body data-compiler-tab-protected="true"',content,count=1)
                response.content=content
                if response.has_header('Content-Length'):response['Content-Length']=str(len(content))
        if page:
            response['X-Compiler-Tab-Verified']='1'
            response['Cache-Control']='no-store'
        return response
