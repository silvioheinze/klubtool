from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in
from django.core.exceptions import PermissionDenied
from django.core.signals import got_request_exception
from django.http import Http404
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType

from user.analytics import (
    PAGEVIEW_DEBOUNCE_SECONDS,
    record_page_view,
    record_request_error,
    should_record_page_view,
    should_record_request_error,
)
from user.middleware import PageViewMiddleware
from user.models import LoginEvent, PageView, RequestError, Role
from user.stats import build_dashboard_context, parse_range

User = get_user_model()


class SystemStatsAccessTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='admin', email='admin@example.com', password='pass',
        )
        self.user = User.objects.create_user(
            username='regular', email='regular@example.com', password='pass',
        )

    def test_superuser_can_view_system_stats(self):
        self.client.login(username='admin', password='pass')
        response = self.client.get(reverse('system-stats'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'user/system_stats.html')

    def test_regular_user_forbidden(self):
        self.client.login(username='regular', password='pass')
        response = self.client.get(reverse('system-stats'))
        self.assertEqual(response.status_code, 403)

    def test_range_query_param(self):
        self.client.login(username='admin', password='pass')
        response = self.client.get(reverse('system-stats'), {'range': '24h'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['range_key'], '24h')


class LoginEventSignalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='u1', email='u1@example.com', password='pass',
        )

    def test_user_logged_in_creates_login_event(self):
        request = RequestFactory().get('/')
        user_logged_in.send(sender=User, request=request, user=self.user)
        self.assertEqual(LoginEvent.objects.filter(user=self.user).count(), 1)


class PageViewAnalyticsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='pv', email='pv@example.com', password='pass',
        )
        self.factory = RequestFactory()

    def _request(self, path='/user/settings/', view_name='user-settings', method='GET'):
        request = self.factory.generic(method, path)
        request.user = self.user
        request.resolver_match = MagicMock(view_name=view_name)
        return request

    def test_skips_anonymous_and_non_get(self):
        request = self._request()
        request.user = MagicMock(is_authenticated=False)
        self.assertFalse(should_record_page_view(request))
        post = self._request(method='POST')
        self.assertFalse(should_record_page_view(post))

    def test_skips_admin_and_system_stats(self):
        self.assertFalse(should_record_page_view(self._request('/admin/', 'admin:index')))
        self.assertFalse(should_record_page_view(self._request('/user/system-stats/', 'system-stats')))

    def test_records_view_and_debounces(self):
        record_page_view(self._request())
        self.assertEqual(PageView.objects.count(), 1)
        record_page_view(self._request())
        self.assertEqual(PageView.objects.count(), 1)

    def test_debounce_expires(self):
        record_page_view(self._request())
        PageView.objects.update(
            viewed_at=timezone.now() - timedelta(seconds=PAGEVIEW_DEBOUNCE_SECONDS + 1),
        )
        record_page_view(self._request())
        self.assertEqual(PageView.objects.count(), 2)

    @override_settings(MIDDLEWARE=[
        'django.contrib.sessions.middleware.SessionMiddleware',
        'django.contrib.auth.middleware.AuthenticationMiddleware',
        'user.middleware.PageViewMiddleware',
    ])
    def test_middleware_records_on_response(self):
        middleware = PageViewMiddleware(lambda req: MagicMock(status_code=200))
        request = self._request()
        middleware(request)
        self.assertEqual(PageView.objects.count(), 1)


class StatsQueryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(
            username='stats', email='stats@example.com', password='pass',
        )
        self.user.last_login = timezone.now() - timedelta(hours=2)
        self.user.save(update_fields=['last_login'])
        LoginEvent.objects.create(user=self.user)
        PageView.objects.create(user=self.user, view_name='user-settings')

    def test_parse_range_defaults_invalid(self):
        self.assertEqual(parse_range('invalid'), '7d')
        self.assertEqual(parse_range('30d'), '30d')

    def test_build_dashboard_includes_active_user(self):
        context = build_dashboard_context('7d')
        self.assertEqual(context['range_key'], '7d')
        self.assertTrue(context['kpis'])
        self.assertEqual(len(context['active_users']), 1)
        self.assertEqual(context['top_pages'][0]['view_name'], 'user-settings')

    def test_top_changes_from_audit_log(self):
        ct = ContentType.objects.get_for_model(Role)
        LogEntry.objects.create(
            content_type=ct,
            object_pk='1',
            object_repr='test',
            action=LogEntry.Action.CREATE,
            changes='{}',
        )
        context = build_dashboard_context('7d')
        self.assertGreaterEqual(context['changes_total'], 1)
        models = [row['model'] for row in context['top_changes']]
        self.assertIn('role', models)


class RequestErrorAnalyticsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='err', email='err@example.com', password='pass',
        )
        self.factory = RequestFactory()

    def _request(self, view_name='user-settings'):
        request = self.factory.get('/user/settings/')
        request.user = self.user
        request.resolver_match = MagicMock(view_name=view_name)
        return request

    def test_skips_expected_client_errors(self):
        self.assertFalse(should_record_request_error(Http404()))
        self.assertFalse(should_record_request_error(PermissionDenied()))

    def test_records_unhandled_exception(self):
        record_request_error(self._request(), ValueError('something broke'))
        error = RequestError.objects.get()
        self.assertEqual(error.exception_type, 'ValueError')
        self.assertEqual(error.view_name, 'user-settings')
        self.assertEqual(error.user, self.user)
        self.assertIn('something broke', error.message)

    @patch('user.models.RequestError.objects.create', side_effect=RuntimeError('db down'))
    def test_record_request_error_fails_open(self, _mock_create):
        record_request_error(self._request(), ValueError('boom'))

    def test_got_request_exception_signal_records(self):
        request = self._request()
        try:
            raise RuntimeError('signal test')
        except RuntimeError:
            got_request_exception.send(sender=None, request=request)
        self.assertEqual(RequestError.objects.count(), 1)
        self.assertEqual(RequestError.objects.get().exception_type, 'RuntimeError')

    def test_dashboard_includes_errors(self):
        record_request_error(self._request(), ValueError('dashboard'))
        context = build_dashboard_context('7d')
        self.assertEqual(context['errors_total'], 1)
        self.assertEqual(len(context['recent_errors']), 1)
        self.assertEqual(context['top_errors'][0]['exception_type'], 'ValueError')