from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('registrations', '0007_registration_expired_at_and_more')]
    operations = [migrations.AddField(
        model_name='registrationnotification', name='last_attempt_at',
        field=models.DateTimeField(blank=True, null=True),
    )]
