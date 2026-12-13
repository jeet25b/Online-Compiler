import hashlib
from datetime import timedelta
from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import PasswordResetView
from django.core import signing
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import F
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from workbench.models import PortalUser
from .models import AccountEmail, EmailBudget
from .identity import account_id, normalize_mobile_number

ACTIVATION_SALT='compiler-activation-v1'

def email_ready():
    if settings.EMAIL_BACKEND == 'compiler_portal.email_backend.GmailSmtpBackend':
        return bool(all(getattr(settings, name, '').strip() for name in
            ('GMAIL_LOGIN_EMAIL', 'GMAIL_APP_PASSWORD', 'DEFAULT_FROM_EMAIL')))
    if settings.EMAIL_BACKEND == 'compiler_portal.email_backend.GmailApiBackend':
        return bool(all(getattr(settings, name, '') for name in
            ('GMAIL_CLIENT_ID', 'GMAIL_CLIENT_SECRET', 'GMAIL_REFRESH_TOKEN', 'DEFAULT_FROM_EMAIL')))
    if settings.EMAIL_BACKEND in {'compiler_portal.email_backend.ResendBackend','compiler_portal.email_backend.HttpsEmailBackend'}:
        return bool((settings.RESEND_API_KEY or getattr(settings,'BREVO_API_KEY','')) and settings.DEFAULT_FROM_EMAIL)
    return settings.EMAIL_BACKEND not in {'django.core.mail.backends.console.EmailBackend','django.core.mail.backends.dummy.EmailBackend'}

def consume_email_budget(address):
    now=timezone.now()
    EmailBudget.objects.filter(expires_at__lt=now).delete()
    bucket=int(now.timestamp()//900)
    for identity,limit in ((address.strip().casefold(),3),('GLOBAL',60)):
        key=hashlib.sha256(f'{identity}:{bucket}'.encode()).hexdigest()
        EmailBudget.objects.get_or_create(key=key,defaults={'expires_at':now+timedelta(minutes=15)})
        if not EmailBudget.objects.filter(key=key,count__lt=limit).update(count=F('count')+1):
            return False
    return True

class RegistrationForm(UserCreationForm):
    email=forms.EmailField(label='Email address',max_length=254)
    mobile_number=forms.CharField(label='Mobile number (optional)', required=False, max_length=32,
        help_text='Include the country code, for example +91 9876543210. Use the same number format when signing in.',
        widget=forms.TextInput(attrs={'type':'tel', 'autocomplete':'tel'}))
    class Meta:
        model=PortalUser
        fields=('username','email','mobile_number','password1','password2')
    def clean_username(self):
        username=self.cleaned_data['username'].strip()
        if username.upper().startswith('OC-'):
            raise forms.ValidationError('Usernames starting with OC- are reserved for account IDs.')
        if PortalUser.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('Choose another username.')
        return username
    def clean_mobile_number(self):
        raw = self.cleaned_data.get('mobile_number', '').strip()
        if not raw:
            return ''
        mobile = normalize_mobile_number(raw)
        if not mobile:
            raise forms.ValidationError('Enter a valid mobile number containing 7 to 15 digits, including country code.')
        if PortalUser.objects.filter(mobile_number=mobile).exists() or AccountEmail.objects.filter(mobile_number=mobile).exists():
            raise forms.ValidationError('This mobile number is already registered. Sign in or use another number.')
        return mobile

    def clean_email(self):
        email=self.cleaned_data['email'].strip().casefold()
        if PortalUser.objects.filter(email__iexact=email).exists() or AccountEmail.objects.filter(email=email).exists():
            raise forms.ValidationError('This email is already registered. Sign in or use Forgot password.')
        return email

@require_http_methods(['GET','POST'])
def register(request):
    form=RegistrationForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        if not email_ready():
            form.add_error(None,'Account email delivery is not configured yet. Contact the administrator.')
        elif not consume_email_budget(form.cleaned_data['email']):
            form.add_error(None,'Too many email requests. Try again in 15 minutes.')
        else:
            try:
                with transaction.atomic():
                    user=form.save(commit=False)
                    user.role=PortalUser.Role.STUDENT
                    user.is_active=False
                    user.is_staff=user.is_superuser=False
                    user.additional_roles=[]
                    user.registration_status=PortalUser.RegistrationStatus.APPROVED
                    user.class_selection_required=False
                    user.save()
                    AccountEmail.objects.create(user=user,email=user.email,mobile_number=user.mobile_number or None)
                    deliver_verification(request, user)
                if otp_mode():
                    return otp_page(request, email=user.email, notice=f'Account created. Your account ID is {account_id(user)}. Enter the verification code sent to your email.')
                return render(request,'compiler_account_notice.html',{'heading':'Account created','notice':f'Your account was created successfully. Your account ID is {account_id(user)}. Open the verification link we sent to activate your account before signing in. The link expires in 24 hours.'})
            except IntegrityError:
                form.add_error(None,'An account with these details already exists. Sign in or reset your password.')
            except RuntimeError:
                form.add_error(None,'We could not deliver the verification email. Please try again later.')
    return render(request,'compiler_register.html',{'form':form})

@require_http_methods(['GET','POST'])
def activate(request,token):
    try:
        data=signing.loads(token,salt=ACTIVATION_SALT,max_age=86400)
        user=PortalUser.objects.get(pk=data['user'],email=data['email'],is_active=False)
        if AccountEmail.objects.filter(user=user).exclude(otp_digest='').exists():
            return redirect('compiler_verify_otp')
    except (signing.BadSignature,PortalUser.DoesNotExist,KeyError,TypeError):
        return render(request,'compiler_account_notice.html',{'heading':'Link unavailable','notice':'This verification link is expired, invalid, or already used.'},status=400)
    if request.method=='POST':
        user.is_active=True
        user.email_verified=True
        user.save(update_fields=['is_active','email_verified'])
        return render(request,'compiler_account_notice.html',{'heading':'Account activated','notice':f'Your email is verified. Your account ID is {account_id(user)}. Sign in with your account ID, email, mobile number or username and your password.'})
    return render(request,'compiler_activate.html')

class CompilerReset(PasswordResetView):
    template_name='compiler_reset.html'
    email_template_name='compiler_reset_email.txt'
    subject_template_name='compiler_reset_subject.txt'
    success_url='/accounts/password-reset/sent/'
    def form_valid(self,form):
        if not email_ready():
            form.add_error(None,'Password recovery email delivery is not configured yet. Contact the administrator.')
            return self.form_invalid(form)
        if not consume_email_budget(form.cleaned_data['email']):
            return render(self.request,'compiler_account_notice.html',{'heading':'Check your email','notice':'If an active account matches this email, a reset link will be sent. Please wait before requesting another link.'})
        return super().form_valid(form)


@require_http_methods(['GET','POST'])
def resend_activation(request):
    class ResendForm(forms.Form):
        email=forms.EmailField(label='Email address')
    form=ResendForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        if not email_ready():
            form.add_error(None,'Account email delivery is not configured yet. Contact the administrator.')
        else:
            email=form.cleaned_data['email'].strip().casefold()
            permitted=consume_email_budget(email)
            user=PortalUser.objects.filter(accountemail__email=email,is_active=False).first() if permitted else None
            if user:
                try:
                    with transaction.atomic():
                        deliver_verification(request, user)
                except RuntimeError:
                    pass
            if otp_mode():
                return otp_page(request, email=email, notice='If this account is awaiting verification, a code has been sent. Wait at least one minute before resending.')
            return render(request,'compiler_account_notice.html',{'heading':'Check your email','notice':'If an account is awaiting verification, a new link will be sent. Please wait before requesting another link.'})
    return render(request,'compiler_resend.html',{'form':form})

@require_http_methods(['GET', 'POST'])
def admin_reset_password(request):
    from django.contrib.auth.decorators import login_required
    from django.contrib.auth.forms import SetPasswordForm
    from django.http import HttpResponseForbidden
    from django.views.decorators.csrf import csrf_protect

    @login_required
    @csrf_protect
    def reset_view(request):
        if not request.user.is_superuser:
            return HttpResponseForbidden('Only administrators can reset user passwords.')
        username = str(request.POST.get('username', '')).strip() if request.method == 'POST' else ''
        from django.db.models import Q
        from .identity import account_pk
        query = Q(username__iexact=username) | Q(email__iexact=username)
        if account_pk(username):
            query |= Q(pk=account_pk(username))
        if normalize_mobile_number(username):
            query |= Q(mobile_number=normalize_mobile_number(username))
        matches = list(PortalUser.objects.filter(query).distinct()[:2]) if username else []
        target = matches[0] if len(matches) == 1 else None
        form = SetPasswordForm(target or request.user, request.POST if request.method == 'POST' else None)
        notice = ''
        if request.method == 'POST':
            valid = form.is_valid()
            if not target:
                form.add_error(None, 'Enter a unique existing account ID, email, mobile number or username.')
            elif target.pk == request.user.pk:
                form.add_error(None, 'Use Change password to update your own password.')
            elif valid:
                form.save()
                notice = f'Portal password reset successfully for {target.username} (account ID {account_id(target)}). Their active portal sessions will expire. Account activation status and Oracle credentials are unchanged.'
                form = SetPasswordForm(request.user)
                username = ''
        return render(request, 'compiler_admin_reset_password.html', {'form': form, 'username': username, 'notice': notice})
    return reset_view(request)

def otp_mode():
    return getattr(settings, 'EMAIL_VERIFICATION_MODE', 'link') == 'otp'


def otp_hash(user_id, email, code):
    from django.utils.crypto import salted_hmac
    return salted_hmac('compiler-email-otp', f'{user_id}:{email}:{code}', algorithm='sha256').hexdigest()


def deliver_verification(request, user):
    if not otp_mode():
        token = signing.dumps({'user': user.pk, 'email': user.email}, salt=ACTIVATION_SALT)
        url = request.build_absolute_uri(reverse('compiler_activate', args=[token]))
        count = send_mail('Verify your Online Oracle Compiler account',
            f'Your account has been created. Account ID: {account_id(user)}\nUsername: {user.username}\n\nVerify your email to activate your portal account:\n\n' + url + '\n\nThis link expires in 24 hours.',
            settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
        if count != 1:
            raise RuntimeError('Verification email was not sent.')
        return
    import secrets
    with transaction.atomic():
        record = AccountEmail.objects.select_for_update().get(user=user)
        now = timezone.now()
        if record.otp_sent_at and record.otp_sent_at > now - timedelta(seconds=60):
            raise RuntimeError('Wait one minute before resending.')
        code = f'{secrets.randbelow(1000000):06d}'
        record.otp_digest = otp_hash(user.pk, record.email, code)
        record.otp_expires_at = now + timedelta(minutes=10)
        record.otp_sent_at = now
        record.otp_attempts = 0
        record.save(update_fields=['otp_digest', 'otp_expires_at', 'otp_sent_at', 'otp_attempts'])
        count = send_mail('Your Online Oracle Compiler verification code',
            f'Your account has been created. Account ID: {account_id(user)}\nUsername: {user.username}\n\nYour verification code is: {code}\n\nEnter it on the Online Oracle Compiler email verification page. '
            'It expires in 10 minutes. Do not share this code. If you did not register, ignore this email.',
            settings.DEFAULT_FROM_EMAIL, [record.email], fail_silently=False)
        if count != 1:
            raise RuntimeError('Verification email was not sent.')


class EmailOTPForm(forms.Form):
    email = forms.EmailField(label='Email address', max_length=254)
    code = forms.RegexField(regex=r'^[0-9]{6}$', label='Verification code',
        widget=forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'one-time-code', 'maxlength': '6'}),
        error_messages={'invalid': 'Enter the six-digit code from your email.'})


def otp_page(request, email='', notice='', form=None):
    return render(request, 'compiler_verify_otp.html', {
        'form': form if form is not None else EmailOTPForm(initial={'email': email}), 'notice': notice})


@require_http_methods(['GET', 'POST'])
def verify_otp(request):
    form = EmailOTPForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        from django.utils.crypto import constant_time_compare
        email = form.cleaned_data['email'].strip().casefold()
        with transaction.atomic():
            record = AccountEmail.objects.select_for_update().filter(email=email).first()
            if record and record.otp_digest and record.otp_expires_at and record.otp_expires_at > timezone.now() and record.otp_attempts < 5:
                record.otp_attempts += 1
                matches = constant_time_compare(record.otp_digest, otp_hash(record.user_id, record.email, form.cleaned_data['code']))
                if matches:
                    user = PortalUser.objects.select_for_update().get(pk=record.user_id)
                    if not user.is_active and not user.email_verified and user.email.casefold() == record.email:
                        user.is_active = True
                        user.email_verified = True
                        user.save(update_fields=['is_active', 'email_verified'])
                        record.otp_digest = ''
                        record.otp_expires_at = None
                        record.save(update_fields=['otp_digest', 'otp_expires_at', 'otp_attempts'])
                        return render(request, 'compiler_account_notice.html', {'heading':'Account activated', 'notice':f'Your email is verified. Your account ID is {account_id(user)}. Sign in with your account ID, email, mobile number or username and your password.'})
                record.save(update_fields=['otp_attempts'])
        form.add_error(None, 'The code is invalid, expired, already used, or has reached its attempt limit. Request a new code if needed.')
    return otp_page(request, form=form)
