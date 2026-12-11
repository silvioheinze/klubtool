from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('user', '0016_login_event_page_view'),
    ]

    operations = [
        migrations.CreateModel(
            name='RequestError',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('view_name', models.CharField(blank=True, max_length=200)),
                ('exception_type', models.CharField(max_length=200)),
                ('message', models.CharField(blank=True, max_length=500)),
                ('occurred_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='request_errors', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Request error',
                'verbose_name_plural': 'Request errors',
                'ordering': ['-occurred_at'],
                'indexes': [models.Index(fields=['exception_type', 'view_name', 'occurred_at'], name='user_reques_excepti_8a3c1e_idx')],
            },
        ),
    ]