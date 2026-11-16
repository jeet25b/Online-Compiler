"""Safe request timings: never log SQL, passwords, tokens or query parameters."""
import logging
import time
from django.conf import settings
logger = logging.getLogger(__name__)

class SlowRequestMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        started = time.monotonic()
        response = self.get_response(request)
        elapsed = time.monotonic() - started
        if elapsed >= getattr(settings, 'SLOW_REQUEST_SECONDS', 2.0):
            match = getattr(request, 'resolver_match', None)
            route = getattr(match, 'route', None) or 'unmatched'
            logger.warning('Slow request method=%s route=%s status=%s duration_ms=%d',
                request.method, route, response.status_code, round(elapsed * 1000))
        return response
