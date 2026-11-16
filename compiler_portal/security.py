import time
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse, HttpResponse

class CompilerSecurityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        if request.path.startswith('/api/') and not request.user.is_authenticated:
            return JsonResponse({'error': 'Sign in to the compiler.'}, status=401)
        if request.method == 'POST' and request.path in {'/accounts/teacher/login/', '/accounts/admin/login/', '/accounts/login/', '/accounts/register/', '/accounts/password-reset/', '/accounts/resend-verification/', '/accounts/verify-email/'}:
            # One process is required for Oracle sessions and this local cache limiter.
            bucket = int(time.time() // 300)
            key = f'compiler-login:{request.META.get("REMOTE_ADDR", "unknown")}:{bucket}'
            count = cache.get(key, 0)
            if count >= 10:
                return HttpResponse('Too many account requests. Try again in five minutes.', status=429)
            cache.set(key, count + 1, 300)
        response = self.get_response(request)
        if request.path.startswith(('/api/', '/accounts/', '/oracle-sql/')):
            response['Cache-Control'] = 'no-store'
        response['Referrer-Policy'] = 'same-origin'
        return response
