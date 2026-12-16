"""Tests for motion text/rationale versioning."""

from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from district.models import Council, District, Party, Session
from group.models import Group, GroupMember
from motion.models import Motion, MotionTextVersion
from motion.versioning import (
    MotionVersionSaveError,
    save_motion_text_version,
    user_can_add_motion_text_version,
)
from main.richtext import sanitize_richtext_html

User = get_user_model()


class MotionTextVersioningTests(TestCase):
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
        self.motion = Motion.objects.create(
            title='M',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='draft',
        )
        self.client = Client()
        self.client.login(username='editor', password='pass12345')

    def test_save_creates_version_and_updates_motion(self):
        version = save_motion_text_version(
            self.motion,
            self.user,
            '<p>Hello <strong>world</strong></p>',
            '',
        )
        self.assertEqual(version.number, 1)
        self.motion.refresh_from_db()
        self.assertIn('<strong>world</strong>', self.motion.text)
        self.assertEqual(MotionTextVersion.objects.filter(motion=self.motion).count(), 1)

    def test_second_save_appends_version(self):
        save_motion_text_version(self.motion, self.user, '<p>v1</p>', '')
        v2 = save_motion_text_version(self.motion, self.user, '<p>v2</p>', '')
        self.assertEqual(v2.number, 2)
        self.assertEqual(MotionTextVersion.objects.filter(motion=self.motion).count(), 2)

    def test_unchanged_save_adds_no_row(self):
        save_motion_text_version(self.motion, self.user, '<p>same</p>', '')
        result = save_motion_text_version(self.motion, self.user, '<p>same</p>', '')
        self.assertIsNone(result)
        self.assertEqual(MotionTextVersion.objects.filter(motion=self.motion).count(), 1)

    def test_empty_both_raises(self):
        with self.assertRaises(MotionVersionSaveError):
            save_motion_text_version(self.motion, self.user, '<p><br></p>', '')

    def test_sanitize_strips_script(self):
        version = save_motion_text_version(
            self.motion,
            self.user,
            '<p>Ok</p><script>alert(1)</script>',
            '',
        )
        self.assertNotIn('script', version.text.lower())
        cleaned = sanitize_richtext_html(version.text)
        self.assertNotIn('script', cleaned.lower())

    def test_can_add_only_when_draft(self):
        self.assertTrue(user_can_add_motion_text_version(self.user, self.motion))
        self.motion.status = 'submitted'
        self.motion.save()
        self.assertFalse(user_can_add_motion_text_version(self.user, self.motion))

    def test_post_save_version_view(self):
        url = reverse('motion:motion-text-version-save', kwargs={'pk': self.motion.pk})
        response = self.client.post(
            url,
            {'text': '<p>From form</p>', 'rationale': '<p>Because</p>'},
        )
        self.assertRedirects(response, reverse('motion:motion-detail', kwargs={'pk': self.motion.pk}))
        self.motion.refresh_from_db()
        self.assertIn('From form', self.motion.text)

    def test_post_rejected_when_not_draft(self):
        self.motion.status = 'submitted'
        self.motion.save()
        url = reverse('motion:motion-text-version-save', kwargs={'pk': self.motion.pk})
        response = self.client.post(url, {'text': '<p>nope</p>', 'rationale': ''})
        self.assertEqual(response.status_code, 403)

    def test_detail_shows_previous_versions_collapsed(self):
        save_motion_text_version(self.motion, self.user, '<p>first</p>', '')
        save_motion_text_version(self.motion, self.user, '<p>second</p>', '')
        response = self.client.get(reverse('motion:motion-detail', kwargs={'pk': self.motion.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'second')
        self.assertContains(response, 'Frühere Versionen')
        self.assertContains(response, 'Version 1')
        self.assertContains(response, 'accordion-collapse collapse')

    def test_motion_form_has_no_text_fields(self):
        response = self.client.get(reverse('motion:motion-create'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id_text')
        self.assertNotContains(response, 'id_rationale')

    def test_create_motion_without_text(self):
        response = self.client.post(
            reverse('motion:motion-create'),
            {
                'title': 'No text yet',
                'motion_type': 'general',
                'status': 'draft',
                'session': self.session.pk,
                'group': self.group.pk,
                'parties': [],
            },
        )
        self.assertEqual(response.status_code, 302)
        motion = Motion.objects.get(title='No text yet')
        self.assertEqual(motion.text, '')
        self.assertFalse(motion.text_versions.exists())