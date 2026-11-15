import base64
import hashlib
import json
from pathlib import Path
from collections import Counter
from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers import serialize
from django.contrib.auth.hashers import identify_hasher
from django.db import connections, transaction
from django.utils import timezone
from workbench.models import PortalUser, OracleConnectionProfile, _portal_secret_cipher
from compiler_portal.models import AccountEmail

class Command(BaseCommand):
    help = 'Read-only preflight by default; import legacy accounts and re-encrypt saved Oracle credentials with --apply.'
    def add_arguments(self, parser):
        parser.add_argument('--source', required=True)
        parser.add_argument('--apply', action='store_true')
        parser.add_argument('--skip-conflicts', action='store_true')
    def handle(self, *args, **options):
        source_root=Path(options['source'])
        env={}
        for line in (source_root/'.env').read_text(encoding='utf-8').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                key,value=line.split('=',1);env[key.strip()]=value.strip().strip('"'+chr(39))
        source_key=env.get('DB_CREDENTIALS_ENCRYPTION_KEY') or env.get('DJANGO_SECRET_KEY')
        if not source_key: raise CommandError('Source encryption key unavailable.')
        source_cipher=Fernet(base64.urlsafe_b64encode(hashlib.sha256(source_key.encode()).digest()))
        destination_cipher=_portal_secret_cipher()
        config=connections['default'].settings_dict.copy()
        config.update(ENGINE='django.db.backends.oracle',NAME=env['LMS_ORACLE_DSN'],USER=env['LMS_ORACLE_USER'],PASSWORD=env['LMS_ORACLE_PASSWORD'],HOST='',PORT='',OPTIONS={},CONN_MAX_AGE=0)
        connections.databases['legacy_import']=config
        users=list(PortalUser.objects.using('legacy_import').all())
        profiles=list(OracleConnectionProfile.objects.using('legacy_import').all())
        existing=list(PortalUser.objects.all())
        names={u.username.casefold() for u in existing}
        emails={u.email.casefold() for u in existing if u.email}
        mobiles={u.mobile_number for u in existing if u.mobile_number}
        counts=Counter(u.username.casefold() for u in users)
        reserved=list(AccountEmail.objects.all())
        emails.update(r.email.casefold() for r in reserved if r.email)
        mobiles.update(r.mobile_number for r in reserved if r.mobile_number)
        skipped=[]
        selected=[]
        for user in sorted(users, key=lambda u:u.pk):
            reasons=[]
            if user.username.casefold() in names or counts[user.username.casefold()]>1:
                reasons.append('username')
            if user.email and user.email.casefold() in emails:
                reasons.append('email')
            if user.mobile_number and user.mobile_number in mobiles:
                reasons.append('mobile')
            if reasons:
                skipped.append({'username':user.username,'old_id':user.pk,'reasons':reasons})
                continue
            if user.password and not user.password.startswith('!'):
                identify_hasher(user.password)
            selected.append(user)
            names.add(user.username.casefold())
            if user.email:emails.add(user.email.casefold())
            if user.mobile_number:mobiles.add(user.mobile_number)
        if skipped and not options['skip_conflicts']:
            raise CommandError('Import stopped without changes. Conflicting accounts: '+', '.join(r['username'] for r in skipped))
        users=selected
        owner_ids={u.pk for u in users}
        profiles=[p for p in profiles if p.owner_id in owner_ids]
        self.stdout.write(f'Skipping {len(skipped)} conflicting accounts: '+', '.join(r['username'] for r in skipped))
        def reencrypt(value):
            if not value:return ''
            try:
                plain=source_cipher.decrypt(value.encode())
                encrypted=destination_cipher.encrypt(plain).decode()
                if destination_cipher.decrypt(encrypted.encode())!=plain:raise ValueError()
                return encrypted
            except Exception:
                raise CommandError('Credential decryption check failed; no accounts imported.') from None
        primary_credentials={u.pk:reencrypt(u.oracle_password_encrypted) for u in users}
        profile_credentials={p.pk:reencrypt(p.password_encrypted) for p in profiles}
        self.stdout.write(f'Preflight passed: {len(users)} accounts, {len(profiles)} saved connection profiles, {sum(bool(v) for v in primary_credentials.values())} primary saved passwords. Destination accounts: {len(existing)}.')
        if not options['apply']:return
        stamp=timezone.now().strftime('%Y%m%dT%H%M%S%f')
        backup_dir=Path(settings.BASE_DIR)/'runtime'/'migration-backups'
        backup_dir.mkdir(parents=True,exist_ok=True)
        backup_cipher=destination_cipher
        with transaction.atomic():
            # Preserve all destination account/connection records before import.
            snapshot=serialize('json',list(PortalUser.objects.all())+list(OracleConnectionProfile.objects.all())+list(AccountEmail.objects.all()))
            backup_path=backup_dir/f'accounts-before-{stamp}.fernet'
            with backup_path.open('xb') as handle:handle.write(backup_cipher.encrypt(snapshot.encode()))
            mapping={}
            source_email_counts=Counter(u.email.casefold() for u in users if u.email)
            source_mobile_counts=Counter(u.mobile_number for u in users if u.mobile_number)
            for user in users:
                old_pk=user.pk
                values={f.attname:getattr(user,f.attname) for f in PortalUser._meta.concrete_fields if not f.primary_key}
                values.update(approved_by_id=None,active_student_session_key='',active_student_session_token='',avatar_image='')
                values['oracle_password_encrypted']=primary_credentials[old_pk]
                created=PortalUser(**values)
                # Raw insert preserves the original password hash, flags and role.
                PortalUser.objects.bulk_create([created])
                mapping[old_pk]=created
                if created.email and source_email_counts[created.email.casefold()]==1:
                    AccountEmail.objects.create(user=created,email=created.email.casefold(),mobile_number=created.mobile_number if created.mobile_number and source_mobile_counts[created.mobile_number]==1 else None)
                if created.password!=user.password:raise CommandError('Password hash mismatch; rolled back.')
            for user in users:
                if user.approved_by_id in mapping:
                    PortalUser.objects.filter(pk=mapping[user.pk].pk).update(approved_by_id=mapping[user.approved_by_id].pk)
            imported_profiles=[]
            for profile in profiles:
                imported_profile=OracleConnectionProfile.objects.create(owner=mapping[profile.owner_id],name=profile.name,username=profile.username,connect_string=profile.connect_string,password_encrypted=profile_credentials[profile.pk])
                imported_profiles.append((profile,imported_profile.pk))
            for old,pk in imported_profiles:
                stored=OracleConnectionProfile.objects.get(pk=pk)
                if (stored.username,stored.connect_string)!=(old.username,old.connect_string):raise CommandError('Connection mismatch; rolled back.')
                if old.password_encrypted and destination_cipher.decrypt(stored.password_encrypted.encode())!=source_cipher.decrypt(old.password_encrypted.encode()):raise CommandError('Connection password mismatch; rolled back.')
            if PortalUser.objects.count()!=len(existing)+len(users):raise CommandError('Account count mismatch; rolled back.')
            # Verify persisted ciphertext and unchanged hashes before commit.
            for old in users:
                new=PortalUser.objects.get(pk=mapping[old.pk].pk)
                if new.password!=old.password:raise CommandError('Stored password hash mismatch; rolled back.')
                if old.oracle_password_encrypted and destination_cipher.decrypt(new.oracle_password_encrypted.encode())!=source_cipher.decrypt(old.oracle_password_encrypted.encode()):raise CommandError('Stored credential mismatch; rolled back.')
            report={'imported_accounts':len(users),'imported_profiles':len(profiles),'destination_total':len(existing)+len(users),'source_unchanged':True,'skipped':skipped,'backup':str(backup_path),'accounts':[{'old_id':old,'new_account_id':f'OC-{new.pk:08d}','username':new.username} for old,new in mapping.items()]}
            report_path=backup_dir/f'import-report-{stamp}.json'
            report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')
        self.stdout.write(self.style.SUCCESS(f'Imported {len(users)} accounts and {len(profiles)} connection profiles. Source unchanged. Encrypted backup and ID mapping report: {backup_dir}'))
