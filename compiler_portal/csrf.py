import logging
from django.shortcuts import render
logger=logging.getLogger(__name__)

def failure(request,reason=''):
    # Diagnostic categories exclude cookies, credentials and raw request data.
    category='origin' if 'Origin' in reason or 'Referer' in reason else 'missing_cookie' if 'cookie' in reason else 'token'
    logger.warning('CSRF rejected request category=%s',category)
    allowed={'/accounts/teacher/login/','/accounts/admin/login/','/accounts/login/','/admin/login/'}
    retry=request.path if request.path in allowed else '/accounts/login/'
    return render(request,'compiler_csrf_failure.html',{'retry_url':retry},status=403)
