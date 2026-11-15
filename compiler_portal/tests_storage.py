import io
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from compiler_portal.database import portal_database
from compiler_portal.models import SavedSqlFile, StoredFile
from compiler_portal.storage import DatabaseStorage
from workbench.models import PortalUser, OracleConnectionProfile

class DatabaseConfigurationTests(SimpleTestCase):
    def test_production_refuses_temporary_storage(self):
        with self.assertRaises(ImproperlyConfigured):
            portal_database('/tmp',True,{})
    def test_postgres_uses_tls_and_short_connections(self):
        config=portal_database('/tmp',True,{'DATABASE_URL':'postgresql://demo:example@db.invalid/portal'})
        self.assertEqual(config['ENGINE'],'django.db.backends.postgresql')
        self.assertEqual(config['OPTIONS']['sslmode'],'require')
        self.assertEqual(config['CONN_MAX_AGE'],0)
    def test_production_rejects_insecure_postgres_and_other_backends(self):
        for url in ['postgresql://demo:example@db.invalid/portal?sslmode=disable','sqlite:///temporary.db']:
            with self.assertRaises(ImproperlyConfigured): portal_database('/tmp',True,{'DATABASE_URL':url})
    def test_bad_url_does_not_leak_credentials(self):
        secret='private-test-value'
        try: portal_database('/tmp',True,{'DATABASE_URL':f'postgresql://demo:{secret}@db.invalid:notaport/portal'})
        except ImproperlyConfigured as exc: self.assertNotIn(secret,str(exc))
        else: self.fail('Invalid database URL accepted')

class DurableStorageTests(TestCase):
    def setUp(self):
        self.user=PortalUser.objects.create_user(username='durable-user',password='Durable-test-password-8351')
        self.client.force_login(self.user)
        session=self.client.session
        from workbench.tab_auth import digest
        session['compiler_tab_hash']=digest('a'*64)
        session.save()
        self.headers={'HTTP_X_COMPILER_TAB':'a'*64,'HTTP_ORIGIN':'http://testserver'}
    def test_saved_sql_survives_workspace_change_and_is_owned(self):
        session={'settings':{'connectString':'db.invalid/service','user':'DEMO'},'workspace_id':'first'}
        with patch('compiler_portal.files.current_oracle_session',return_value=session):
            response=self.client.post('/api/files',{'fileName':'practice.sql','sql':'select 1 from dual;'},content_type='application/json',**self.headers)
            self.assertEqual(response.status_code,200)
            session['workspace_id']='after-restart'
            response=self.client.get('/api/files/practice.sql',**self.headers)
            self.assertEqual(response.json()['sql'],'select 1 from dual;')
            other=PortalUser.objects.create_user(username='another-user',password='Other-test-password-8351')
            SavedSqlFile.objects.filter(owner=self.user).update(owner=other)
            self.assertEqual(self.client.get('/api/files/practice.sql',**self.headers).status_code,404)
    def test_media_survives_new_storage_instance(self):
        name=DatabaseStorage().save('portal-avatars/test.png',ContentFile(b'image-data'))
        self.assertEqual(DatabaseStorage().open(name).read(),b'image-data')
    @override_settings(DB_CREDENTIALS_ENCRYPTION_KEY='durable-backup-encryption-key-separate-from-web-secret')
    def test_encrypted_backup_restore_preserves_passwords_and_connections(self):
        self.user.set_oracle_credentials('DEMO','secret-database-password','db.invalid/service')
        self.user.save()
        OracleConnectionProfile.objects.create(owner=self.user,name='FreeSQL',username='DEMO',connect_string='db.invalid/service',password_encrypted=self.user.oracle_password_encrypted)
        SavedSqlFile.objects.create(owner=self.user,database_identity='x'*64,name='backup.sql',sql='select 1 from dual;')
        StoredFile.objects.create(name='avatar',content=b'avatar-content')
        with tempfile.TemporaryDirectory() as folder:
            backup=Path(folder)/'portal.backup'
            call_command('backup_compiler',output=str(backup),stdout=io.StringIO())
            self.assertNotIn(b'secret-database-password',backup.read_bytes())
            self.assertNotIn(b'durable-user',backup.read_bytes())
            with self.assertRaises(CommandError): call_command('restore_compiler',input=str(backup),confirm_empty=True)
            self.user.delete()
            StoredFile.objects.all().delete()
            call_command('restore_compiler',input=str(backup),confirm_empty=True,stdout=io.StringIO())
        restored=PortalUser.objects.get(username='durable-user')
        self.assertTrue(restored.check_password('Durable-test-password-8351'))
        self.assertEqual(restored.get_oracle_password(),'secret-database-password')
        self.assertEqual(OracleConnectionProfile.objects.get(owner=restored).password_encrypted,restored.oracle_password_encrypted)
        self.assertEqual(SavedSqlFile.objects.get(owner=restored).name,'backup.sql')
        self.assertEqual(bytes(StoredFile.objects.get(name='avatar').content),b'avatar-content')
