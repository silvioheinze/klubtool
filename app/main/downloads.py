"""Authenticated file download responses for uploaded attachments."""

import mimetypes

from django.http import FileResponse, Http404
from django.urls import reverse


def serve_uploaded_file(file_field, filename):
    """Stream an uploaded file inline (e.g. PDF in a new tab)."""
    if not file_field or not file_field.name:
        raise Http404
    try:
        file_handle = file_field.open('rb')
    except OSError as exc:
        raise Http404 from exc
    display_name = filename or file_field.name.split('/')[-1]
    content_type, _ = mimetypes.guess_type(display_name)
    response = FileResponse(
        file_handle,
        as_attachment=False,
        filename=display_name,
    )
    if content_type:
        response['Content-Type'] = content_type
    return response


def build_attachment_download_url(attachment, request=None):
    """Return the authenticated download URL for a known attachment model instance."""
    from district.models import (
        CommitteeMeetingAttachment,
        DistrictEventAttachment,
        SessionAttachment,
    )
    from group.models import GroupMeetingAttachment
    from motion.models import (
        InquiryAttachment,
        InquiryStatusAnswerFile,
        MotionAttachment,
        MotionStatusAnswerFile,
    )

    path = None
    if isinstance(attachment, MotionAttachment):
        path = reverse(
            'motion:motion-attachment-download',
            kwargs={'motion_pk': attachment.motion_id, 'pk': attachment.pk},
        )
    elif isinstance(attachment, MotionStatusAnswerFile):
        path = reverse(
            'motion:motion-answer-file-download',
            kwargs={
                'motion_pk': attachment.status_entry.motion_id,
                'pk': attachment.pk,
            },
        )
    elif isinstance(attachment, InquiryAttachment):
        path = reverse(
            'inquiry:inquiry-attachment-download',
            kwargs={'inquiry_pk': attachment.inquiry_id, 'pk': attachment.pk},
        )
    elif isinstance(attachment, InquiryStatusAnswerFile):
        path = reverse(
            'inquiry:inquiry-answer-file-download',
            kwargs={
                'inquiry_pk': attachment.status_entry.inquiry_id,
                'pk': attachment.pk,
            },
        )
    elif isinstance(attachment, SessionAttachment):
        path = reverse(
            'district:session-attachment-download',
            kwargs={'session_pk': attachment.session_id, 'pk': attachment.pk},
        )
    elif isinstance(attachment, CommitteeMeetingAttachment):
        path = reverse(
            'district:committee-meeting-attachment-download',
            kwargs={
                'committee_meeting_pk': attachment.committee_meeting_id,
                'pk': attachment.pk,
            },
        )
    elif isinstance(attachment, DistrictEventAttachment):
        path = reverse(
            'district:event-attachment-download',
            kwargs={'event_pk': attachment.event_id, 'pk': attachment.pk},
        )
    elif isinstance(attachment, GroupMeetingAttachment):
        path = reverse(
            'group:meeting-attachment-download',
            kwargs={'meeting_pk': attachment.meeting_id, 'pk': attachment.pk},
        )
    else:
        return None

    if request is not None:
        return request.build_absolute_uri(path)
    return path