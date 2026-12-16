from django import template
from django.utils.safestring import mark_safe

from main.richtext import sanitize_richtext_html

register = template.Library()


@register.filter
def sanitize_richtext(value):
    """Sanitize HTML from rich text fields for safe display."""
    return mark_safe(sanitize_richtext_html(value))


@register.filter
def get_item(dictionary, key):
    """Get an item from a dictionary by key."""
    if dictionary is None:
        return None
    return dictionary.get(key)
