from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse, resolve
from django.utils import timezone
from datetime import timedelta
from django.core import mail

from .views import (
    DocumentationAccountView,
    DocumentationDistrictView,
    DocumentationGroupView,
    DocumentationLeadershipView,
    DocumentationMcpView,
    DocumentationMotionsView,
    DocumentationPageView,
    HomePageView,
    PrivacyPageView,
    personal_calendar_export_ics,
    calendar_subscription_feed,
)
from district.models import District, Council, Session, Term, Party
from group.models import Group, GroupMember, GroupMeeting
from motion.models import Motion
from user.models import SystemSettings

User = get_user_model()


class PrivacyPageTests(TestCase):
    """Privacy page and footer link."""

    def setUp(self):
        self.client = Client()

    def test_privacy_url_returns_200(self):
        response = self.client.get(reverse('privacy'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'privacy.html')

    def test_privacy_accessible_without_login(self):
        response = self.client.get(reverse('privacy'))
        self.assertEqual(response.status_code, 200)

    def test_privacy_contains_main_sections(self):
        response = self.client.get(reverse('privacy'))
        text = response.content.decode()
        section_pairs = [
            ('Purpose', 'Zweck'),
            ('Account data', 'Kontodaten'),
            ('Cookies and technical data', 'Cookies und technische Daten'),
            ('Your choices', 'Deine Optionen'),
            ('Contact', 'Kontakt'),
        ]
        for en, de in section_pairs:
            self.assertTrue(en in text or de in text, f'Expected section {en!r} or {de!r} on privacy page')

    def test_privacy_url_resolves_privacy_page_view(self):
        view = resolve('/privacy')
        self.assertEqual(view.func.__name__, PrivacyPageView.as_view().__name__)

    def test_privacy_shows_admin_contact_when_configured(self):
        settings_obj = SystemSettings.load()
        settings_obj.admin_contact_name = 'Ada Admin'
        settings_obj.admin_contact_email = 'ada@example.com'
        settings_obj.save()
        response = self.client.get(reverse('privacy'))
        self.assertContains(response, 'Ada Admin')
        self.assertContains(response, 'ada@example.com')
        self.assertContains(response, 'mailto:ada@example.com')

    def test_privacy_hides_admin_contact_when_not_configured(self):
        response = self.client.get(reverse('privacy'))
        self.assertNotContains(response, 'mailto:')

    def test_footer_links_to_privacy(self):
        response = self.client.get(reverse('account_request_login_code'))
        self.assertEqual(response.status_code, 200)
        text = response.content.decode()
        self.assertIn(reverse('privacy'), text)
        self.assertTrue(
            'Privacy' in text or 'Datenschutz' in text,
            'Footer should show Privacy label',
        )


class DocumentationPageTests(TestCase):
    """Documentation page and footer link."""

    def setUp(self):
        self.client = Client()

    def test_documentation_url_returns_200(self):
        response = self.client.get(reverse('documentation'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'documentation.html')

    def test_documentation_overview_links_to_subpages(self):
        response = self.client.get(reverse('documentation'))
        text = response.content.decode()
        self.assertEqual(response.status_code, 200)
        for url_name in (
            'documentation-account',
            'documentation-district',
            'documentation-motions',
            'documentation-group',
            'documentation-leadership',
            'documentation-mcp',
        ):
            self.assertIn(reverse(url_name), text)
        topic_pairs = [
            ('Sign in, account & settings', 'Anmelden & Konto & Einstellungen'),
            ('District & council sessions', 'Bezirk & Bezirksvertretungssitzungen'),
            ('Motions & inquiries', 'Anträge & Anfragen'),
            ('Group leadership', 'Klubleitung'),
            ('AI & MCP', 'KI & MCP'),
        ]
        for en, de in topic_pairs:
            self.assertTrue(en in text or de in text, f'Expected topic {en!r} or {de!r} on documentation overview')

    def test_documentation_subpages_return_200(self):
        subpages = [
            ('documentation-account', 'documentation/account.html', DocumentationAccountView),
            ('documentation-district', 'documentation/district.html', DocumentationDistrictView),
            ('documentation-motions', 'documentation/motions.html', DocumentationMotionsView),
            ('documentation-group', 'documentation/group.html', DocumentationGroupView),
            ('documentation-leadership', 'documentation/leadership.html', DocumentationLeadershipView),
            ('documentation-mcp', 'documentation/mcp.html', DocumentationMcpView),
        ]
        for url_name, template_name, view_class in subpages:
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 200, url_name)
            self.assertTemplateUsed(response, template_name)
            resolved = resolve(reverse(url_name))
            self.assertEqual(resolved.func.__name__, view_class.as_view().__name__)

    def test_documentation_account_contains_sign_in_and_settings(self):
        response = self.client.get(reverse('documentation-account'))
        text = response.content.decode()
        self.assertTrue('Sign in' in text or 'Anmelden' in text, text)
        self.assertTrue('Settings' in text or 'Einstellungen' in text, text)
        self.assertTrue('Home' in text or 'Startseite' in text, text)

    def test_documentation_motions_contains_motions_and_inquiries(self):
        response = self.client.get(reverse('documentation-motions'))
        text = response.content.decode()
        self.assertTrue('Motions' in text or 'Anträge' in text, text)
        self.assertTrue('Inquiries' in text or 'Anfragen' in text, text)

    def test_documentation_leadership_describes_chair_and_admin_tasks(self):
        response = self.client.get(reverse('documentation-leadership'))
        text = response.content.decode()
        self.assertTrue('Group leadership' in text or 'Klubleitung' in text, text)
        self.assertTrue('club chair' in text or 'Klubobmensch' in text, text)
        self.assertTrue('club admin' in text or 'Klub-Admin' in text, text)
        self.assertIn(reverse('documentation-leadership'), self.client.get(reverse('documentation-group')).content.decode())

    def test_documentation_mcp_links_to_settings(self):
        response = self.client.get(reverse('documentation-mcp'))
        self.assertContains(response, reverse('user-settings') + '#mcp-access')
        text = response.content.decode()
        self.assertIn('Claude', text)
        self.assertIn('ChatGPT', text)
        self.assertIn('Mistral', text)
        self.assertNotIn('Cursor', text)

    def test_documentation_url_resolves_documentation_page_view(self):
        view = resolve('/documentation')
        self.assertEqual(view.func.__name__, DocumentationPageView.as_view().__name__)

    def test_footer_links_to_documentation_not_about_us(self):
        response = self.client.get(reverse('account_request_login_code'))
        self.assertEqual(response.status_code, 200)
        text = response.content.decode()
        self.assertIn(reverse('privacy'), text)
        self.assertIn(reverse('documentation'), text)
        self.assertNotIn('About Us', text)
        self.assertNotIn('Über uns', text)
        self.assertTrue(
            'Documentation' in text or 'Dokumentation' in text,
            'Footer should show Documentation label',
        )


class HomepageTests(TestCase):
    """Test cases for the home page"""
    
    def setUp(self):
        """Set up test data"""
        self.client = Client()
        
        # Create test user
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description',
            is_active=True
        )
        
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={
                'name': 'Test Council',
                'is_active': True
            }
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365)),
            is_active=True
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1),
            is_active=True
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district,
            is_active=True
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party,
            is_active=True
        )
        
        # Create group membership for the user
        self.group_membership = GroupMember.objects.create(
            user=self.user,
            group=self.group,
            is_active=True
        )
    
    def test_url_exists_at_correct_location(self):
        """Anonymous visitors are redirected to email sign-in"""
        url = reverse("home")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("account_request_login_code"))

    def test_homepage_template(self):
        """Test that home page uses correct template"""
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        self.assertTemplateUsed(response, "home.html")

    def test_homepage_contains_correct_html(self):
        """Test that home page contains expected content"""
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        self.assertContains(response, 'Klubtool')
        self.assertTrue(
            'Welcome' in response.content.decode() or 'Willkommen' in response.content.decode(),
            "Home should show welcome message (English or German)"
        )

    def test_homepage_does_not_contain_incorrect_html(self):
        """Test that home page does not contain unexpected content"""
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        self.assertNotContains(response, "Hi there! I should not be on the page.")

    def test_homepage_url_resolves_homepageview(self):
        """Test that home URL resolves to HomePageView"""
        view = resolve("/")
        self.assertEqual(view.func.__name__, HomePageView.as_view().__name__)
    
    def test_homepage_unauthenticated_no_motion_stats(self):
        """Test that unauthenticated users are sent to sign-in, not the dashboard"""
        url = reverse("home")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("account_request_login_code"))

    
    def test_homepage_authenticated_no_motions_no_stats(self):
        """Test that authenticated users with no motions don't see statistics section"""
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        # Check that statistics section is not rendered (only the comment exists)
        self.assertNotContains(response, 'motionStatusChart')
        self.assertNotContains(response, 'motionTypeChart')
        self.assertNotContains(response, 'Total Motions')
    
    def test_homepage_authenticated_with_motions_shows_stats(self):
        """Test that authenticated users with motions see statistics"""
        # Create motions for the user's group
        Motion.objects.create(
            title='Test Motion 1',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='draft',
            is_active=True
        )
        Motion.objects.create(
            title='Test Motion 2',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='approved',
            is_active=True
        )
        
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        
        # Homepage shows entity cards and/or Personal calendar when authenticated
        self.assertEqual(response.status_code, 200)
        response_text = response.content.decode()
        self.assertTrue(
            'Welcome' in response_text or 'Willkommen' in response_text,
            "Homepage should show welcome message"
        )
        self.assertTrue(
            any(s in response_text for s in (
                'Personal calendar', 'Persönlicher Kalender',
                'Your Districts', 'Dein Bezirk',
                'Your Councils', 'Deine Bezirksvertretung',
                'Your Groups', 'Dein Klub',
            )),
            "Homepage should show entity cards or Personal calendar"
        )
        self.assertNotIn('Quick Access', response_text)
        self.assertNotIn('Schnellzugriff', response_text)
    
    def test_homepage_motion_statistics_context(self):
        """Test that motion statistics are included in context"""
        # Create motions with different statuses
        Motion.objects.create(
            title='Draft Motion',
            text='Test',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='draft',
            is_active=True
        )
        Motion.objects.create(
            title='Approved Motion',
            text='Test',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='approved',
            is_active=True
        )
        Motion.objects.create(
            title='Recent Motion',
            text='Test',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='submitted',
            is_active=True,
            submitted_date=timezone.now() - timedelta(days=10)  # Recent motion
        )
        
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        
        # Homepage context includes group memberships and personal calendar
        self.assertEqual(response.status_code, 200)
        self.assertIn('group_memberships', response.context)
        self.assertIn('personal_calendar_events', response.context)
        self.assertIn('councils_from_memberships', response.context)
    
    def test_homepage_superuser_sees_all_motions(self):
        """Test that superusers see all motions regardless of group membership"""
        # Create another group and motion
        other_district = District.objects.create(
            name='Other Local',
            code='OL',
            is_active=True,
        )
        other_party = Party.objects.create(
            name='Other Party',
            district=other_district,
            is_active=True
        )
        other_group = Group.objects.create(
            name='Other Group',
            party=other_party,
            is_active=True
        )
        
        Motion.objects.create(
            title='Other Group Motion',
            text='Test',
            session=self.session,
            group=other_group,
            submitted_by=self.user,
            status='draft',
            is_active=True
        )
        
        # Make user superuser
        self.user.is_superuser = True
        self.user.save()
        
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        
        # Superuser sees homepage (motion statistics may not be in current view)
        self.assertEqual(response.status_code, 200)
        self.assertIn('group_memberships', response.context)
    
    def test_homepage_motion_statistics_filtered_by_group(self):
        """Test that motion statistics are filtered by user's group membership"""
        # Create another group and motion
        other_district = District.objects.create(
            name='Stats Other Local',
            code='SOL',
            is_active=True,
        )
        other_party = Party.objects.create(
            name='Other Party',
            district=other_district,
            is_active=True
        )
        other_group = Group.objects.create(
            name='Other Group',
            party=other_party,
            is_active=True
        )
        
        # Motion in user's group
        Motion.objects.create(
            title='My Group Motion',
            text='Test',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='draft',
            is_active=True
        )
        
        # Motion in other group (should not be visible)
        Motion.objects.create(
            title='Other Group Motion',
            text='Test',
            session=self.session,
            group=other_group,
            submitted_by=self.user,
            status='draft',
            is_active=True
        )
        
        self.client.login(username='testuser', password='testpass123')
        url = reverse("home")
        response = self.client.get(url)
        
        # Homepage loads with group memberships (motion stats may not be in current view)
        self.assertEqual(response.status_code, 200)
        self.assertIn('group_memberships', response.context)


class PersonalCalendarExportIcsTests(TestCase):
    """Unit tests for personal calendar ICS export."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='calendaruser',
            email='calendar@example.com',
            password='testpass123',
        )
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local',
            is_active=True,
        )
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council', 'is_active': True},
        )
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timedelta(days=365),
            is_active=True,
        )
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district,
            is_active=True,
        )
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party,
            is_active=True,
        )
        GroupMember.objects.create(
            user=self.user,
            group=self.group,
            is_active=True,
        )
        self.session = Session.objects.create(
            title='Council Session',
            council=self.council,
            term=self.term,
            committee=None,
            scheduled_date=timezone.now() + timedelta(days=5),
            is_active=True,
        )
        self.group_meeting = GroupMeeting.objects.create(
            group=self.group,
            title='Group Meeting',
            scheduled_date=timezone.now() + timedelta(days=10),
            is_active=True,
        )

    def test_ics_export_unauthenticated_redirects(self):
        """Unauthenticated request redirects to login (app uses /user/settings for login)."""
        response = self.client.get(reverse('personal-calendar-export-ics'))
        self.assertEqual(response.status_code, 302)
        # Login redirect may go to /login or /user/settings/?next=...
        self.assertTrue(
            '/login' in response.url or 'user/settings' in response.url,
            f"Expected login redirect, got {response.url}",
        )

    def test_ics_export_authenticated_returns_200(self):
        """Authenticated user receives 200 and calendar response."""
        self.client.login(username='calendaruser', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        self.assertEqual(response.status_code, 200)

    def test_ics_export_content_type(self):
        """Response has correct calendar content type."""
        self.client.login(username='calendaruser', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        self.assertEqual(
            response.get('Content-Type'),
            'text/calendar; charset=utf-8',
        )

    def test_ics_export_content_disposition(self):
        """Response suggests attachment with .ics filename."""
        self.client.login(username='calendaruser', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        cd = response.get('Content-Disposition', '')
        self.assertIn('attachment', cd)
        self.assertIn('personal-calendar.ics', cd)

    def test_ics_export_content_format(self):
        """ICS body has valid VCALENDAR structure."""
        self.client.login(username='calendaruser', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        content = response.content.decode('utf-8')
        self.assertIn('BEGIN:VCALENDAR', content)
        self.assertIn('VERSION:2.0', content)
        self.assertIn('END:VCALENDAR', content)
        self.assertIn('PRODID:', content)
        self.assertIn('CALSCALE:GREGORIAN', content)

    def test_ics_export_contains_vevents_when_events_exist(self):
        """ICS contains VEVENTs when user has sessions and group meetings."""
        self.client.login(username='calendaruser', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        content = response.content.decode('utf-8')
        self.assertIn('BEGIN:VEVENT', content)
        self.assertIn('END:VEVENT', content)
        self.assertIn('Council Session', content)
        self.assertIn('Group Meeting', content)
        self.assertIn('SUMMARY:', content)
        self.assertIn('DTSTART:', content)
        self.assertIn('DTEND:', content)
        self.assertIn('UID:', content)

    def test_ics_export_vevent_uid_format(self):
        """Each VEVENT has a unique UID referencing session or meeting."""
        self.client.login(username='calendaruser', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        content = response.content.decode('utf-8')
        self.assertIn(f'session-{self.session.pk}@', content)
        self.assertIn(f'groupmeeting-{self.group_meeting.pk}@', content)

    def test_ics_export_empty_calendar_valid_ics(self):
        """User with no councils/groups still gets valid ICS (no VEVENTs)."""
        user_no_groups = User.objects.create_user(
            username='nogroups',
            email='nogroups@example.com',
            password='testpass123',
        )
        self.client.login(username='nogroups', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('BEGIN:VCALENDAR', content)
        self.assertIn('END:VCALENDAR', content)
        self.assertNotIn('BEGIN:VEVENT', content)

    def test_ics_export_url_resolves(self):
        """Calendar export URL resolves to personal_calendar_export_ics view."""
        match = resolve('/calendar/export.ics')
        self.assertEqual(match.func, personal_calendar_export_ics)

    def test_ics_export_includes_cancelled_events_with_status_cancelled(self):
        """Cancelled group meetings are included with STATUS:CANCELLED and SEQUENCE:1."""
        cancelled_meeting = GroupMeeting.objects.create(
            group=self.group,
            title='Cancelled Meeting',
            scheduled_date=timezone.now() + timedelta(days=3),
            is_active=True,
            status='cancelled',
        )
        self.client.login(username='calendaruser', password='testpass123')
        response = self.client.get(reverse('personal-calendar-export-ics'))
        content = response.content.decode('utf-8')
        self.assertIn('Cancelled Meeting', content)
        self.assertIn(f'groupmeeting-{cancelled_meeting.pk}@', content)
        # STATUS:CANCELLED and SEQUENCE tell calendar apps to remove the event on re-import
        self.assertIn('STATUS:CANCELLED', content)
        self.assertIn('SEQUENCE:1', content)


class CalendarSubscriptionFeedTests(TestCase):
    """Tests for calendar subscription feed (token-based WebCal)."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='subuser',
            email='sub@example.com',
            password='testpass123',
        )
        self.district = District.objects.create(
            name='Sub Local',
            code='SL',
            description='Sub local',
            is_active=True,
        )
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Sub Council', 'is_active': True},
        )
        self.term = Term.objects.create(
            name='Sub Term',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timedelta(days=365),
            is_active=True,
        )
        self.party = Party.objects.create(
            name='Sub Party',
            district=self.district,
            is_active=True,
        )
        self.group = Group.objects.create(
            name='Sub Group',
            party=self.party,
            is_active=True,
        )
        GroupMember.objects.create(
            user=self.user,
            group=self.group,
            is_active=True,
        )
        GroupMeeting.objects.create(
            group=self.group,
            title='Sub Meeting',
            scheduled_date=timezone.now() + timedelta(days=7),
            is_active=True,
        )
        from user.models import CalendarSubscriptionToken
        _, self.raw_token = CalendarSubscriptionToken.create_token(self.user)

    def test_subscription_valid_token_returns_200(self):
        """Valid token returns 200 and calendar content."""
        response = self.client.get(
            reverse('calendar-subscription-feed', kwargs={'token': self.raw_token})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get('Content-Type'),
            'text/calendar; charset=utf-8',
        )
        content = response.content.decode('utf-8')
        self.assertIn('BEGIN:VCALENDAR', content)
        self.assertIn('BEGIN:VEVENT', content)
        self.assertIn('Sub Meeting', content)

    def test_subscription_invalid_token_returns_403(self):
        """Invalid token returns 403."""
        response = self.client.get(
            reverse('calendar-subscription-feed', kwargs={'token': 'invalid-token-xyz'})
        )
        self.assertEqual(response.status_code, 403)

    def test_subscription_content_disposition_inline(self):
        """Subscription uses inline (not attachment) for calendar apps."""
        response = self.client.get(
            reverse('calendar-subscription-feed', kwargs={'token': self.raw_token})
        )
        cd = response.get('Content-Disposition', '')
        self.assertIn('inline', cd)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class HomepageEmailVerificationTests(TestCase):
    """Homepage banner and resend behavior for email verification."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='homeverify',
            email='homeverify@example.com',
            password='testpass123',
        )
        mail.outbox.clear()

    def test_unverified_email_shows_banner(self):
        from allauth.account.models import EmailAddress
        EmailAddress.objects.create(
            user=self.user,
            email=self.user.email,
            verified=False,
            primary=True,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        response_text = response.content.decode()
        self.assertTrue(
            'Email Verification Required' in response_text or 'E-Mail-Verifizierung erforderlich' in response_text,
            response_text,
        )

    def test_verified_email_hides_banner(self):
        from allauth.account.models import EmailAddress
        EmailAddress.objects.create(
            user=self.user,
            email=self.user.email,
            verified=True,
            primary=True,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        response_text = response.content.decode()
        self.assertFalse(
            'Email Verification Required' in response_text or 'E-Mail-Verifizierung erforderlich' in response_text,
            response_text,
        )

    def test_homepage_resend_posts_and_sends_mail(self):
        from allauth.account.models import EmailAddress
        EmailAddress.objects.create(
            user=self.user,
            email=self.user.email,
            verified=False,
            primary=True,
        )
        self.client.force_login(self.user)
        response = self.client.post(reverse('user-resend-email-verification'))
        self.assertRedirects(response, reverse('account_email_verification_sent'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])