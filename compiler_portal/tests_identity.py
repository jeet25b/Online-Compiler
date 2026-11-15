from unittest.mock import patch
from django.contrib.auth import authenticate
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from workbench.models import PortalUser
from .accounts import RegistrationForm
from .identity import account_id
from .models import AccountEmail

@override_settings(AUTHENTICATION_BACKENDS=['compiler_portal.authentication.IdentifierBackend'],EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',EMAIL_VERIFICATION_MODE='otp',DEFAULT_FROM_EMAIL='sender@example.test')
class IdentityTests(TestCase):
    password='Long-new-portal-password-47293'
    def setUp(self):
        self.user=PortalUser.objects.create_user(username='learner',email='learner@example.test',mobile_number='+91 9876543210',password=self.password)
    def signup(self, **extra):
        data={'username':'newstudent','email':'newstudent@example.test','password1':self.password,'password2':self.password}
        data.update(extra)
        return self.client.post('/accounts/register/',data)
    def test_all_login_identifiers_and_password_required(self):
        for value in [account_id(self.user),account_id(self.user).lower(),'LEARNER@example.test','+91 (98765) 43210','learner']:
            self.assertEqual(authenticate(username=value,password=self.password),self.user)
            self.assertIsNone(authenticate(username=value,password='wrong-password'))
    def test_inactive_account_cannot_login(self):
        self.user.is_active=False
        self.user.save()
        for value in [account_id(self.user),self.user.email,self.user.mobile_number,self.user.username]:
            self.assertIsNone(authenticate(username=value,password=self.password))
    def test_account_ids_unique_stable_and_in_message(self):
        response=self.signup(mobile_number='+91 9123456780')
        user=PortalUser.objects.get(username='newstudent')
        identifier=account_id(user)
        self.assertNotEqual(identifier,account_id(self.user))
        self.assertContains(response,identifier)
        self.assertIn('Account ID: '+identifier,mail.outbox[-1].body)
        self.assertEqual(user.mobile_number,'919123456780')
        self.assertEqual(AccountEmail.objects.get(user=user).mobile_number,user.mobile_number)
        user.username='renamed';user.save()
        self.assertEqual(account_id(user),identifier)
        self.assertNotIn(self.password,mail.outbox[-1].body)
    def test_mobile_is_optional_and_multiple_blank_numbers_allowed(self):
        self.signup()
        self.signup(username='otherstudent',email='other@example.test')
        self.assertEqual(AccountEmail.objects.filter(mobile_number__isnull=True).count(),2)
    def test_duplicate_and_invalid_mobile_rejected(self):
        response=self.signup(mobile_number='91-98765-43210')
        self.assertContains(response,'mobile number is already registered')
        self.assertFalse(PortalUser.objects.filter(username='newstudent').exists())
        response=self.signup(mobile_number='abc123')
        self.assertContains(response,'Enter a valid mobile number')
    def test_mobile_unique_constraint(self):
        self.signup(mobile_number='+91 9123456780')
        other=PortalUser.objects.create_user(username='racing',password=self.password)
        with self.assertRaises(IntegrityError),transaction.atomic():
            AccountEmail.objects.create(user=other,email='racing@example.test',mobile_number='919123456780')
    def test_ambiguous_legacy_email_and_mobile_rejected(self):
        PortalUser.objects.create_user(username='duplicate',email=self.user.email,mobile_number=self.user.mobile_number,password='Different-password-5723')
        self.assertIsNone(authenticate(username=self.user.email,password=self.password))
        self.assertIsNone(authenticate(username=self.user.mobile_number,password=self.password))
        self.assertEqual(authenticate(username=account_id(self.user),password=self.password),self.user)
    def test_reserved_username_rejected(self):
        self.assertContains(self.signup(username='oc-12345678'),'reserved for account IDs')
    def test_delivery_failure_rolls_back_mobile_reservation(self):
        with patch('compiler_portal.accounts.send_mail',side_effect=RuntimeError('failed')):
            self.signup(mobile_number='+91 9123456780')
        self.assertFalse(AccountEmail.objects.filter(mobile_number='919123456780').exists())
        self.assertFalse(PortalUser.objects.filter(username='newstudent').exists())
