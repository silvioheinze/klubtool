"""Write path for login and page-view analytics (fails open on errors)."""

import logging
from datetime import timedelta

from django.utils import timezone

logger = logging.getLogger(__name__)

PAGEVIEW_DEBOUNCE_SECONDS = 60

SKIP_VIEW_NAMES = frozenset({
    'system-stats',
    'account_login_redirect',
    'account_signup_redirect',
    'account_logout_redirect',
})

SKIP_PATH_PREFIXES = (
    '/admin/',
    '/mcp',
    '/mcp/',
    '/i18n/',
    '/static/',
    '/media/',
    '/uploads/attachments/',
)


def record_login_event(user) -> None:
    from user.models import LoginEvent

    LoginEvent.objects.create(user=user)


def should_record_page_view(request) -> bool:
    if request.method != 'GET':
        return False
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return False
    path = request.path
    for prefix in SKIP_PATH_PREFIXES:
        if path.startswith(prefix):
            return False
    match = getattr(request, 'resolver_match', None)
    if not match or not match.view_name:
        return False
    if match.view_name in SKIP_VIEW_NAMES:
        return False
    return True


def record_page_view(request) -> None:
    if not should_record_page_view(request):
        return

    from user.models import PageView

    view_name = request.resolver_match.view_name
    user = request.user
    cutoff = timezone.now() - timedelta(seconds=PAGEVIEW_DEBOUNCE_SECONDS)
    if PageView.objects.filter(
        user=user,
        view_name=view_name,
        viewed_at__gte=cutoff,
    ).exists():
        return
    PageView.objects.create(user=user, view_name=view_name)


def should_record_request_error(exc: BaseException) -> bool:
    from django.core.exceptions import PermissionDenied, SuspiciousOperation
    from django.http import Http404

    if isinstance(exc, (Http404, PermissionDenied, SuspiciousOperation)):
        return False
    return True


def record_request_error(request, exc: BaseException) -> None:
    if not should_record_request_error(exc):
        return

    from user.models import RequestError

    match = getattr(request, 'resolver_match', None)
    view_name = ''
    if match and match.view_name:
        view_name = match.view_name

    user = None
    if getattr(request, 'user', None) and request.user.is_authenticated:
        user = request.user

    message = ' '.join(str(exc).splitlines())[:500]
    try:
        RequestError.objects.create(
            user=user,
            view_name=view_name,
            exception_type=type(exc).__name__,
            message=message,
        )
    except Exception:
        logger.exception('Failed to persist request error')