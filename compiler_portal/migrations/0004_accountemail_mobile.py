from django.db import migrations, models


def copy_unique_mobile(apps, schema_editor):
    AccountEmail = apps.get_model('compiler_portal', 'AccountEmail')
    User = apps.get_model('workbench', 'PortalUser')
    alias = schema_editor.connection.alias
    for record in AccountEmail.objects.using(alias).all().iterator():
        mobile = User.objects.using(alias).filter(pk=record.user_id).values_list('mobile_number', flat=True).first()
        if mobile and User.objects.using(alias).filter(mobile_number=mobile).count() == 1:
            AccountEmail.objects.using(alias).filter(pk=record.pk).update(mobile_number=mobile)


class Migration(migrations.Migration):
    dependencies = [('compiler_portal', '0003_accountemail_otp')]
    operations = [
        migrations.AddField('accountemail', 'mobile_number', models.CharField(max_length=15, unique=True, null=True, blank=True)),
        migrations.RunPython(copy_unique_mobile, migrations.RunPython.noop),
    ]
