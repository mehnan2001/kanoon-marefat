from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('payments', '0003_alter_payment_method')]
    operations = [
        migrations.AddField('payment', 'bale_notification_status', models.CharField(blank=True, default='pending', max_length=24)),
        migrations.AddField('payment', 'bale_notification_attempts', models.PositiveSmallIntegerField(default=0)),
        migrations.AddField('payment', 'bale_notification_error', models.CharField(blank=True, max_length=80)),
        migrations.AddField('payment', 'bale_notified_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('payment', 'sms_notification_status', models.CharField(blank=True, default='pending', max_length=24)),
    ]
