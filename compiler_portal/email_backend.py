"""Transactional email over HTTPS; no SMTP port dependency on Render Free."""
import json
import logging
from urllib.error import HTTPError
from email.utils import parseaddr
from html import escape
from urllib.request import Request, urlopen
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)


def log_email_http_failure(provider, error):
    """Record only classified diagnostics, never provider bodies or credentials."""
    provider_code = 'unknown'
    reason = 'request_rejected'
    try:
        details = json.loads(error.read(8192))
        code = details.get('code', '') if isinstance(details, dict) else ''
        if code in {'unauthorized', 'permission_denied', 'invalid_parameter', 'missing_parameter', 'not_enough_credits', 'too_many_requests'}:
            provider_code = code
        message = str(details.get('message', '')).lower() if isinstance(details, dict) else ''
        if 'ip' in message and any(word in message for word in ('unauthor', 'not authorized', 'unrecogn', 'not verified', 'whitelist', 'block')):
            reason = 'sender_server_ip_not_authorized'
        elif any(word in message for word in ('not activated', 'not enabled', 'activation', 'suspended')):
            reason = 'transactional_account_not_enabled'
        elif 'sender' in message:
            reason = 'sender_configuration'
        elif 'key' in message or error.code == 401:
            reason = 'api_key_rejected'
        elif error.code == 429:
            reason = 'rate_or_credit_limit'
    except Exception:
        pass
    logger.warning('Email delivery failed provider=%s http_status=%s code=%s reason=%s',
        provider, error.code, provider_code, reason)


class HttpsEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        brevo_key=getattr(settings,'BREVO_API_KEY','').strip()
        resend_key=getattr(settings,'RESEND_API_KEY','').strip()
        if not (brevo_key or resend_key) or not settings.DEFAULT_FROM_EMAIL:
            if self.fail_silently: return 0
            raise RuntimeError('Account email delivery is not configured.')
        sent=0
        for message in email_messages:
            if not message.recipients():continue
            html=next((value[0] for value in getattr(message,'alternatives',[]) if value[1]=='text/html'),'<pre>'+escape(message.body)+'</pre>')
            if brevo_key:
                name,email=parseaddr(message.from_email)
                sender={'email':email}
                if name:sender['name']=name
                payload={'sender':sender,'to':[{'email':email} for email in message.to],
                         'subject':message.subject,'textContent':message.body,'htmlContent':html}
                url='https://api.brevo.com/v3/smtp/email'
                headers={'api-key':brevo_key}
            else:
                payload={'from':message.from_email,'to':message.to,'subject':message.subject,'text':message.body,'html':html}
                url='https://api.resend.com/emails'
                headers={'Authorization':'Bearer '+resend_key}
            headers.update({'Content-Type':'application/json','User-Agent':'OnlineCompiler/1.0'})
            request=Request(url,data=json.dumps(payload).encode(),headers=headers,method='POST')
            try:
                with urlopen(request,timeout=15) as response:
                    if response.status not in (200,201,202):raise RuntimeError('Email delivery failed.')
            except HTTPError as error:
                log_email_http_failure('brevo' if brevo_key else 'resend', error)
                if not self.fail_silently:raise RuntimeError('Account email delivery is temporarily unavailable.') from None
            except Exception as error:
                logger.warning('Email delivery failed provider=%s failure_type=%s',
                    'brevo' if brevo_key else 'resend', type(error).__name__)
                if not self.fail_silently:raise RuntimeError('Account email delivery is temporarily unavailable.') from None
            else:sent+=1
        return sent

# Retain the earlier backend path for compatibility with local configurations.
ResendBackend=HttpsEmailBackend


class GmailApiBackend(BaseEmailBackend):
    """Send MIME mail using gmail.send and an offline OAuth refresh token."""
    def send_messages(self, email_messages):
        import base64
        from urllib.parse import urlencode
        messages = [message for message in email_messages if message.recipients()]
        if not messages:
            return 0
        credentials = {name: getattr(settings, name, '') for name in
                       ('GMAIL_CLIENT_ID', 'GMAIL_CLIENT_SECRET', 'GMAIL_REFRESH_TOKEN')}
        if not all(credentials.values()) or not settings.DEFAULT_FROM_EMAIL:
            if self.fail_silently:
                return 0
            raise RuntimeError('Gmail API delivery is not configured.')
        try:
            token_request = Request('https://oauth2.googleapis.com/token', data=urlencode({
                'client_id': credentials['GMAIL_CLIENT_ID'],
                'client_secret': credentials['GMAIL_CLIENT_SECRET'],
                'refresh_token': credentials['GMAIL_REFRESH_TOKEN'],
                'grant_type': 'refresh_token',
            }).encode(), headers={'Content-Type': 'application/x-www-form-urlencoded'}, method='POST')
            with urlopen(token_request, timeout=15) as response:
                token = json.load(response)['access_token']
            sent = 0
            for message in messages:
                mime = message.message()
                # Bcc recipients must be included in the MIME sent through Gmail.
                if message.bcc:
                    mime['Bcc'] = ', '.join(message.bcc)
                raw = base64.urlsafe_b64encode(mime.as_bytes()).decode('ascii')
                request = Request('https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
                    data=json.dumps({'raw': raw}).encode(), method='POST',
                    headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
                with urlopen(request, timeout=15) as response:
                    if response.status != 200:
                        raise RuntimeError('Gmail rejected the message.')
                sent += 1
            return sent
        except Exception:
            if self.fail_silently:
                return 0
            raise RuntimeError('Gmail delivery failed. Ask the administrator to check the sender authorization.') from None


class GmailSmtpBackend(BaseEmailBackend):
    """Gmail App Password delivery, matching the local project's STARTTLS setup."""
    def send_messages(self, email_messages):
        from django.core.mail.backends.smtp import EmailBackend
        messages = list(email_messages)
        if not messages:
            return 0
        login = getattr(settings, 'GMAIL_LOGIN_EMAIL', '').strip()
        password = getattr(settings, 'GMAIL_APP_PASSWORD', '').replace(' ', '').strip()
        if not login or not password or not settings.DEFAULT_FROM_EMAIL:
            if self.fail_silently:
                return 0
            raise RuntimeError('Gmail SMTP delivery is not configured.')
        try:
            connection = EmailBackend(host='smtp.gmail.com', port=587, username=login,
                password=password, use_tls=True, use_ssl=False, timeout=15, fail_silently=False)
            return connection.send_messages(messages)
        except Exception:
            if self.fail_silently:
                return 0
            raise RuntimeError('Gmail SMTP could not send email. Check the App Password and outbound port 587 access.') from None
