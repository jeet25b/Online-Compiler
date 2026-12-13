"""Authenticated C/C++ pages with Render execution and optional browser fallback."""
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse, HttpResponseNotAllowed
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

@login_required
@ensure_csrf_cookie
def compiler_page(request, language):
    language = language.upper()
    if language not in {'C', 'CPP'}:
        raise Http404
    if request.method not in {'GET','POST'} or (request.method == 'POST' and not getattr(request, '_compiler_navigation', False)):
        return HttpResponseNotAllowed(['GET'])
    response = render(request, 'native-compiler.html', {'language': language, 'language_label': 'C' if language == 'C' else 'C++', 'portal_role': request.user.role})
    response['Cache-Control'] = 'no-store'
    response['Cross-Origin-Opener-Policy'] = 'same-origin'
    response['Cross-Origin-Embedder-Policy'] = 'require-corp'
    return response

@login_required
@require_GET
def browser_status(request):
    return JsonResponse({'ready': False, 'message': 'Execution uses Render sandboxes or the optional browser runner. GDB debugging is unavailable.'})
