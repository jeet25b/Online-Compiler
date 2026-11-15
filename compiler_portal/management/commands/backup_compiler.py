import base64
import hashlib
import io
from pathlib import Path
from cryptography.fernet import Fernet
from django.conf import settings
from django.db import connection, transaction
from django.core.management import BaseCommand, CommandError, call_command

def cipher():
    if not settings.DB_CREDENTIALS_ENCRYPTION_KEY:
        raise CommandError('Set DB_CREDENTIALS_ENCRYPTION_KEY before backing up or restoring.')
    key = hashlib.sha256(('compiler-backup-v1:' + settings.DB_CREDENTIALS_ENCRYPTION_KEY).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))

class Command(BaseCommand):
    help = 'Export portal records, encrypted credentials and database files to an encrypted local backup.'
    def add_arguments(self, parser):
        parser.add_argument('--output',required=True)
    def handle(self,*args,**options):
        output=Path(options['output'])
        if output.exists(): raise CommandError('Choose a new backup filename; existing backups are not overwritten.')
        stream=io.StringIO()
        outer_transaction = connection.in_atomic_block
        with transaction.atomic():
            if connection.vendor == 'postgresql' and not outer_transaction:
                with connection.cursor() as cursor:
                    cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            call_command('dumpdata','workbench','compiler_portal','auth',natural_foreign=True,
                         exclude=['auth.permission'],stdout=stream,verbosity=0)
        encrypted=cipher().encrypt(stream.getvalue().encode())
        with output.open('xb') as target: target.write(encrypted)
        self.stdout.write(self.style.SUCCESS('Encrypted backup created. Keep the encryption key separately.'))
