# Data migration: existing plain text -> version 1 HTML snapshots

from django.db import migrations


def _to_html(sanitize_fn, plain_to_html_fn, raw):
    if not raw or not str(raw).strip():
        return ''
    raw = str(raw)
    if '<' in raw and '>' in raw:
        return sanitize_fn(raw)
    return plain_to_html_fn(raw)


def populate_motion_text_versions(apps, schema_editor):
    Motion = apps.get_model('motion', 'Motion')
    MotionTextVersion = apps.get_model('motion', 'MotionTextVersion')
    from main.richtext import plain_text_to_richtext_html, sanitize_richtext_html

    for motion in Motion.objects.iterator():
        text_raw = motion.text or ''
        rationale_raw = motion.rationale or ''
        if not text_raw.strip() and not rationale_raw.strip():
            continue
        text = _to_html(sanitize_richtext_html, plain_text_to_richtext_html, text_raw)
        rationale = _to_html(sanitize_richtext_html, plain_text_to_richtext_html, rationale_raw)
        if not text and not rationale:
            continue
        MotionTextVersion.objects.create(
            motion_id=motion.pk,
            number=1,
            text=text,
            rationale=rationale,
            created_by_id=motion.submitted_by_id,
        )
        if text != text_raw or rationale != rationale_raw:
            Motion.objects.filter(pk=motion.pk).update(text=text, rationale=rationale)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('motion', '0041_motion_text_version'),
    ]

    operations = [
        migrations.RunPython(populate_motion_text_versions, noop_reverse),
    ]