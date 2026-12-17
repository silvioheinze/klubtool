# Data migration: existing plain text -> version 1 HTML snapshots

from django.db import migrations


def _to_html(sanitize_fn, plain_to_html_fn, raw):
    if not raw or not str(raw).strip():
        return ''
    raw = str(raw)
    if '<' in raw and '>' in raw:
        return sanitize_fn(raw)
    return plain_to_html_fn(raw)


def populate_inquiry_text_versions(apps, schema_editor):
    Inquiry = apps.get_model('motion', 'Inquiry')
    InquiryTextVersion = apps.get_model('motion', 'InquiryTextVersion')
    from main.richtext import plain_text_to_richtext_html, sanitize_richtext_html

    for inquiry in Inquiry.objects.iterator():
        text_raw = inquiry.text or ''
        if not text_raw.strip():
            continue
        text = _to_html(sanitize_richtext_html, plain_text_to_richtext_html, text_raw)
        if not text:
            continue
        InquiryTextVersion.objects.create(
            inquiry_id=inquiry.pk,
            number=1,
            text=text,
            created_by_id=inquiry.submitted_by_id,
        )
        if text != text_raw:
            Inquiry.objects.filter(pk=inquiry.pk).update(text=text)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('motion', '0043_inquiry_text_version'),
    ]

    operations = [
        migrations.RunPython(populate_inquiry_text_versions, noop_reverse),
    ]