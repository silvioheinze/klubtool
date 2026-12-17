"""Append-only motion text/rationale version snapshots."""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from main.richtext import is_richtext_empty, sanitize_richtext_html

from .models import Inquiry, InquiryTextVersion, Motion, MotionTextVersion


class MotionVersionSaveError(Exception):
    """Validation error when saving a motion text version."""


class InquiryVersionSaveError(Exception):
    """Validation error when saving an inquiry text version."""


def user_can_edit_motion(user, motion):
    """Same rules as MotionUpdateView."""
    from motion.views import _get_user_accessible_group_ids

    if user.is_superuser or user.has_role_permission('motion.edit'):
        return True
    if motion.group_id is None:
        return False
    group_ids = _get_user_accessible_group_ids(user)
    return group_ids is not None and motion.group_id in group_ids


def user_can_add_motion_text_version(user, motion):
    """Same access as motion edit, and motion must still be draft."""
    if motion.status != 'draft':
        return False
    return user_can_edit_motion(user, motion)


def save_motion_text_version(motion, user, text, rationale):
    """
    Sanitize, validate, and append a version if content changed.
    Updates motion.text and motion.rationale to the latest snapshot.
    Returns the new MotionTextVersion, or None if unchanged (no row added).
    """
    text = sanitize_richtext_html(text or '')
    rationale = sanitize_richtext_html(rationale or '')

    if is_richtext_empty(text) and is_richtext_empty(rationale):
        raise MotionVersionSaveError(
            _('At least one of motion text or rationale is required.')
        )

    with transaction.atomic():
        motion = Motion.objects.select_for_update().get(pk=motion.pk)
        latest = (
            MotionTextVersion.objects.filter(motion=motion)
            .order_by('-number')
            .first()
        )
        if latest and latest.text == text and latest.rationale == rationale:
            return None

        next_number = (latest.number + 1) if latest else 1
        version = MotionTextVersion.objects.create(
            motion=motion,
            number=next_number,
            text=text,
            rationale=rationale,
            created_by=user,
        )
        motion.text = text
        motion.rationale = rationale
        motion.save(update_fields=['text', 'rationale', 'last_modified', 'updated_at'])
        return version


def apply_motion_text_from_api(user, motion, *, text=None, rationale=None):
    """
    Apply text/rationale from MCP create/update when those keys were provided.
    text/rationale are raw argument values (may be None if key omitted).
    """
    if text is None and rationale is None:
        return None
    if motion.status != 'draft':
        raise PermissionDenied(
            _('Motion text can only be changed while the motion is a draft.')
        )
    if not user_can_add_motion_text_version(user, motion):
        raise PermissionDenied(
            _('You do not have permission to update motion text.')
        )
    new_text = motion.text if text is None else text
    new_rationale = motion.rationale if rationale is None else rationale
    return save_motion_text_version(motion, user, new_text, new_rationale)


def user_can_edit_inquiry(user, inquiry):
    """Same rules as InquiryUpdateView."""
    from motion.views import _get_user_accessible_group_ids

    if user.is_superuser or user.has_role_permission('motion.edit'):
        return True
    if inquiry.group_id is None:
        return False
    group_ids = _get_user_accessible_group_ids(user)
    return group_ids is not None and inquiry.group_id in group_ids


def user_can_add_inquiry_text_version(user, inquiry):
    """Same access as inquiry edit, and inquiry must still be draft."""
    if inquiry.status != 'draft':
        return False
    return user_can_edit_inquiry(user, inquiry)


def save_inquiry_text_version(inquiry, user, text):
    """
    Sanitize, validate, and append a version if content changed.
    Updates inquiry.text to the latest snapshot.
    Returns the new InquiryTextVersion, or None if unchanged (no row added).
    """
    text = sanitize_richtext_html(text or '')

    if is_richtext_empty(text):
        raise InquiryVersionSaveError(
            _('Inquiry text is required.')
        )

    with transaction.atomic():
        inquiry = Inquiry.objects.select_for_update().get(pk=inquiry.pk)
        latest = (
            InquiryTextVersion.objects.filter(inquiry=inquiry)
            .order_by('-number')
            .first()
        )
        if latest and latest.text == text:
            return None

        next_number = (latest.number + 1) if latest else 1
        version = InquiryTextVersion.objects.create(
            inquiry=inquiry,
            number=next_number,
            text=text,
            created_by=user,
        )
        inquiry.text = text
        inquiry.save(update_fields=['text', 'last_modified', 'updated_at'])
        return version


def apply_inquiry_text_from_api(user, inquiry, *, text=None):
    """
    Apply text from MCP create/update when the key was provided.
    text is raw argument value (may be None if key omitted).
    """
    if text is None:
        return None
    if inquiry.status != 'draft':
        raise PermissionDenied(
            _('Inquiry text can only be changed while the inquiry is a draft.')
        )
    if not user_can_add_inquiry_text_version(user, inquiry):
        raise PermissionDenied(
            _('You do not have permission to update inquiry text.')
        )
    return save_inquiry_text_version(inquiry, user, text)