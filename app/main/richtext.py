"""Shared rich text sanitization (Quill HTML and similar)."""

import re

import bleach

ALLOWED_TAGS = ['p', 'br', 'strong', 'b', 'em', 'i', 'u', 'ul', 'ol', 'li', 'a', 'span', 'div']
ALLOWED_ATTRS = {'a': ['href', 'title'], 'span': ['class'], 'div': ['class']}

_EMPTY_QUILL_HTML_RE = re.compile(
    r'^\s*(<p><br></p>|<p>\s*</p>|<br\s*/?>|\s)*$',
    re.IGNORECASE,
)


def sanitize_richtext_html(value):
    """Return sanitized HTML string (not marked safe)."""
    if not value:
        return ''
    return bleach.clean(value, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRS, strip=True)


def is_richtext_empty(value):
    """True if value is blank or Quill empty document."""
    if not value or not str(value).strip():
        return True
    cleaned = sanitize_richtext_html(value)
    if not cleaned.strip():
        return True
    return bool(_EMPTY_QUILL_HTML_RE.match(cleaned))


def plain_text_to_richtext_html(value):
    """Convert plain text (with newlines) to sanitized paragraph HTML."""
    if not value or not str(value).strip():
        return ''
    from django.template.defaultfilters import linebreaks

    html = str(linebreaks(value))
    return sanitize_richtext_html(html)