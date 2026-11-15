"""Transactional email over HTTPS; no SMTP port dependency on Render Free."""
import json
from email.utils import parseaddr
from html import escape
from urllib.request import Request, urlopen
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

class HttpsEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        brevo_key=getattr(settings,'BREVO_API_KEY','')
        resend_key=getattr(settings,'RESEND_API_KEY','')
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
            except Exception:
                if not self.fail_silently:raise RuntimeError('Account email delivery is temporarily unavailable.') from None
            else:sent+=1
        return sent

# Retain the earlier backend path for compatibility with local configurations.
ResendBackend=HttpsEmailBackend
