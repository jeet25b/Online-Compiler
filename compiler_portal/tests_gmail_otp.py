import base64
import json
import re
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
from django.core import mail
from django.test import TestCase, SimpleTestCase, override_settings
from django.utils import timezone
from django.core.mail import EmailMessage
from workbench.models import PortalUser
from .models import AccountEmail
from .email_backend import GmailApiBackend
from .accounts import otp_hash, email_ready

@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', EMAIL_VERIFICATION_MODE='otp', DEFAULT_FROM_EMAIL='sender@example.test')
class OTPTests(TestCase):
    def signup(self, username='otpstudent'):
        return self.client.post('/accounts/register/', {'username':username,'email':username+'@example.test','password1':'Long-portal-password-95371','password2':'Long-portal-password-95371'})
    def code(self):
        return re.search(r'code is: ([0-9]{6})', mail.outbox[-1].body).group(1)
    def verify(self, code, email='otpstudent@example.test'):
        return self.client.post('/accounts/verify-email/', {'email':email,'code':code})
    def test_signup_and_single_use_activation(self):
        response=self.signup()
        self.assertContains(response, 'Account created')
        self.assertContains(response, 'Verify email')
        code=self.code()
        user=PortalUser.objects.get(username='otpstudent')
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_superuser)
        record=AccountEmail.objects.get(user=user)
        self.assertEqual(record.otp_digest, otp_hash(user.pk, user.email, code))
        self.assertNotEqual(record.otp_digest,code)
        self.assertContains(self.verify(code), 'Account activated')
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.email_verified)
        self.assertContains(self.verify(code), 'invalid, expired')
    def test_five_wrong_attempts_block_correct_code(self):
        self.signup()
        code=self.code()
        wrong='000000' if code!='000000' else '111111'
        for _ in range(5): self.verify(wrong)
        self.assertContains(self.verify(code), 'attempt limit')
        self.assertFalse(PortalUser.objects.get(username='otpstudent').is_active)
        self.assertEqual(AccountEmail.objects.get().otp_attempts,5)
    def test_expiry_and_resend_invalidates_previous_code(self):
        self.signup()
        old=self.code()
        AccountEmail.objects.update(otp_expires_at=timezone.now()-timedelta(seconds=1),otp_sent_at=timezone.now()-timedelta(seconds=61))
        self.assertContains(self.verify(old), 'invalid, expired')
        with patch('secrets.randbelow',return_value=(int(old)+1)%1000000):
            self.client.post('/accounts/resend-verification/',{'email':'otpstudent@example.test'})
        new=self.code()
        self.assertNotEqual(old,new)
        self.assertContains(self.verify(old), 'invalid, expired')
        self.assertContains(self.verify(new), 'Account activated')
    def test_cooldown_and_unknown_email(self):
        self.signup()
        self.client.post('/accounts/resend-verification/',{'email':'otpstudent@example.test'})
        self.assertEqual(len(mail.outbox),1)
        self.assertContains(self.verify('123456','missing@example.test'),'invalid, expired')
    def test_delivery_failure_rolls_back_account(self):
        with patch('compiler_portal.accounts.send_mail',side_effect=RuntimeError('failed')):
            self.assertContains(self.signup(), 'could not deliver')
        self.assertFalse(PortalUser.objects.filter(username='otpstudent').exists())
        self.assertFalse(AccountEmail.objects.exists())
    def test_missing_email_and_duplicate_name(self):
        self.signup()
        response=self.signup('OTPSTUDENT')
        self.assertContains(response,'Choose another username')
        response=self.client.post('/accounts/register/',{'username':'other','password1':'Long-portal-password-95371','password2':'Long-portal-password-95371'})
        self.assertContains(response,'This field is required')
        self.assertEqual(PortalUser.objects.count(),1)

@override_settings(GMAIL_CLIENT_ID='test-client', GMAIL_CLIENT_SECRET='test-secret', GMAIL_REFRESH_TOKEN='test-refresh', DEFAULT_FROM_EMAIL='sender@example.test')
class GmailBackendTests(SimpleTestCase):
    def test_https_refresh_and_mime_send(self):
        token=BytesIO(json.dumps({'access_token':'test-access'}).encode())
        sent=BytesIO(b'{}');sent.status=200
        with patch('compiler_portal.email_backend.urlopen',side_effect=[token,sent]) as call:
            self.assertEqual(GmailApiBackend().send_messages([EmailMessage('OTP','Code 123456', 'sender@example.test',['student@example.test'])]),1)
        refresh=call.call_args_list[0].args[0]
        self.assertEqual(refresh.full_url,'https://oauth2.googleapis.com/token')
        self.assertIn(b'grant_type=refresh_token',refresh.data)
        request=call.call_args_list[1].args[0]
        self.assertEqual(request.full_url,'https://gmail.googleapis.com/gmail/v1/users/me/messages/send')
        self.assertEqual(request.get_header('Authorization'),'Bearer test-access')
        mime=base64.urlsafe_b64decode(json.loads(request.data)['raw']).decode()
        self.assertIn('student@example.test',mime)
        self.assertIn('123456',mime)
    def test_failures_hide_provider_secrets(self):
        with patch('compiler_portal.email_backend.urlopen',side_effect=ValueError('test-secret')):
            with self.assertRaisesRegex(RuntimeError,'Gmail delivery failed'):
                GmailApiBackend().send_messages([EmailMessage('OTP','Code',to=['student@example.test'])])
    @override_settings(EMAIL_BACKEND='compiler_portal.email_backend.GmailApiBackend', GMAIL_REFRESH_TOKEN='')
    def test_missing_configuration_not_ready(self):
        self.assertFalse(email_ready())


@override_settings(EMAIL_BACKEND='compiler_portal.email_backend.GmailSmtpBackend', GMAIL_LOGIN_EMAIL='sender@gmail.com', GMAIL_APP_PASSWORD='abcd efgh ijkl mnop', DEFAULT_FROM_EMAIL='sender@gmail.com')
class GmailSmtpTests(SimpleTestCase):
    def test_starttls_and_app_password(self):
        from .email_backend import GmailSmtpBackend
        message=EmailMessage('Verification','Code 123456',to=['student@example.test'])
        with patch('django.core.mail.backends.smtp.EmailBackend') as backend:
            backend.return_value.send_messages.return_value=1
            self.assertEqual(GmailSmtpBackend().send_messages([message]),1)
            backend.assert_called_once_with(host='smtp.gmail.com',port=587,username='sender@gmail.com',password='abcdefghijklmnop',use_tls=True,use_ssl=False,timeout=15,fail_silently=False)
            backend.return_value.send_messages.assert_called_once_with([message])
        self.assertTrue(email_ready())
    @override_settings(GMAIL_APP_PASSWORD='')
    def test_missing_app_password(self):
        from .email_backend import GmailSmtpBackend
        self.assertFalse(email_ready())
        with self.assertRaisesRegex(RuntimeError,'not configured'):
            GmailSmtpBackend().send_messages([EmailMessage('OTP','Code',to=['student@example.test'])])
    def test_delivery_failure_sanitized_and_silent_mode(self):
        from .email_backend import GmailSmtpBackend
        message=EmailMessage('OTP','Code',to=['student@example.test'])
        with patch('django.core.mail.backends.smtp.EmailBackend',side_effect=OSError('secret details')):
            with self.assertRaisesRegex(RuntimeError,'outbound port 587'):
                GmailSmtpBackend().send_messages([message])
            self.assertEqual(GmailSmtpBackend(fail_silently=True).send_messages([message]),0)


@override_settings(BREVO_API_KEY=' private-test-key ', RESEND_API_KEY='', DEFAULT_FROM_EMAIL='sender@example.test')
class BrevoDiagnosticsTests(SimpleTestCase):
    def test_http_rejection_logs_safe_category(self):
        from urllib.error import HTTPError
        from .email_backend import HttpsEmailBackend
        body=json.dumps({'code':'unauthorized','message':'Your IP secret-address is not authorized; private-test-key'}).encode()
        error=HTTPError('https://api.brevo.com/v3/smtp/email',401,'Unauthorized',{},BytesIO(body))
        with patch('compiler_portal.email_backend.urlopen',side_effect=error), self.assertLogs('compiler_portal.email_backend',level='WARNING') as logs:
            with self.assertRaises(RuntimeError):
                HttpsEmailBackend().send_messages([EmailMessage('OTP','secret-code',to=['private-recipient@example.test'])])
        output=' '.join(logs.output)
        self.assertIn('provider=brevo',output)
        self.assertIn('http_status=401',output)
        self.assertIn('sender_server_ip_not_authorized',output)
        for secret in ['secret-address','private-test-key','private-recipient','secret-code']:
            self.assertNotIn(secret,output)
    def test_brevo_uses_verified_sender_and_trims_key(self):
        from .email_backend import HttpsEmailBackend
        response=BytesIO(b'{}');response.status=201
        with patch('compiler_portal.email_backend.urlopen',return_value=response) as call:
            self.assertEqual(HttpsEmailBackend().send_messages([EmailMessage('OTP','code','Compiler <sender@example.test>',['student@example.test'])]),1)
        request=call.call_args.args[0]
        self.assertEqual(request.get_header('Api-key'),'private-test-key')
        self.assertEqual(json.loads(request.data)['sender'],{'name':'Compiler','email':'sender@example.test'})
