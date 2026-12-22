"""Tests for authenticated attachment downloads and public media lockdown."""

import os
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from district.models import Council, District, Party, Session, Term
from group.models import Group, GroupMember, GroupMeeting, GroupMeetingAttachment
from motion.models import Motion, MotionAttachment

User = get_user_model()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AttachmentDownloadAccessTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.member = User.objects.create_user(
            username='dl_member',
            email='dl_member@example.com',
            password='pass123',
        )
        self.outsider = User.objects.create_user(
            username='dl_outsider',
            email='dl_outsider@example.com',
            password='pass123',
        )
        self.district = District.objects.create(name='DL District', code='DLD', is_active=True)
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'DL Council', 'is_active': True},
        )
        self.party = Party.objects.create(name='DL Party', district=self.district, is_active=True)
        self.group = Group.objects.create(name='DL Group', party=self.party, is_active=True)
        GroupMember.objects.create(user=self.member, group=self.group, is_active=True)
        self.term = Term.objects.create(
            name='DL Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now() + timedelta(days=365)).date(),
        )
        self.session = Session.objects.create(
            title='DL Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=3),
            is_active=True,
        )
        self.motion = Motion.objects.create(
            title='DL Motion',
            text='Body',
            session=self.session,
            group=self.group,
            submitted_by=self.member,
        )
        self.attachment = MotionAttachment.objects.create(
            motion=self.motion,
            file=SimpleUploadedFile('secret.pdf', b'%PDF-1.4 secret', content_type='application/pdf'),
            filename='secret.pdf',
            uploaded_by=self.member,
        )
        self.download_url = reverse(
            'motion:motion-attachment-download',
            kwargs={'motion_pk': self.motion.pk, 'pk': self.attachment.pk},
        )

    def test_anonymous_user_redirected_to_login(self):
        response = self.client.get(self.download_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/user/', response.url)

    def test_outsider_gets_forbidden(self):
        self.client.force_login(self.outsider)
        response = self.client.get(self.download_url)
        self.assertEqual(response.status_code, 403)

    def test_member_can_download_file(self):
        self.client.force_login(self.member)
        response = self.client.get(self.download_url)
        self.assertEqual(response.status_code, 200)
        content = b''.join(response.streaming_content)
        self.assertIn(b'%PDF', content)

    def test_legacy_media_url_is_not_served(self):
        self.client.force_login(self.member)
        response = self.client.get(self.attachment.file.url)
        self.assertEqual(response.status_code, 404)


@override_settings(DEBUG=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PublicMediaServingTests(TestCase):
    def test_private_attachment_prefix_not_served(self):
        response = self.client.get('/media/motion_attachments/2026/01/01/leaked.pdf')
        self.assertEqual(response.status_code, 404)


class MediaLockdownConfigTests(SimpleTestCase):
    def test_nginx_exposes_only_party_logos_under_media(self):
        conf_path = Path(__file__).resolve().parents[2] / 'nginx' / 'nginx.conf'
        if not conf_path.is_file():
            self.skipTest('nginx.conf is only available when the repository root is mounted.')
        text = conf_path.read_text(encoding='utf-8')
        self.assertIn('location /media/party_logos/', text)
        self.assertNotIn('location /media/ {', text)

    def test_debug_urls_mount_party_logos_not_full_media_root(self):
        urls_path = Path(__file__).resolve().parent / 'urls.py'
        text = urls_path.read_text(encoding='utf-8')
        self.assertIn("'party_logos/'", text)
        self.assertNotIn('document_root=settings.MEDIA_ROOT)', text)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class GroupMeetingAttachmentDownloadTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.manager = User.objects.create_user(
            username='gm_dl_mgr',
            email='gm_dl_mgr@example.com',
            password='pass123',
        )
        self.outsider = User.objects.create_user(
            username='gm_dl_out',
            email='gm_dl_out@example.com',
            password='pass123',
        )
        from user.models import Role

        district = District.objects.create(name='GM DL', code='GMD', is_active=True)
        party = Party.objects.create(name='GM Party', district=district)
        group = Group.objects.create(name='GM Group', party=party)
        leader_role = Role.objects.get_or_create(name='Leader', defaults={'is_active': True})[0]
        gm = GroupMember.objects.create(user=self.manager, group=group, is_active=True)
        gm.roles.add(leader_role)
        meeting = GroupMeeting.objects.create(
            group=group,
            title='GM DL Meeting',
            scheduled_date=timezone.now() + timedelta(days=1),
            created_by=self.manager,
        )
        self.attachment = GroupMeetingAttachment.objects.create(
            meeting=meeting,
            file=SimpleUploadedFile('gm.pdf', b'%PDF-1.4 gm', content_type='application/pdf'),
            filename='gm.pdf',
            uploaded_by=self.manager,
        )
        self.download_url = reverse(
            'group:meeting-attachment-download',
            kwargs={'meeting_pk': meeting.pk, 'pk': self.attachment.pk},
        )

    def test_manager_can_download(self):
        self.client.force_login(self.manager)
        response = self.client.get(self.download_url)
        self.assertEqual(response.status_code, 200)

    def test_outsider_forbidden(self):
        self.client.force_login(self.outsider)
        response = self.client.get(self.download_url)
        self.assertEqual(response.status_code, 403)