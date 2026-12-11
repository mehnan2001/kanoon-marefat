from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('payments', '0001_initial')]
    operations = [
        migrations.AlterField('payment', 'method', models.CharField(choices=[('card', 'card'), ('online', 'online'), ('bale', 'Bale')], default='card', max_length=10)),
        migrations.AddField('paymentconfiguration', 'bale_enabled', models.BooleanField(default=False)),
        migrations.AddField('paymentconfiguration', 'bale_test_mode', models.BooleanField(default=True)),
        migrations.AddField('paymentconfiguration', 'bale_username', models.CharField(blank=True, max_length=100)),
        migrations.AddField('payment', 'bale_payload', models.CharField(blank=True, max_length=128, null=True, unique=True)),
        migrations.AddField('payment', 'bale_invoice_id', models.CharField(blank=True, max_length=200)),
        migrations.AddField('payment', 'external_transaction_id', models.CharField(blank=True, max_length=200)),
        migrations.AddField('payment', 'expires_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('payment', 'error_code', models.CharField(blank=True, max_length=80)),
        migrations.AddField('payment', 'provider_data', models.JSONField(blank=True, default=dict)),
        migrations.AddConstraint('payment', models.UniqueConstraint(condition=~models.Q(('external_transaction_id', '')), fields=('external_transaction_id',), name='unique_bale_external_transaction')),
    ]
