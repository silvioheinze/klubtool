"""Query helpers for the admin system statistics dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from auditlog.models import LogEntry

from user.models import LoginEvent, PageView, RequestError

User = get_user_model()

RETENTION_DAYS = 400
RANGE_CHOICES = ('24h', '7d', '30d')
DEFAULT_RANGE = '7d'

ACTION_LABELS = {
    LogEntry.Action.CREATE: _('Create'),
    LogEntry.Action.UPDATE: _('Update'),
    LogEntry.Action.DELETE: _('Delete'),
}

VIEW_NAME_LABELS = {
    'home': _('Home'),
    'user-settings': _('Settings'),
    'user-list': _('User Management'),
    'admin-settings': _('Admin Settings'),
    'system-stats': _('System statistics'),
    'motion:motion-list': _('Motions'),
    'motion:motion-detail': _('Motion detail'),
    'inquiry:inquiry-list': _('Inquiries'),
    'inquiry:inquiry-detail': _('Inquiry detail'),
    'district:session-detail': _('Session detail'),
    'district:council-detail': _('Council detail'),
    'group:meeting-detail': _('Group meeting detail'),
    'group:group-detail': _('Group detail'),
}


@dataclass(frozen=True)
class TimeWindow:
    key: str
    label: str
    start: timezone.datetime
    end: timezone.datetime
    previous_start: timezone.datetime
    previous_end: timezone.datetime


def parse_range(raw: str | None) -> str:
    if raw in RANGE_CHOICES:
        return raw
    return DEFAULT_RANGE


def build_time_window(range_key: str) -> TimeWindow:
    now = timezone.now()
    if range_key == '24h':
        delta = timedelta(hours=24)
        label = _('Last 24 hours')
    elif range_key == '30d':
        delta = timedelta(days=30)
        label = _('Last 30 days')
    else:
        delta = timedelta(days=7)
        label = _('Last 7 days')

    start = now - delta
    previous_end = start
    previous_start = start - delta
    return TimeWindow(
        key=range_key,
        label=label,
        start=start,
        end=now,
        previous_start=previous_start,
        previous_end=previous_end,
    )


def purge_old_analytics() -> None:
    cutoff = timezone.now() - timedelta(days=RETENTION_DAYS)
    LoginEvent.objects.filter(logged_in_at__lt=cutoff).delete()
    PageView.objects.filter(viewed_at__lt=cutoff).delete()
    RequestError.objects.filter(occurred_at__lt=cutoff).delete()


def _first_tracked_at() -> timezone.datetime | None:
    login_first = LoginEvent.objects.order_by('logged_in_at').values_list('logged_in_at', flat=True).first()
    page_first = PageView.objects.order_by('viewed_at').values_list('viewed_at', flat=True).first()
    error_first = _first_error_tracked_at()
    candidates = [value for value in (login_first, page_first, error_first) if value]
    return min(candidates) if candidates else None


def _first_error_tracked_at() -> timezone.datetime | None:
    return RequestError.objects.order_by('occurred_at').values_list('occurred_at', flat=True).first()


def _can_compare_tracked_metric(first_at: timezone.datetime | None, previous_start: timezone.datetime) -> bool:
    if first_at is None:
        return False
    return first_at <= previous_start


def _count_log_entries(start, end) -> int:
    return LogEntry.objects.filter(timestamp__gte=start, timestamp__lte=end).count()


def _count_login_events(start, end) -> int:
    return LoginEvent.objects.filter(logged_in_at__gte=start, logged_in_at__lte=end).count()


def _count_page_views(start, end) -> int:
    return PageView.objects.filter(viewed_at__gte=start, viewed_at__lte=end).count()


def _count_request_errors(start, end) -> int:
    return RequestError.objects.filter(occurred_at__gte=start, occurred_at__lte=end).count()


def _count_active_users(start, end) -> int:
    return User.objects.filter(
        last_login__isnull=False,
        last_login__gte=start,
        last_login__lte=end,
    ).count()


def _time_series(qs, time_field: str, window: TimeWindow, *, use_hours: bool):
    trunc = TruncHour(time_field) if use_hours else TruncDate(time_field)
    rows = (
        qs.filter(**{f'{time_field}__gte': window.start, f'{time_field}__lte': window.end})
        .annotate(bucket=trunc)
        .values('bucket')
        .annotate(count=Count('id'))
        .order_by('bucket')
    )
    return [{'bucket': row['bucket'], 'count': row['count']} for row in rows if row['bucket']]


def _top_changes(start, end, limit: int = 15):
    total = _count_log_entries(start, end)
    if total == 0:
        return [], 0
    rows = (
        LogEntry.objects.filter(timestamp__gte=start, timestamp__lte=end)
        .values('content_type__model', 'action')
        .annotate(count=Count('id'))
        .order_by('-count')[:limit]
    )
    items = []
    for row in rows:
        model_name = row['content_type__model'] or _('Unknown')
        action_label = ACTION_LABELS.get(row['action'], _('Unknown'))
        share = (row['count'] / total) * 100
        items.append({
            'model': model_name,
            'action': action_label,
            'count': row['count'],
            'share': share,
        })
    return items, total


def _top_pages(start, end, limit: int = 15):
    rows = (
        PageView.objects.filter(viewed_at__gte=start, viewed_at__lte=end)
        .values('view_name')
        .annotate(
            views=Count('id'),
            unique_users=Count('user', distinct=True),
        )
        .order_by('-views')[:limit]
    )
    items = []
    for row in rows:
        view_name = row['view_name']
        label = VIEW_NAME_LABELS.get(view_name, view_name)
        items.append({
            'view_name': view_name,
            'label': label,
            'views': row['views'],
            'unique_users': row['unique_users'],
        })
    return items


def _top_editors(start, end, limit: int = 10):
    rows = (
        LogEntry.objects.filter(
            timestamp__gte=start,
            timestamp__lte=end,
            actor__isnull=False,
        )
        .values('actor_id', 'actor__username')
        .annotate(count=Count('id'))
        .order_by('-count')[:limit]
    )
    return [
        {
            'user_id': row['actor_id'],
            'username': row['actor__username'],
            'count': row['count'],
        }
        for row in rows
    ]


def _active_users_table(start, end, limit: int = 50):
    login_counts = (
        LoginEvent.objects.filter(logged_in_at__gte=start, logged_in_at__lte=end)
        .values('user_id')
        .annotate(login_count=Count('id'))
    )
    login_map = {row['user_id']: row['login_count'] for row in login_counts}

    users = (
        User.objects.filter(
            last_login__isnull=False,
            last_login__gte=start,
            last_login__lte=end,
        )
        .order_by('-last_login')[:limit]
    )
    rows = []
    for user in users:
        rows.append({
            'user': user,
            'login_count': login_map.get(user.pk, 0),
        })
    return rows


def _kpi(name, current, previous, *, can_compare: bool, invert_delta: bool = False):
    delta = None
    if can_compare and previous is not None:
        delta = current - previous
    return {
        'name': name,
        'current': current,
        'previous': previous if can_compare else None,
        'delta': delta,
        'invert_delta': invert_delta,
    }


def _max_bar_value(*series_list):
    values = []
    for series in series_list:
        values.extend(point['count'] for point in series)
    return max(values) if values else 1


def _top_errors(start, end, limit: int = 15):
    total = _count_request_errors(start, end)
    if total == 0:
        return [], 0
    rows = (
        RequestError.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
        .values('exception_type', 'view_name')
        .annotate(count=Count('id'))
        .order_by('-count')[:limit]
    )
    items = []
    for row in rows:
        raw_view_name = row['view_name'] or ''
        view_label = VIEW_NAME_LABELS.get(raw_view_name, raw_view_name or _('(unknown view)'))
        share = (row['count'] / total) * 100
        items.append({
            'exception_type': row['exception_type'],
            'view_name': raw_view_name or _('(unknown view)'),
            'view_label': view_label,
            'count': row['count'],
            'share': share,
        })
    return items, total


def _recent_errors(start, end, limit: int = 20):
    errors = (
        RequestError.objects.filter(occurred_at__gte=start, occurred_at__lte=end)
        .select_related('user')
        .order_by('-occurred_at')[:limit]
    )
    rows = []
    for error in errors:
        view_name = error.view_name or _('(unknown view)')
        rows.append({
            'occurred_at': error.occurred_at,
            'exception_type': error.exception_type,
            'view_name': view_name,
            'view_label': VIEW_NAME_LABELS.get(error.view_name, view_name),
            'user': error.user,
            'message': error.message,
        })
    return rows


def build_dashboard_context(range_key: str) -> dict:
    purge_old_analytics()
    window = build_time_window(range_key)
    first_tracked = _first_tracked_at()
    first_error_tracked = _first_error_tracked_at()
    can_compare_login = _can_compare_tracked_metric(first_tracked, window.previous_start)
    can_compare_pages = can_compare_login
    can_compare_errors = _can_compare_tracked_metric(first_error_tracked, window.previous_start)

    current_active = _count_active_users(window.start, window.end)
    prev_active = _count_active_users(window.previous_start, window.previous_end)

    current_logins = _count_login_events(window.start, window.end)
    prev_logins = _count_login_events(window.previous_start, window.previous_end) if can_compare_login else None

    current_views = _count_page_views(window.start, window.end)
    prev_views = _count_page_views(window.previous_start, window.previous_end) if can_compare_pages else None

    current_changes = _count_log_entries(window.start, window.end)
    prev_changes = _count_log_entries(window.previous_start, window.previous_end)

    current_errors = _count_request_errors(window.start, window.end)
    prev_errors = (
        _count_request_errors(window.previous_start, window.previous_end)
        if can_compare_errors
        else None
    )

    use_hours = window.key == '24h'
    page_series = _time_series(PageView.objects.all(), 'viewed_at', window, use_hours=use_hours)
    change_series = _time_series(LogEntry.objects.all(), 'timestamp', window, use_hours=use_hours)
    error_series = _time_series(RequestError.objects.all(), 'occurred_at', window, use_hours=use_hours)
    chart_max = _max_bar_value(page_series, change_series)
    error_chart_max = _max_bar_value(error_series)

    top_changes, changes_total = _top_changes(window.start, window.end)
    top_pages = _top_pages(window.start, window.end)
    top_editors = _top_editors(window.start, window.end)
    top_errors, errors_total = _top_errors(window.start, window.end)
    recent_errors = _recent_errors(window.start, window.end)
    active_users = _active_users_table(window.start, window.end)

    tracking_starts = [value for value in (first_tracked, first_error_tracked) if value]
    tracking_partial = bool(tracking_starts and min(tracking_starts) > window.start)

    return {
        'range_key': window.key,
        'range_label': window.label,
        'range_choices': [
            ('24h', _('24 hours')),
            ('7d', _('7 days')),
            ('30d', _('30 days')),
        ],
        'kpis': [
            _kpi(_('Active users'), current_active, prev_active, can_compare=True),
            _kpi(_('Login events'), current_logins, prev_logins, can_compare=can_compare_login),
            _kpi(_('Page views'), current_views, prev_views, can_compare=can_compare_pages),
            _kpi(_('Changes'), current_changes, prev_changes, can_compare=True),
            _kpi(
                _('Errors'),
                current_errors,
                prev_errors,
                can_compare=can_compare_errors,
                invert_delta=True,
            ),
        ],
        'page_series': page_series,
        'change_series': change_series,
        'error_series': error_series,
        'chart_max': chart_max,
        'error_chart_max': error_chart_max,
        'use_hourly_chart': use_hours,
        'top_changes': top_changes,
        'changes_total': changes_total,
        'top_pages': top_pages,
        'top_editors': top_editors,
        'top_errors': top_errors,
        'errors_total': errors_total,
        'recent_errors': recent_errors,
        'active_users': active_users,
        'tracking_started_at': first_tracked,
        'tracking_partial': tracking_partial,
    }