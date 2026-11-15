from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('compiler_portal', '0002_emailbudget_accountemail')]
    operations = [
        migrations.AddField('accountemail', 'otp_digest', models.CharField(max_length=64, blank=True, default='')),
        migrations.AddField('accountemail', 'otp_expires_at', models.DateTimeField(null=True, blank=True)),
        migrations.AddField('accountemail', 'otp_sent_at', models.DateTimeField(null=True, blank=True)),
        migrations.AddField('accountemail', 'otp_attempts', models.PositiveSmallIntegerField(default=0)),
    ]
