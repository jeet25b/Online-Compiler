from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.forms import AuthenticationForm, UsernameField
from django.db.models import Q
from .identity import account_pk, normalize_mobile_number


class IdentifierBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
        identifier = str(username).strip()
        User = get_user_model()
        query = Q(username__iexact=identifier) | Q(email__iexact=identifier)
        pk = account_pk(identifier)
        if pk:
            query |= Q(pk=pk)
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
    username = UsernameField(label='Account ID, email or mobile' , max_length=254,
        widget=forms.TextInput(attrs={'autofocus': True, 'autocomplete': 'username', 'placeholder': 'Account ID, email, mobile or username'}))
