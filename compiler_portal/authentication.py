from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.forms import AuthenticationForm, UsernameField
from django.db.models import Q
from .identity import account_id, account_pk, normalize_mobile_number


class IdentifierBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
        identifier = str(username).strip()
        User = get_user_model()
        query = Q(username__iexact=identifier) | Q(email__iexact=identifier)
        pk = account_pk(identifier)
        if pk:
            id_query = Q(pk=pk)
            if not identifier.upper().startswith('OC-'):
                prefix = identifier[0].upper()
                if prefix == 'A': id_query &= Q(is_superuser=True) | Q(role='ADMIN')
                elif prefix == 'T': id_query &= Q(role='TEACHER', is_superuser=False)
                else: id_query &= ~Q(role__in=['ADMIN','TEACHER']) & Q(is_superuser=False)
            query |= id_query
        mobile = normalize_mobile_number(identifier)
        if mobile:
            query |= Q(mobile_number=mobile)
        matches = list(User.objects.filter(query).distinct()[:2])
        # Ambiguous legacy contact details never select an arbitrary account.
        if len(matches) != 1:
            User().set_password(password)
            return None
        user = matches[0]
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None


class IdentifierLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update(autocomplete='off', readonly=True)
        self.fields['password'].widget.attrs.update(autocomplete='new-password', readonly=True)

    password = forms.CharField(label='Password', strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete':'new-password','readonly':True}))

    username = UsernameField(label='Account ID, email or mobile' , max_length=254,
        widget=forms.TextInput(attrs={'autofocus': True, 'autocomplete': 'off', 'readonly': True, 'placeholder': 'Account ID, email, mobile or username'}))


class StudentLoginForm(IdentifierLoginForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_superuser or user.role != 'STUDENT':
            raise forms.ValidationError('Use the sign-in page for your account role.', code='role_mismatch')

class TeacherLoginForm(IdentifierLoginForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_superuser or not user.has_portal_role('TEACHER'):
            raise forms.ValidationError('This sign-in page is for teacher accounts.', code='role_mismatch')

class AdminLoginForm(IdentifierLoginForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not (user.is_staff and (user.is_superuser or user.has_portal_role('ADMIN'))):
            raise forms.ValidationError('This sign-in page is for administrator accounts.', code='role_mismatch')
