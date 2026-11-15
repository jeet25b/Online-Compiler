from getpass import getpass
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from workbench.models import PortalUser

class Command(BaseCommand):
    help = 'Create an approved compiler account without classroom enrollment.'
    def add_arguments(self, parser):
        parser.add_argument('username')
    def handle(self, *args, **options):
        username = options['username']
        if PortalUser.objects.filter(username=username).exists():
            raise CommandError('Username already exists.')
        user = PortalUser(username=username, role=PortalUser.Role.STUDENT,
            registration_status=PortalUser.RegistrationStatus.APPROVED)
        password = getpass('Portal password: ')
        if password != getpass('Confirm password: '):
            raise CommandError('Passwords do not match.')
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError('; '.join(exc.messages))
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS('Compiler account created.'))
