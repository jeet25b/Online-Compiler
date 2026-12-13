from .authentication import IdentifierLoginForm, TeacherLoginForm, AdminLoginForm
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie, csrf_protect
from django.views.decorators.http import require_POST

class CompilerLogin(LoginView):
    authentication_form = IdentifierLoginForm
    login_role = 'All users'
    template_name = 'compiler_login.html'
    redirect_authenticated_user = True
    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), 'login_role': self.login_role, 'csrf_cookie_name': settings.CSRF_COOKIE_NAME}

    def get_success_url(self):
        user = getattr(getattr(self, 'request', None), 'user', None)
        if user is not None and user.is_authenticated:
            if self.login_role == 'Teacher' and user.has_portal_role('TEACHER') and not user.is_superuser:
                return '/portal/teacher/'
            if user.is_active and user.is_staff and (user.is_superuser or user.has_portal_role('ADMIN')):
                return '/admin/'
            if user.has_portal_role('TEACHER') and not user.is_superuser:
                return '/portal/teacher/'
            return '/online-compiler/'
        if self.login_role == 'Administrator': return '/admin/'
        if self.login_role == 'Teacher': return '/portal/teacher/'
        return '/online-compiler/'
    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.session['portal_active_role'] = 'TEACHER' if self.login_role == 'Teacher' and self.request.user.has_portal_role('TEACHER') else 'ADMIN' if self.request.user.is_superuser or self.request.user.has_portal_role('ADMIN') else 'TEACHER' if self.request.user.has_portal_role('TEACHER') else self.request.user.role
        self.request.session.set_expiry(0)
        return response

class TeacherLogin(CompilerLogin):
    authentication_form = TeacherLoginForm
    login_role = 'Teacher'

class AdminLogin(CompilerLogin):
    authentication_form = AdminLoginForm
    login_role = 'Administrator'

class CompilerPassword(PasswordChangeView):
    template_name = 'compiler_password.html'
    success_url = '/oracle-sql/'

@login_required
@ensure_csrf_cookie
def home(request):
    return render(request,'compiler_selection.html')

@login_required
@ensure_csrf_cookie
def workspace(request):
    return render(request, 'oracle_sql_workspace.html', {
        'is_teacher': False, 'is_student': False, 'can_manage_compiler_tabs': False,
    })

@require_POST
@csrf_protect
def sign_out(request):
    from workbench.views import current_oracle_session, _close_oracle_session
    state = current_oracle_session(request, touch=False)
    if state:
        _close_oracle_session(state)
    from .render_sandbox import manager
    import hashlib
    manager.stop_owner(request.user.pk,hashlib.sha256((request.session.session_key or '').encode()).hexdigest())
    logout(request)
    if request.path.startswith('/api/'):
        return JsonResponse({'success': True, 'redirect': '/accounts/login/'})
    return redirect('/accounts/login/')

def health(request):
    return JsonResponse({'status': 'ok'})
