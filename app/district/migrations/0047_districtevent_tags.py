import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('district', '0046_session_status_translated_labels'),
    ]

    operations = [
        migrations.CreateModel(
            name='DistrictEventTag',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(help_text='Tag name', max_length=50)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                (
                    'district',
                    models.ForeignKey(
                        help_text='District this tag belongs to',
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='event_tags',
                        to='district.district',
                    ),
                ),
            ],
            options={
                'verbose_name': 'District Event Tag',
                'verbose_name_plural': 'District Event Tags',
                'ordering': ['name'],
            },
        ),
        migrations.AddField(
            model_name='districtevent',
            name='tags',
            field=models.ManyToManyField(
                blank=True,
                help_text='Keywords for categorizing this event',
                related_name='events',
                to='district.districteventtag',
            ),
        ),
        migrations.AddConstraint(
            model_name='districteventtag',
            constraint=models.UniqueConstraint(
                fields=('district', 'name'),
                name='district_districteventtag_district_name_uniq',
            ),
        ),
    ]