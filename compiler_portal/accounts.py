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
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from workbench.models import PortalUser
from .models import AccountEmail, EmailBudget

ACTIVATION_SALT='compiler-activation-v1'

def email_ready():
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
    class Meta:
        model=PortalUser
        fields=('username','email','password1','password2')
    def clean_username(self):
        username=self.cleaned_data['username'].strip()
        if PortalUser.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('Choose another username.')
        return username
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
                    AccountEmail.objects.create(user=user,email=user.email)
                    token=signing.dumps({'user':user.pk,'email':user.email},salt=ACTIVATION_SALT)
                    url=request.build_absolute_uri(reverse('compiler_activate',args=[token]))
                    send_mail('Verify your Online Compiler account','Verify your email to activate your portal account:\n\n'+url+'\n\nThis link expires in 24 hours.',settings.DEFAULT_FROM_EMAIL,[user.email],fail_silently=False)
                return render(request,'compiler_account_notice.html',{'heading':'Account created','notice':'Your account was created successfully and is awaiting email verification. Open the verification link we sent to activate your account before signing in. The link expires in 24 hours.'})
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
    except (signing.BadSignature,PortalUser.DoesNotExist,KeyError,TypeError):
        return render(request,'compiler_account_notice.html',{'heading':'Link unavailable','notice':'This verification link is expired, invalid, or already used.'},status=400)
    if request.method=='POST':
        user.is_active=True
        user.email_verified=True
        user.save(update_fields=['is_active','email_verified'])
        return render(request,'compiler_account_notice.html',{'heading':'Account activated','notice':'Your email is verified. You can now sign in with your portal username and password.'})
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
                token=signing.dumps({'user':user.pk,'email':user.email},salt=ACTIVATION_SALT)
                url=request.build_absolute_uri(reverse('compiler_activate',args=[token]))
                try:
                    send_mail('Verify your Online Compiler account','Activate your portal account:\n\n'+url+'\n\nThis link expires in 24 hours.',settings.DEFAULT_FROM_EMAIL,[user.email],fail_silently=False)
                except RuntimeError:
                    pass
            return render(request,'compiler_account_notice.html',{'heading':'Check your email','notice':'If an account is awaiting verification, a new link will be sent. Please wait before requesting another link.'})
    return render(request,'compiler_resend.html',{'form':form})
