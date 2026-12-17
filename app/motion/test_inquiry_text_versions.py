"""Tests for inquiry text versioning."""

from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from district.models import Council, District, Party, Session
from group.models import Group, GroupMember
from motion.models import Inquiry, InquiryTextVersion
from motion.versioning import (
    InquiryVersionSaveError,
    save_inquiry_text_version,
    user_can_add_inquiry_text_version,
)
from main.richtext import sanitize_richtext_html

User = get_user_model()


class InquiryTextVersioningTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='editor', password='pass12345')
        self.district = District.objects.create(name='D', code='D1', is_active=True)
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'C', 'is_active': True},
        )
        self.party = Party.objects.create(
            name='P', district=self.district, color='#00aa00', is_active=True
        )
        self.session = Session.objects.create(
            title='S',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=3),
            is_active=True,
        )
        self.group = Group.objects.create(name='G', party=self.party, is_active=True)
        GroupMember.objects.create(user=self.user, group=self.group, is_active=True)
        self.inquiry = Inquiry.objects.create(
            title='Q',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='draft',
        )
        self.client = Client()
        self.client.login(username='editor', password='pass12345')

    def test_save_creates_version_and_updates_inquiry(self):
        version = save_inquiry_text_version(
            self.inquiry,
            self.user,
            '<p>Hello <strong>world</strong></p>',
        )
        self.assertEqual(version.number, 1)
        self.inquiry.refresh_from_db()
        self.assertIn('<strong>world</strong>', self.inquiry.text)
        self.assertEqual(InquiryTextVersion.objects.filter(inquiry=self.inquiry).count(), 1)

    def test_second_save_appends_version(self):
        save_inquiry_text_version(self.inquiry, self.user, '<p>v1</p>')
        v2 = save_inquiry_text_version(self.inquiry, self.user, '<p>v2</p>')
        self.assertEqual(v2.number, 2)
        self.assertEqual(InquiryTextVersion.objects.filter(inquiry=self.inquiry).count(), 2)

    def test_unchanged_save_adds_no_row(self):
        save_inquiry_text_version(self.inquiry, self.user, '<p>same</p>')
        result = save_inquiry_text_version(self.inquiry, self.user, '<p>same</p>')
        self.assertIsNone(result)
        self.assertEqual(InquiryTextVersion.objects.filter(inquiry=self.inquiry).count(), 1)

    def test_empty_raises(self):
        with self.assertRaises(InquiryVersionSaveError):
            save_inquiry_text_version(self.inquiry, self.user, '<p><br></p>')

    def test_sanitize_strips_script(self):
        version = save_inquiry_text_version(
            self.inquiry,
            self.user,
            '<p>Ok</p><script>alert(1)</script>',
        )
        self.assertNotIn('script', version.text.lower())
        cleaned = sanitize_richtext_html(version.text)
        self.assertNotIn('script', cleaned.lower())

    def test_can_add_only_when_draft(self):
        self.assertTrue(user_can_add_inquiry_text_version(self.user, self.inquiry))
        self.inquiry.status = 'submitted'
        self.inquiry.save()
        self.assertFalse(user_can_add_inquiry_text_version(self.user, self.inquiry))

    def test_post_save_version_view(self):
        url = reverse('inquiry:inquiry-text-version-save', kwargs={'pk': self.inquiry.pk})
        response = self.client.post(url, {'text': '<p>From form</p>'})
        self.assertRedirects(
            response,
            reverse('inquiry:inquiry-detail', kwargs={'pk': self.inquiry.pk}),
        )
        self.inquiry.refresh_from_db()
        self.assertIn('From form', self.inquiry.text)

    def test_post_rejected_when_not_draft(self):
        self.inquiry.status = 'submitted'
        self.inquiry.save()
        url = reverse('inquiry:inquiry-text-version-save', kwargs={'pk': self.inquiry.pk})
        response = self.client.post(url, {'text': '<p>nope</p>'})
        self.assertEqual(response.status_code, 403)

    def test_detail_shows_previous_versions_collapsed(self):
        save_inquiry_text_version(self.inquiry, self.user, '<p>first</p>')
        save_inquiry_text_version(self.inquiry, self.user, '<p>second</p>')
        response = self.client.get(reverse('inquiry:inquiry-detail', kwargs={'pk': self.inquiry.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'second')
        self.assertContains(response, 'Frühere Versionen')
        self.assertContains(response, 'Version 1')
        self.assertContains(response, 'accordion-collapse collapse')

    def test_inquiry_form_has_no_text_field(self):
        response = self.client.get(reverse('inquiry:inquiry-create'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id_text')

    def test_create_inquiry_without_text(self):
        response = self.client.post(
            reverse('inquiry:inquiry-create'),
            {
                'title': 'No text yet',
                'status': 'draft',
                'session': self.session.pk,
                'group': self.group.pk,
                'parties': [],
            },
        )
        self.assertEqual(response.status_code, 302)
        inquiry = Inquiry.objects.get(title='No text yet')
        self.assertEqual(inquiry.text, '')
        self.assertFalse(inquiry.text_versions.exists())