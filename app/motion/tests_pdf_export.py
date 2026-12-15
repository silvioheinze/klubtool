from datetime import timedelta

from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase
from django.utils import timezone

from district.models import Council, District, Party, Session, Term
from group.models import Group, GroupMember
from motion.models import Inquiry, Motion
from motion.pdf_export import use_gruene_ci_for_parties
from motion.views import InquiryExportPDFView, MotionExportPDFView

User = get_user_model()


class PartyGrueneFlagTests(TestCase):
    def test_is_gruene_matches_name_and_short_name(self):
        district = District.objects.create(name='D', code='D')
        gruene = Party.objects.create(name='Die Grünen', short_name='GRÜNE', district=district)
        grune_ascii = Party.objects.create(name='GRUNE Wien', district=district)
        other = Party.objects.create(name='Sozialdemokratische Partei', short_name='SPÖ', district=district)
        self.assertTrue(gruene.is_gruene)
        self.assertTrue(grune_ascii.is_gruene)
        self.assertFalse(other.is_gruene)


class MotionInquiryPdfExportLayoutTests(TestCase):
    """HTML layout for motion/inquiry PDF exports (green CI vs neutral)."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_superuser(
            username='pdfadmin',
            email='pdf@example.com',
            password='adminpass123',
        )
        cls.district = District.objects.create(name='Wien', code='W')
        cls.council, _ = Council.objects.get_or_create(
            district=cls.district,
            defaults={'name': 'Bezirk'},
        )
        cls.term = Term.objects.create(
            name='Term',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timedelta(days=365),
            is_active=True,
        )
        cls.session = Session.objects.create(
            title='BV Sitzung',
            council=cls.council,
            term=cls.term,
            scheduled_date=timezone.now() + timedelta(days=1),
        )
        cls.gruene = Party.objects.create(
            name='Die Grünen',
            short_name='GRÜNE',
            district=cls.district,
        )
        cls.other = Party.objects.create(
            name='Andere Partei',
            short_name='AP',
            district=cls.district,
        )
        cls.gruene_group = Group.objects.create(name='Grüne Gruppe', party=cls.gruene)
        cls.other_group = Group.objects.create(name='Andere Gruppe', party=cls.other)
        GroupMember.objects.create(user=cls.user, group=cls.gruene_group)

    def _motion_html(self, motion):
        request = RequestFactory().get('/')
        request.user = self.user
        view = MotionExportPDFView()
        view.setup(request, pk=motion.pk)
        view.object = motion
        context = view.get_context_data()
        html = render_to_string(view.template_name, context)
        return html, context

    def _inquiry_html(self, inquiry):
        request = RequestFactory().get('/')
        request.user = self.user
        view = InquiryExportPDFView()
        view.setup(request, pk=inquiry.pk)
        view.object = inquiry
        context = view.get_context_data()
        html = render_to_string(view.template_name, context)
        return html, context

    def _create_motion(self, parties=None):
        motion = Motion.objects.create(
            title='Grüner Antrag',
            text='Antragstext',
            session=self.session,
            group=self.gruene_group,
            submitted_by=self.user,
        )
        if parties:
            motion.parties.set(parties)
        return motion

    def _create_inquiry(self, parties=None):
        inquiry = Inquiry.objects.create(
            title='Grüne Anfrage',
            text='Anfragetext',
            session=self.session,
            group=self.gruene_group,
            submitted_by=self.user,
        )
        if parties:
            inquiry.parties.set(parties)
        return inquiry

    def test_use_gruene_ci_helper(self):
        self.assertFalse(use_gruene_ci_for_parties([]))
        self.assertTrue(use_gruene_ci_for_parties([self.gruene]))
        self.assertFalse(use_gruene_ci_for_parties([self.other]))
        self.assertFalse(use_gruene_ci_for_parties([self.gruene, self.other]))

    def test_motion_gruene_only_uses_ci_layout(self):
        motion = self._create_motion([self.gruene])
        html, context = self._motion_html(motion)
        self.assertTrue(context['use_gruene_ci'])
        self.assertIn('gruene-ci', html)
        self.assertIn('stoerer', html)
        self.assertIn('gruene-top-bar', html)
        self.assertNotIn('text-align: center; white-space: nowrap', html)

    def test_motion_mixed_parties_neutral_layout(self):
        motion = self._create_motion([self.gruene, self.other])
        html, context = self._motion_html(motion)
        self.assertFalse(context['use_gruene_ci'])
        self.assertNotIn('gruene-ci', html)
        self.assertIn('text-align: center; white-space: nowrap', html)

    def test_motion_no_parties_neutral_layout(self):
        motion = self._create_motion()
        html, context = self._motion_html(motion)
        self.assertFalse(context['use_gruene_ci'])
        self.assertNotIn('gruene-ci', html)

    def test_motion_non_gruene_party_neutral_layout(self):
        motion = self._create_motion([self.other])
        html, context = self._motion_html(motion)
        self.assertFalse(context['use_gruene_ci'])
        self.assertNotIn('gruene-ci', html)

    def test_inquiry_gruene_only_uses_ci_layout(self):
        inquiry = self._create_inquiry([self.gruene])
        html, context = self._inquiry_html(inquiry)
        self.assertTrue(context['use_gruene_ci'])
        self.assertIn('gruene-ci', html)
        self.assertIn('stoerer', html)
        self.assertIn('Anfrage', html)
        self.assertNotIn('text-align: center; white-space: nowrap', html)

    def test_inquiry_mixed_parties_neutral_layout(self):
        inquiry = self._create_inquiry([self.gruene, self.other])
        html, context = self._inquiry_html(inquiry)
        self.assertFalse(context['use_gruene_ci'])
        self.assertNotIn('gruene-ci', html)
        self.assertIn('text-align: center; white-space: nowrap', html)

    def test_inquiry_no_parties_neutral_layout(self):
        inquiry = self._create_inquiry()
        html, context = self._inquiry_html(inquiry)
        self.assertFalse(context['use_gruene_ci'])
        self.assertNotIn('gruene-ci', html)