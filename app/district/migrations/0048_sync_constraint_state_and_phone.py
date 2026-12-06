# Sync migration graph with models after local -> district rename.
# Constraints were renamed in 0039 via RunPython; this updates Django state only.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('district', '0047_districtevent_tags'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.RemoveConstraint(
                    model_name='committeeparticipationsubstitute',
                    name='local_committeeparticipation_meeting_member_uniq',
                ),
                migrations.RemoveConstraint(
                    model_name='committeeparticipationsubstitute',
                    name='local_committeeparticipation_meeting_sub_uniq',
                ),
                migrations.RemoveConstraint(
                    model_name='districteventparticipation',
                    name='local_localeventparticipation_event_user_uniq',
                ),
                migrations.RemoveConstraint(
                    model_name='sessionexcuse',
                    name='local_sessionexcuse_session_user_uniq',
                ),
                migrations.AlterField(
                    model_name='party',
                    name='district',
                    field=models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='parties',
                        to='district.district',
                    ),
                ),
                migrations.AddConstraint(
                    model_name='committeeparticipationsubstitute',
                    constraint=models.UniqueConstraint(
                        fields=('committee_meeting', 'member'),
                        name='district_committeeparticipation_meeting_member_uniq',
                    ),
                ),
                migrations.AddConstraint(
                    model_name='committeeparticipationsubstitute',
                    constraint=models.UniqueConstraint(
                        fields=('committee_meeting', 'substitute_member'),
                        name='district_committeeparticipation_meeting_sub_uniq',
                    ),
                ),
                migrations.AddConstraint(
                    model_name='districteventparticipation',
                    constraint=models.UniqueConstraint(
                        fields=('event', 'user'),
                        name='district_districteventparticipation_event_user_uniq',
                    ),
                ),
                migrations.AddConstraint(
                    model_name='sessionexcuse',
                    constraint=models.UniqueConstraint(
                        fields=('session', 'user'),
                        name='district_sessionexcuse_session_user_uniq',
                    ),
                ),
            ],
        ),
    ]