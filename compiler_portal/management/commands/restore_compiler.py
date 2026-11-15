import tempfile
from pathlib import Path
from cryptography.fernet import InvalidToken
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from compiler_portal.management.commands.backup_compiler import cipher
from compiler_portal.models import SavedSqlFile, StoredFile
from workbench.models import PortalUser

class Command(BaseCommand):
    help = 'Restore an encrypted compiler backup into a migrated database with no user accounts/files.'
    def add_arguments(self,parser):
        parser.add_argument('--input',required=True)
        parser.add_argument('--confirm-empty',action='store_true')
    def handle(self,*args,**options):
        if not options['confirm_empty']:
            raise CommandError('Use --confirm-empty only for a separate empty recovery database.')
        if PortalUser.objects.exists() or SavedSqlFile.objects.exists() or StoredFile.objects.exists():
            raise CommandError('Target database already has user accounts or files. Restore into a separate empty database.')
        try:
            data=cipher().decrypt(Path(options['input']).read_bytes())
        except InvalidToken:
            raise CommandError('Backup cannot be decrypted; verify the key and backup integrity.') from None
        with tempfile.TemporaryDirectory(prefix='compiler-recovery-') as folder:
            fixture=Path(folder)/'portal.json'
            fixture.write_bytes(data)
            with transaction.atomic():
                call_command('loaddata',str(fixture),verbosity=0)
        self.stdout.write(self.style.SUCCESS('Backup restored. Verify login and saved connection decryption before use.'))
