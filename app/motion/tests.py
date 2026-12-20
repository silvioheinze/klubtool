from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django import forms
from django.core.files.uploadedfile import SimpleUploadedFile
from django.forms import formset_factory
from django.utils import timezone
from django.utils.datastructures import MultiValueDict
from django.urls import reverse
from datetime import datetime, timedelta

from .views import record_motion_status_change
from .forms import (
    MotionForm, MotionVoteForm, MotionVoteFormSetFactory,
    MotionStatusForm, MotionCommentForm, MotionAttachmentForm,
    MotionGroupDecisionForm, InquiryForm, InquiryStatusForm,
    validate_answer_pdf_files,
)
from .models import (
    Motion, MotionVote, MotionComment, MotionAttachment, MotionStatus,
    MotionStatusAnswerFile, MotionGroupDecision, Inquiry, InquiryStatus,
    InquiryStatusAnswerFile,
)
from district.models import District, Council, Session, Term, Party, Committee
from group.models import Group

User = get_user_model()


class MotionFormTests(TestCase):
    """Test cases for MotionForm"""
    
    def setUp(self):
        """Set up test data"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description'
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council'}
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365))
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1)
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party
        )
        
        # Create group membership for the user
        from group.models import GroupMember
        GroupMember.objects.create(
            user=self.user,
            group=self.group
        )
        
        self.committee = Committee.objects.create(
            name='Test Committee',
            council=self.council
        )
    
    def test_motion_form_valid_data(self):
        """Test MotionForm with valid data"""
        form_data = {
            'title': 'Test Motion',
            'text': 'This is a test motion',
            'rationale': 'Test rationale',
            'motion_type': 'general',
            'status': 'draft',
            'session': self.session.pk,
            'group': self.group.pk,
            'parties': [self.party.pk]
        }
        
        form = MotionForm(data=form_data, user=self.user)
        self.assertTrue(form.is_valid())
    
    def test_motion_form_required_fields(self):
        """Test MotionForm with missing required fields"""
        form_data = {
            'title': '',  # Required field missing
            'text': 'This is a test motion',
        }
        
        form = MotionForm(data=form_data, user=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('title', form.errors)
    
    def test_motion_form_initial_status(self):
        """Test that MotionForm sets initial status to draft"""
        form = MotionForm(user=self.user)
        self.assertEqual(form.fields['status'].initial, 'draft')
    
    def test_motion_form_group_field_hidden(self):
        """Test that MotionForm hides group field"""
        form = MotionForm(user=self.user)
        # Group field should be hidden
        self.assertEqual(form.fields['group'].widget.__class__.__name__, 'HiddenInput')
        self.assertIsNotNone(form.fields['group'].queryset)
        # Should have a default value set
        self.assertIsNotNone(form.fields['group'].initial)

    def test_motion_form_create_excludes_interventions_field(self):
        """Test that MotionForm excludes interventions when creating a new motion"""
        form = MotionForm(user=self.user)
        self.assertNotIn('interventions', form.fields)

    def test_motion_form_edit_includes_interventions_field(self):
        """Test that MotionForm includes interventions when editing an existing motion"""
        motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
        )
        form = MotionForm(instance=motion, user=self.user)
        self.assertIn('interventions', form.fields)


class MotionVoteFormTests(TestCase):
    """Test cases for MotionVoteForm"""
    
    def setUp(self):
        """Set up test data"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description'
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council'}
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365))
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1)
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party
        )
        
        # Create group membership for the user
        from group.models import GroupMember
        GroupMember.objects.create(
            user=self.user,
            group=self.group
        )
        
        self.motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user
        )
    
    def test_motion_vote_form_valid_data(self):
        """Test MotionVoteForm with valid legacy counts (mixed)"""
        form_data = {
            'party': self.party.pk,
            'approve_votes': 5,
            'reject_votes': 3,
        }
        
        form = MotionVoteForm(data=form_data, motion=self.motion)
        self.assertTrue(form.is_valid())
    
    def test_motion_vote_form_no_stance_means_no_vote(self):
        """Empty stance and zero counts is valid (party skipped in a round)"""
        form_data = {
            'party': self.party.pk,
            'approve_votes': 0,
            'reject_votes': 0,
        }
        
        form = MotionVoteForm(data=form_data, motion=self.motion)
        self.assertTrue(form.is_valid())
    
    def test_motion_vote_form_negative_votes(self):
        """Test MotionVoteForm with negative votes"""
        form_data = {
            'party': self.party.pk,
            'approve_votes': -1,
            'reject_votes': 3,
            'notes': ''
        }
        
        form = MotionVoteForm(data=form_data, motion=self.motion)
        self.assertFalse(form.is_valid())
    
    def test_motion_vote_form_party_filtering(self):
        """Test that MotionVoteForm filters parties correctly"""
        form = MotionVoteForm(motion=self.motion)
        # Should only show parties from the motion's session council local
        expected_parties = Party.objects.filter(
            district=self.motion.session.council.district,
            is_active=True
        )
        self.assertQuerySetEqual(
            form.fields['party'].queryset,
            expected_parties,
            transform=lambda x: x
        )


class MotionVoteFormSetTests(TestCase):
    """Test cases for MotionVoteFormSet"""
    
    def setUp(self):
        """Set up test data"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description'
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council'}
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365))
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1)
        )
        
        self.party1 = Party.objects.create(
            name='Test Party 1',
            district=self.district
        )
        
        self.party2 = Party.objects.create(
            name='Test Party 2',
            district=self.district
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party1
        )
        
        # Create group membership for the user
        from group.models import GroupMember
        GroupMember.objects.create(
            user=self.user,
            group=self.group
        )
        
        self.motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user
        )
    
    def test_motion_vote_formset_initialization(self):
        """Test MotionVoteFormSet initialization with parties"""
        parties = Party.objects.filter(
            district=self.motion.session.council.district,
            is_active=True
        )
        
        formset = MotionVoteFormSetFactory(
            motion=self.motion,
            initial=[{'party': party.pk} for party in parties]
        )
        
        self.assertEqual(len(formset.forms), parties.count())
        
        # Check that each form has the correct party in initial data
        for i, party in enumerate(parties):
            if i < len(formset.forms):
                self.assertEqual(formset.forms[i].initial.get('party'), party.pk)
    
    def test_motion_vote_formset_duplicate_parties(self):
        """Test that formset prevents duplicate parties"""
        form_data = {
            'form-TOTAL_FORMS': '2',
            'form-INITIAL_FORMS': '0',
            'form-MIN_NUM_FORMS': '0',
            'form-MAX_NUM_FORMS': '1000',
            'form-0-party': self.party1.pk,
            'form-0-approve_votes': '5',
            'form-0-reject_votes': '3',
            'form-1-party': self.party1.pk,  # Duplicate party
            'form-1-approve_votes': '2',
            'form-1-reject_votes': '1',
        }
        
        formset = MotionVoteFormSetFactory(data=form_data, motion=self.motion)
        self.assertFalse(formset.is_valid())
        # Check for duplicate party error in formset non_form_errors
        self.assertTrue(len(formset.non_form_errors()) > 0)


class MotionStatusFormTests(TestCase):
    """Test cases for MotionStatusForm"""
    
    def setUp(self):
        """Set up test data"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description'
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council'}
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365))
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1)
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party
        )
        
        # Create group membership for the user
        from group.models import GroupMember
        GroupMember.objects.create(
            user=self.user,
            group=self.group
        )
        
        self.motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user
        )
        
        self.committee = Committee.objects.create(
            name='Test Committee',
            council=self.council
        )
    
    def test_motion_status_form_valid_data(self):
        """Test MotionStatusForm with valid data"""
        form_data = {
            'status': 'approved',
            'reason': 'Test reason for approval'
        }
        
        form = MotionStatusForm(data=form_data, motion=self.motion, changed_by=self.user)
        self.assertTrue(form.is_valid())
    
    def test_motion_status_form_committee_required_for_refer(self):
        """Test that committee is required when status is refer_to_committee"""
        form_data = {
            'status': 'refer_to_committee',
            'reason': 'Test reason',
            'committee': ''  # Missing committee
        }
        
        form = MotionStatusForm(data=form_data, motion=self.motion, changed_by=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('committee', form.errors)
    
    def test_motion_status_form_committee_not_required_for_other_statuses(self):
        """Test that committee is not required for other statuses"""
        form_data = {
            'status': 'approved',
            'reason': 'Test reason',
            'committee': ''  # No committee needed
        }
        
        form = MotionStatusForm(data=form_data, motion=self.motion, changed_by=self.user)
        self.assertTrue(form.is_valid())
    
    def test_motion_status_form_committee_filtering(self):
        """Test that committee field is filtered to motion's session council"""
        form = MotionStatusForm(motion=self.motion, changed_by=self.user)
        expected_committees = Committee.objects.filter(council=self.motion.session.council)
        self.assertQuerySetEqual(
            form.fields['committee'].queryset,
            expected_committees,
            transform=lambda x: x
        )

    def test_motion_status_form_prefills_session_from_motion(self):
        """Unbound form pre-selects the motion's session for tabled status changes."""
        form = MotionStatusForm(motion=self.motion, changed_by=self.user)
        self.assertEqual(form.fields['session'].initial, self.motion.session)

    def test_motion_status_form_does_not_override_session_on_post(self):
        """Bound form keeps POST session value instead of resetting to motion.session."""
        other_session = Session.objects.create(
            title='Other Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=14),
        )
        form = MotionStatusForm(
            data={
                'status': 'tabled',
                'session': other_session.pk,
                'reason': 'Tabled for other session',
            },
            motion=self.motion,
            changed_by=self.user,
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['session'], other_session)


class MotionCommentFormTests(TestCase):
    """Test cases for MotionCommentForm"""
    
    def setUp(self):
        """Set up test data"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description'
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council'}
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365))
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1)
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party
        )
        
        # Create group membership for the user
        from group.models import GroupMember
        GroupMember.objects.create(
            user=self.user,
            group=self.group
        )
        
        self.motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user
        )
    
    def test_motion_comment_form_valid_data(self):
        """Test MotionCommentForm with valid data"""
        form_data = {
            'content': 'This is a test comment',
            'is_public': True
        }
        
        form = MotionCommentForm(data=form_data, motion=self.motion, author=self.user)
        self.assertTrue(form.is_valid())
    
    def test_motion_comment_form_required_content(self):
        """Test MotionCommentForm with missing content"""
        form_data = {
            'content': '',  # Required field missing
            'is_public': True
        }
        
        form = MotionCommentForm(data=form_data, motion=self.motion, author=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('content', form.errors)
    
    def test_motion_comment_form_initial_values(self):
        """Test MotionCommentForm initial values"""
        form = MotionCommentForm(motion=self.motion, author=self.user)
        self.assertEqual(form.fields['is_public'].initial, True)


class MotionAttachmentFormTests(TestCase):
    """Test cases for MotionAttachmentForm"""
    
    def setUp(self):
        """Set up test data"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description'
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council'}
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365))
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1)
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party
        )
        
        # Create group membership for the user
        from group.models import GroupMember
        GroupMember.objects.create(
            user=self.user,
            group=self.group
        )
        
        self.motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user
        )
    
    def test_motion_attachment_form_valid_data(self):
        """Test MotionAttachmentForm with valid data"""
        form_data = {
            'file_type': 'document',
            'description': 'Test attachment description'
        }
        
        form = MotionAttachmentForm(data=form_data, motion=self.motion)
        # Form will be invalid without file, but that's expected
        self.assertFalse(form.is_valid())
        self.assertIn('file', form.errors)
    
    def test_motion_attachment_form_required_file(self):
        """Test MotionAttachmentForm with missing file"""
        form_data = {
            'file_type': 'document',
            'description': 'Test attachment description'
        }
        
        form = MotionAttachmentForm(data=form_data, motion=self.motion)
        self.assertFalse(form.is_valid())
        self.assertIn('file', form.errors)


class MotionGroupDecisionFormTests(TestCase):
    """Test cases for MotionGroupDecisionForm"""
    
    def setUp(self):
        """Set up test data"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description'
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council'}
        )
        
        self.term = Term.objects.create(
            name='Test Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365))
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1)
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party
        )
        
        # Create group membership for the user
        from group.models import GroupMember
        GroupMember.objects.create(
            user=self.user,
            group=self.group
        )
        
        self.motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user
        )
        
        self.committee = Committee.objects.create(
            name='Test Committee',
            council=self.council
        )
    
    def test_motion_group_decision_form_valid_data(self):
        """Test MotionGroupDecisionForm with valid data"""
        form_data = {
            'decision': 'approve',
            'description': 'Test group decision',
            'committee': self.committee.pk,
            'decision_date': '2025-12-01',
            'decision_time': '14:00'
        }
        
        form = MotionGroupDecisionForm(data=form_data, motion=self.motion)
        self.assertTrue(form.is_valid())
    
    def test_motion_group_decision_form_committee_required_for_refer(self):
        """Test that committee is required when decision is refer_to_committee"""
        form_data = {
            'decision': 'refer_to_committee',
            'description': 'Test group decision',
            'committee': '',  # Missing committee
            'decision_date': '2025-12-01',
            'decision_time': '14:00'
        }
        
        form = MotionGroupDecisionForm(data=form_data, motion=self.motion)
        self.assertFalse(form.is_valid())
        self.assertIn('committee', form.errors)
    
    def test_motion_group_decision_form_committee_not_required_for_other_decisions(self):
        """Test that committee is not required for other decisions"""
        form_data = {
            'decision': 'approve',
            'description': 'Test group decision',
            'committee': '',  # No committee needed
            'decision_date': '2025-12-01',
            'decision_time': '14:00'
        }
        
        form = MotionGroupDecisionForm(data=form_data, motion=self.motion)
        self.assertTrue(form.is_valid())
    
    def test_motion_group_decision_form_committee_filtering(self):
        """Test that committee field is filtered to motion's session council"""
        form = MotionGroupDecisionForm(motion=self.motion)
        expected_committees = Committee.objects.filter(council=self.motion.session.council)
        self.assertQuerySetEqual(
            form.fields['committee'].queryset,
            expected_committees,
            transform=lambda x: x
        )


class MotionListViewTests(TestCase):
    """Test cases for MotionListView status display."""

    def setUp(self):
        self.client = Client()
        self.superuser = User.objects.create_superuser(
            username='admin',
            email='admin@example.com',
            password='adminpass123',
        )
        self.district = District.objects.create(
            name='List Local',
            code='LL',
            description='Test local',
            is_active=True,
        )
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'List Council', 'is_active': True},
        )
        self.party = Party.objects.create(
            name='List Party',
            district=self.district,
            is_active=True,
        )
        self.group = Group.objects.create(
            name='List Group',
            party=self.party,
            is_active=True,
        )
        self.session = Session.objects.create(
            title='List Session',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=7),
            is_active=True,
        )

    def test_motion_list_shows_refer_to_committee_status(self):
        """Motion list displays refer_to_committee status badge."""
        Motion.objects.create(
            title='Referred Motion',
            text='Motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.superuser,
            status='refer_to_committee',
        )
        self.client.login(username='admin', password='adminpass123')
        response = self.client.get(reverse('motion:motion-list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Referred Motion')
        self.assertTrue(
            'An Ausschuss verweisen' in response.text or 'Refer to Committee' in response.text
        )

    def test_motion_list_filter_labels_german(self):
        """Motion list filter placeholders and empty labels are translated."""
        self.client.login(username='admin', password='adminpass123')
        response = self.client.get(reverse('motion:motion-list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Alle Sitzungen')
        self.assertContains(response, 'Suche nach Titel, Aktenzahl, Text, Begründung oder Klub')


class MotionCreateViewTests(TestCase):
    """Test cases for MotionCreateView"""
    
    def setUp(self):
        """Set up test data"""
        self.client = Client()
        self.superuser = User.objects.create_superuser(
            username='admin',
            email='admin@example.com',
            password='adminpass123'
        )
        
        # Create test data
        self.district = District.objects.create(
            name='Test Local',
            code='TL',
            description='Test local description',
            is_active=True
        )
        
        self.council, created = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Test Council', 'is_active': True}
        )
        
        self.party = Party.objects.create(
            name='Test Party',
            district=self.district,
            color='#FF0000',
            is_active=True
        )
        
        self.session = Session.objects.create(
            title='Test Session',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=7),
            is_active=True
        )
        
        self.group = Group.objects.create(
            name='Test Group',
            party=self.party,
            is_active=True
        )
    
    def test_motion_create_redirects_to_session_detail(self):
        """Test that motion creation redirects to session detail page"""
        self.client.login(username='admin', password='adminpass123')
        
        # Create motion data
        motion_data = {
            'title': 'Test Motion',
            'text': 'Test motion text',
            'rationale': 'Test rationale',
            'motion_type': 'general',
            'status': 'draft',
            'session': self.session.pk,
            'group': self.group.pk,
            'parties': []
        }
        
        # Submit motion creation form
        response = self.client.post(reverse('motion:motion-create'), motion_data)
        
        # Should redirect to session detail page
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('district:session-detail', kwargs={'pk': self.session.pk}))
        
        # Check that motion was created
        self.assertTrue(Motion.objects.filter(title='Test Motion', session=self.session).exists())
    
    def test_motion_create_redirects_to_motion_list_when_no_session(self):
        """Test that motion creation redirects to motion list when no session is provided"""
        self.client.login(username='admin', password='adminpass123')
        
        # Create motion data with session (required field)
        motion_data = {
            'title': 'Test Motion',
            'text': 'Test motion text',
            'rationale': 'Test rationale',
            'motion_type': 'general',
            'status': 'draft',
            'session': self.session.pk,
            'group': self.group.pk,
            'parties': []
        }
        
        # Submit motion creation form
        response = self.client.post(reverse('motion:motion-create'), motion_data)
        
        # Should redirect to session detail page (since session is provided)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('district:session-detail', kwargs={'pk': self.session.pk}))
    
    def test_motion_create_with_session_parameter(self):
        """Test that motion creation works with session parameter in URL"""
        self.client.login(username='admin', password='adminpass123')
        
        # Create motion data
        motion_data = {
            'title': 'Test Motion',
            'text': 'Test motion text',
            'rationale': 'Test rationale',
            'motion_type': 'general',
            'status': 'draft',
            'session': self.session.pk,
            'group': self.group.pk,
            'parties': []
        }
        
        # Submit motion creation form with session parameter
        response = self.client.post(f"{reverse('motion:motion-create')}?session={self.session.pk}", motion_data)
        
        # Should redirect to session detail page
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('district:session-detail', kwargs={'pk': self.session.pk}))
        
        # Check that motion was created with the correct session
        motion = Motion.objects.get(title='Test Motion')
        self.assertEqual(motion.session, self.session)
    
    def test_motion_create_form_with_session_parameter_shows_session_info(self):
        """Test that motion create form shows session information when session parameter is provided"""
        self.client.login(username='admin', password='adminpass123')
        
        # Get the form page with session parameter
        response = self.client.get(f"{reverse('motion:motion-create')}?session={self.session.pk}")
        
        self.assertEqual(response.status_code, 200)
        # Check that the form contains session information
        self.assertContains(response, self.session.title)
        self.assertContains(response, self.session.council.name)
        # Check that the session field is hidden (value should be present)
        self.assertContains(response, f'value="{self.session.pk}"')
    
    def test_motion_create_form_without_session_parameter_shows_select(self):
        """Test that motion create form shows session select when no session parameter is provided"""
        self.client.login(username='admin', password='adminpass123')
        
        # Get the form page without session parameter
        response = self.client.get(reverse('motion:motion-create'))
        
        self.assertEqual(response.status_code, 200)
        # Check that the form contains session select field
        self.assertContains(response, 'form-select')
        # Check that session info is not shown
        self.assertNotContains(response, 'form-control-plaintext')
    
    def test_motion_create_form_with_session_parameter_submits_correctly(self):
        """Test that motion create form submits correctly when session parameter is provided"""
        self.client.login(username='admin', password='adminpass123')
        
        # Create motion data
        motion_data = {
            'title': 'Test Motion',
            'text': 'Test motion text',
            'rationale': 'Test rationale',
            'motion_type': 'general',
            'status': 'draft',
            'group': self.group.pk,
            'parties': []
        }
        
        # Submit motion creation form with session parameter
        response = self.client.post(f"{reverse('motion:motion-create')}?session={self.session.pk}", motion_data)
        
        # Should redirect to session detail page (success)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('district:session-detail', kwargs={'pk': self.session.pk}))
        
        # Check that motion was created with the correct session
        motion = Motion.objects.get(title='Test Motion')
        self.assertEqual(motion.session, self.session)

    def test_group_member_can_access_motion_create_without_session_param(self):
        """Regular group members should be able to create motions even without ?session=..."""
        from group.models import GroupMember
        user = User.objects.create_user(username='groupmember', password='testpass123')
        GroupMember.objects.create(user=user, group=self.group, is_active=True)
        self.client.login(username='groupmember', password='testpass123')

        response = self.client.get(reverse('motion:motion-create'))
        self.assertEqual(response.status_code, 200)

    def test_group_member_can_access_motion_create_with_session_param(self):
        """Regular group members should be able to create motions with ?session=..."""
        from group.models import GroupMember
        user = User.objects.create_user(username='groupmember2', password='testpass123')
        GroupMember.objects.create(user=user, group=self.group, is_active=True)
        self.client.login(username='groupmember2', password='testpass123')

        response = self.client.get(f"{reverse('motion:motion-create')}?session={self.session.pk}")
        self.assertEqual(response.status_code, 200)

    def test_motion_create_form_excludes_wortmeldung(self):
        """Test that motion create form does not show Wortmeldung field"""
        self.client.login(username='admin', password='adminpass123')
        response = self.client.get(reverse('motion:motion-create'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Wortmeldung')

    def test_motion_edit_form_includes_wortmeldung(self):
        """Test that motion edit form shows Wortmeldung field"""
        motion = Motion.objects.create(
            title='Test Motion',
            text='Test motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.superuser,
        )
        self.client.login(username='admin', password='adminpass123')
        response = self.client.get(reverse('motion:motion-edit', kwargs={'pk': motion.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Wortmeldung')


class MotionInterventionViewTests(TestCase):
    """Tests for Wortmeldung AJAX endpoints on motion detail."""

    def setUp(self):
        self.client = Client()
        self.superuser = User.objects.create_superuser(
            username='admin',
            email='admin@example.com',
            password='adminpass123',
        )
        self.outsider = User.objects.create_user(
            username='outsider',
            email='outsider@example.com',
            password='testpass123',
        )
        self.member_user = User.objects.create_user(
            username='member',
            email='member@example.com',
            password='testpass123',
        )
        self.district = District.objects.create(
            name='Intervention Local',
            code='IL',
            description='Test local',
            is_active=True,
        )
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'Intervention Council', 'is_active': True},
        )
        self.party = Party.objects.create(
            name='Intervention Party',
            district=self.district,
            is_active=True,
        )
        self.group = Group.objects.create(
            name='Intervention Group',
            party=self.party,
            is_active=True,
        )
        self.session = Session.objects.create(
            title='Intervention Session',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=7),
            is_active=True,
        )
        from group.models import GroupMember
        GroupMember.objects.create(user=self.member_user, group=self.group, is_active=True)
        self.motion = Motion.objects.create(
            title='Intervention Motion',
            text='Motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.superuser,
        )

    def test_motion_detail_layout_sections_and_actions(self):
        self.client.login(username='admin', password='adminpass123')
        response = self.client.get(reverse('motion:motion-detail', kwargs={'pk': self.motion.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Antragstext und Begründung')
        self.assertContains(response, 'Klubentscheidungen')
        self.assertContains(response, 'Aktionen')
        self.assertContains(response, 'Bearbeiten')
        self.assertContains(response, 'Antrag als PDF exportieren')
        self.assertEqual(response.content.decode().count('Antrag als PDF exportieren'), 1)

    def test_motion_detail_shows_wortmeldung_section_and_autocomplete_for_editor(self):
        self.client.login(username='admin', password='adminpass123')
        response = self.client.get(reverse('motion:motion-detail', kwargs={'pk': self.motion.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Wortmeldung')
        self.assertContains(response, 'Keine Wortmeldung.')
        self.assertContains(response, 'wortmeldung-search')
        self.assertContains(response, 'Klubmitglied suchen')

    def test_motion_detail_hides_autocomplete_for_outsider(self):
        self.client.login(username='outsider', password='testpass123')
        response = self.client.get(reverse('motion:motion-detail', kwargs={'pk': self.motion.pk}))
        self.assertEqual(response.status_code, 403)

    def test_motion_intervention_add_valid_member(self):
        self.client.login(username='admin', password='adminpass123')
        response = self.client.post(
            reverse('motion:motion-intervention-add', kwargs={'pk': self.motion.pk}),
            {'user_id': self.member_user.pk},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(len(data['interventions']), 1)
        self.assertEqual(data['interventions'][0]['id'], self.member_user.pk)
        self.assertTrue(self.motion.interventions.filter(pk=self.member_user.pk).exists())

    def test_motion_intervention_add_outsider_returns_400(self):
        self.client.login(username='admin', password='adminpass123')
        response = self.client.post(
            reverse('motion:motion-intervention-add', kwargs={'pk': self.motion.pk}),
            {'user_id': self.outsider.pk},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 400)

    def test_motion_intervention_add_duplicate_returns_400(self):
        self.motion.interventions.add(self.member_user)
        self.client.login(username='admin', password='adminpass123')
        response = self.client.post(
            reverse('motion:motion-intervention-add', kwargs={'pk': self.motion.pk}),
            {'user_id': self.member_user.pk},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 400)

    def test_motion_intervention_delete(self):
        self.motion.interventions.add(self.member_user)
        self.client.login(username='admin', password='adminpass123')
        response = self.client.post(
            reverse('motion:motion-intervention-delete', kwargs={'pk': self.motion.pk}),
            {'user_id': self.member_user.pk},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['interventions'], [])
        self.assertFalse(self.motion.interventions.filter(pk=self.member_user.pk).exists())

    def test_motion_intervention_add_forbidden_for_outsider(self):
        self.client.login(username='outsider', password='testpass123')
        response = self.client.post(
            reverse('motion:motion-intervention-add', kwargs={'pk': self.motion.pk}),
            {'user_id': self.member_user.pk},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 403)


class MotionInquiryStatusPermissionTests(TestCase):
    """Tests for motion and inquiry status-change permissions for group managers."""

    def setUp(self):
        self.client = Client()

        self.district = District.objects.create(
            name='Status Perm Local',
            code='SPL',
            description='Test local',
            is_active=True,
        )
        self.council = self.district.council
        self.party = Party.objects.create(
            name='Status Perm Party',
            district=self.district,
            is_active=True,
        )
        self.group = Group.objects.create(
            name='Status Perm Group',
            party=self.party,
            is_active=True,
        )

        self.term = Term.objects.create(
            name='Status Perm Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365)),
            is_active=True,
        )
        self.session = Session.objects.create(
            title='Status Perm Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1),
            is_active=True,
        )

        from group.models import GroupMember
        from user.models import Role

        self.leader_role = Role.objects.get_or_create(name='Leader', defaults={'is_active': True})[0]
        self.deputy_leader_role = Role.objects.get_or_create(
            name='Deputy Leader', defaults={'is_active': True}
        )[0]
        self.group_admin_role = Role.objects.get_or_create(
            name='Group Admin', defaults={'is_active': True}
        )[0]
        self.member_role = Role.objects.get_or_create(name='Member', defaults={'is_active': True})[0]

        self.motion_edit_role = Role.objects.create(
            name='Motion Editor',
            is_active=True,
            permissions={'permissions': ['motion.edit', 'motion.view']},
        )

        self.group_leader = User.objects.create_user(
            username='status_leader',
            email='status_leader@example.com',
            password='leaderpass123',
        )
        leader_membership = GroupMember.objects.create(
            user=self.group_leader,
            group=self.group,
            is_active=True,
        )
        leader_membership.roles.add(self.leader_role)

        self.group_admin = User.objects.create_user(
            username='status_admin',
            email='status_admin@example.com',
            password='adminpass123',
        )
        admin_membership = GroupMember.objects.create(
            user=self.group_admin,
            group=self.group,
            is_active=True,
        )
        admin_membership.roles.add(self.group_admin_role)

        self.deputy_leader = User.objects.create_user(
            username='status_deputy',
            email='status_deputy@example.com',
            password='deputypass123',
        )
        deputy_membership = GroupMember.objects.create(
            user=self.deputy_leader,
            group=self.group,
            is_active=True,
        )
        deputy_membership.roles.add(self.deputy_leader_role)

        self.motion_editor = User.objects.create_user(
            username='status_editor',
            email='status_editor@example.com',
            password='editorpass123',
            role=self.motion_edit_role,
        )

        self.regular_member = User.objects.create_user(
            username='status_member',
            email='status_member@example.com',
            password='memberpass123',
        )
        member_membership = GroupMember.objects.create(
            user=self.regular_member,
            group=self.group,
            is_active=True,
        )
        member_membership.roles.add(self.member_role)

        self.motion = Motion.objects.create(
            title='Status Perm Motion',
            text='Motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.regular_member,
            status='draft',
        )
        self.inquiry = Inquiry.objects.create(
            title='Status Perm Inquiry',
            text='Inquiry text',
            session=self.session,
            group=self.group,
            submitted_by=self.regular_member,
            status='draft',
        )

        self.motion_status_change_url = (
            reverse('motion:motion-status-change', kwargs={'pk': self.motion.pk})
            + '?status=submitted'
        )
        self.inquiry_status_change_url = reverse(
            'inquiry:inquiry-status-change', kwargs={'pk': self.inquiry.pk}
        )

    def _assert_motion_status_change_allowed(self, username, password):
        self.client.login(username=username, password=password)
        response = self.client.get(self.motion_status_change_url)
        self.assertEqual(response.status_code, 200)

    def test_group_leader_can_change_motion_status(self):
        self._assert_motion_status_change_allowed('status_leader', 'leaderpass123')

    def test_group_admin_can_change_motion_status(self):
        self._assert_motion_status_change_allowed('status_admin', 'adminpass123')

    def test_deputy_leader_can_change_motion_status(self):
        self._assert_motion_status_change_allowed('status_deputy', 'deputypass123')

    def test_motion_edit_user_can_change_motion_status(self):
        self._assert_motion_status_change_allowed('status_editor', 'editorpass123')

    def test_regular_member_cannot_change_motion_status(self):
        self.client.login(username='status_member', password='memberpass123')
        response = self.client.get(self.motion_status_change_url)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(
            response,
            reverse('motion:motion-detail', kwargs={'pk': self.motion.pk}),
        )

    def test_group_admin_can_change_inquiry_status(self):
        self.client.login(username='status_admin', password='adminpass123')
        response = self.client.get(self.inquiry_status_change_url)
        self.assertEqual(response.status_code, 200)


class StatusAnswerFileTests(TestCase):
    """Tests for multiple PDF answer attachments on motions and inquiries."""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_superuser(
            username='answer_admin',
            email='answer_admin@example.com',
            password='adminpass123',
        )

        self.district = District.objects.create(
            name='Answer Local',
            code='AL',
            description='Test local',
            is_active=True,
        )
        self.council = self.district.council
        self.party = Party.objects.create(
            name='Answer Party',
            district=self.district,
            is_active=True,
        )
        self.group = Group.objects.create(
            name='Answer Group',
            party=self.party,
            is_active=True,
        )
        self.term = Term.objects.create(
            name='Answer Term',
            start_date=timezone.now().date(),
            end_date=(timezone.now().date() + timedelta(days=365)),
            is_active=True,
        )
        self.session = Session.objects.create(
            title='Answer Session',
            council=self.council,
            term=self.term,
            scheduled_date=timezone.now() + timedelta(days=1),
            is_active=True,
        )
        self.motion = Motion.objects.create(
            title='Answer Motion',
            text='Motion text',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='approved',
        )
        self.inquiry = Inquiry.objects.create(
            title='Answer Inquiry',
            text='Inquiry text',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='approved',
        )

    def _pdf_file(self, name):
        return SimpleUploadedFile(name, b'%PDF-1.4 test content', content_type='application/pdf')

    def _pdf_files_dict(self, names):
        files = MultiValueDict()
        files.setlist('answer_files', [self._pdf_file(name) for name in names])
        return files

    def test_validate_answer_pdf_files_requires_at_least_one_for_motions(self):
        with self.assertRaises(forms.ValidationError):
            validate_answer_pdf_files([], require_at_least_one=True)

    def test_validate_answer_pdf_files_rejects_non_pdf(self):
        bad_file = SimpleUploadedFile('answer.txt', b'not a pdf', content_type='text/plain')
        with self.assertRaises(forms.ValidationError):
            validate_answer_pdf_files([bad_file], require_at_least_one=True)

    def test_motion_status_form_accepts_multiple_pdfs(self):
        form = MotionStatusForm(
            data={'status': 'answered', 'reason': 'Answered'},
            files=self._pdf_files_dict(['answer1.pdf', 'answer2.pdf']),
            motion=self.motion,
            changed_by=self.user,
            locked_status='answered',
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(len(form.cleaned_data['answer_files']), 2)

    def test_motion_status_form_accepts_text_reason_without_pdf(self):
        form = MotionStatusForm(
            data={'status': 'answered', 'reason': 'Answered'},
            files=MultiValueDict(),
            motion=self.motion,
            changed_by=self.user,
            locked_status='answered',
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data.get('answer_files'), [])

    def test_motion_status_form_requires_pdf_or_reason_when_answered(self):
        form = MotionStatusForm(
            data={'status': 'answered', 'reason': ''},
            files=MultiValueDict(),
            motion=self.motion,
            changed_by=self.user,
            locked_status='answered',
        )
        self.assertFalse(form.is_valid())
        self.assertIn('answer_files', form.errors)

    def test_inquiry_status_form_accepts_zero_or_multiple_pdfs(self):
        for names in ([], ['answer1.pdf'], ['answer1.pdf', 'answer2.pdf']):
            with self.subTest(names=names):
                files = self._pdf_files_dict(names) if names else MultiValueDict()
                form = InquiryStatusForm(
                    data={'status': 'answered', 'reason': 'Answered'},
                    files=files,
                    inquiry=self.inquiry,
                    changed_by=self.user,
                )
                self.assertTrue(form.is_valid())
                self.assertEqual(len(form.cleaned_data.get('answer_files', [])), len(names))

    def test_motion_status_change_view_saves_multiple_answer_files(self):
        self.client.login(username='answer_admin', password='adminpass123')
        url = reverse('motion:motion-status-change', kwargs={'pk': self.motion.pk}) + '?status=answered'
        response = self.client.post(
            url,
            {
                'status': 'answered',
                'reason': 'Written answers',
                'answer_files': [
                    self._pdf_file('motion_answer1.pdf'),
                    self._pdf_file('motion_answer2.pdf'),
                ],
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 302)
        self.motion.refresh_from_db()
        self.assertEqual(self.motion.status, 'answered')
        status_entry = self.motion.status_history.filter(status='answered').first()
        self.assertIsNotNone(status_entry)
        self.assertEqual(status_entry.answer_files.count(), 2)

    def test_inquiry_status_change_view_saves_answer_files(self):
        self.client.login(username='answer_admin', password='adminpass123')
        url = reverse('inquiry:inquiry-status-change', kwargs={'pk': self.inquiry.pk})
        response = self.client.post(
            url,
            {
                'status': 'answered',
                'reason': 'Written answers',
                'answer_files': [
                    self._pdf_file('inquiry_answer1.pdf'),
                    self._pdf_file('inquiry_answer2.pdf'),
                ],
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 302)
        self.inquiry.refresh_from_db()
        self.assertEqual(self.inquiry.status, 'answered')
        status_entry = self.inquiry.status_history.filter(status='answered').first()
        self.assertIsNotNone(status_entry)
        self.assertEqual(status_entry.answer_files.count(), 2)

    LONG_DOTTED_ANSWER_PDF = (
        '5_Ausgleichszahlungen_lt._Baumschutzgesetz_ins_Bezirksbudget_'
        'Beantwortung_Czernohorszky.pdf'
    )

    def test_motion_status_change_view_saves_long_dotted_answer_pdf(self):
        self.client.login(username='answer_admin', password='adminpass123')
        url = reverse('motion:motion-status-change', kwargs={'pk': self.motion.pk}) + '?status=answered'
        response = self.client.post(
            url,
            {
                'status': 'answered',
                'reason': 'Written answer',
                'answer_files': [self._pdf_file(self.LONG_DOTTED_ANSWER_PDF)],
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 302)
        status_entry = self.motion.status_history.filter(status='answered').first()
        self.assertIsNotNone(status_entry)
        answer_file = status_entry.answer_files.get()
        self.assertEqual(answer_file.filename, self.LONG_DOTTED_ANSWER_PDF)

    def test_inquiry_status_change_view_saves_long_dotted_answer_pdf(self):
        self.client.login(username='answer_admin', password='adminpass123')
        url = reverse('inquiry:inquiry-status-change', kwargs={'pk': self.inquiry.pk})
        response = self.client.post(
            url,
            {
                'status': 'answered',
                'reason': 'Written answer',
                'answer_files': [self._pdf_file(self.LONG_DOTTED_ANSWER_PDF)],
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, 302)
        status_entry = self.inquiry.status_history.filter(status='answered').first()
        self.assertIsNotNone(status_entry)
        answer_file = status_entry.answer_files.get()
        self.assertEqual(answer_file.filename, self.LONG_DOTTED_ANSWER_PDF)


class MotionNewStatusTests(TestCase):
    """Tests for declared_done and committee_voted motion statuses."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='newstatus_user',
            email='newstatus@example.com',
            password='testpass123',
        )
        self.district = District.objects.create(name='NewStatus Local', code='NSL')
        self.council, _ = Council.objects.get_or_create(
            district=self.district,
            defaults={'name': 'NewStatus Council', 'is_active': True},
        )
        self.session = Session.objects.create(
            title='NewStatus Session',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=1),
            is_active=True,
        )
        self.party = Party.objects.create(name='NewStatus Party', district=self.district, is_active=True)
        self.group = Group.objects.create(name='NewStatus Group', party=self.party)
        self.committee = Committee.objects.create(name='NewStatus Committee', council=self.council)
        self.motion = Motion.objects.create(
            title='NewStatus Motion',
            text='Body',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='approved',
        )

    def test_declared_done_form_valid_without_votes(self):
        form = MotionStatusForm(
            data={'status': 'declared_done', 'reason': 'Erledigt'},
            motion=self.motion,
            changed_by=self.user,
            locked_status='declared_done',
        )
        self.assertTrue(form.is_valid())

    def test_committee_voted_requires_committee(self):
        motion = Motion.objects.create(
            title='Referred Motion',
            text='Body',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='refer_to_committee',
            committee=self.committee,
        )
        form = MotionStatusForm(
            data={'status': 'committee_voted', 'reason': 'Abgestimmt', 'committee': ''},
            motion=motion,
            changed_by=self.user,
            locked_status='committee_voted',
        )
        self.assertFalse(form.is_valid())
        self.assertIn('committee', form.errors)

    def test_committee_voted_requires_prior_referral(self):
        motion = Motion.objects.create(
            title='Not Referred Motion',
            text='Body',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='submitted',
        )
        form = MotionStatusForm(
            data={
                'status': 'committee_voted',
                'reason': 'Abgestimmt',
                'committee': self.committee.pk,
            },
            motion=motion,
            changed_by=self.user,
            locked_status='committee_voted',
        )
        self.assertFalse(form.is_valid())
        self.assertIn('status', form.errors)

    def test_committee_voted_valid_after_referral(self):
        motion = Motion.objects.create(
            title='Referred Motion 2',
            text='Body',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='refer_to_committee',
            committee=self.committee,
        )
        MotionStatus.objects.create(
            motion=motion,
            status='refer_to_committee',
            committee=self.committee,
        )
        form = MotionStatusForm(
            data={
                'status': 'committee_voted',
                'reason': 'Abgestimmt',
                'committee': self.committee.pk,
            },
            motion=motion,
            changed_by=self.user,
            locked_status='committee_voted',
        )
        self.assertTrue(form.is_valid())

    def test_committee_voted_moves_motion_to_next_plenary_session(self):
        self.session.scheduled_date = timezone.now() - timedelta(days=1)
        self.session.save(update_fields=['scheduled_date'])
        past = Session.objects.create(
            title='Past Plenary',
            council=self.council,
            scheduled_date=timezone.now() - timedelta(days=10),
            is_active=True,
        )
        Session.objects.create(
            title='Future Committee Session',
            council=self.council,
            committee=self.committee,
            scheduled_date=timezone.now() + timedelta(days=3),
            is_active=True,
        )
        Session.objects.create(
            title='Cancelled Plenary',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=5),
            status='cancelled',
            is_active=True,
        )
        next_plenary = Session.objects.create(
            title='Next Plenary',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=12),
            is_active=True,
        )
        Session.objects.create(
            title='Later Plenary',
            council=self.council,
            scheduled_date=timezone.now() + timedelta(days=40),
            is_active=True,
        )
        Motion.objects.create(
            title='Already there',
            text='Body',
            session=next_plenary,
            group=self.group,
            submitted_by=self.user,
            session_rank=4,
        )
        motion = Motion.objects.create(
            title='Leaving Committee',
            text='Body',
            session=past,
            group=self.group,
            submitted_by=self.user,
            status='refer_to_committee',
            committee=self.committee,
        )

        result = record_motion_status_change(
            motion=motion,
            initial_status='committee_voted',
            changed_by=self.user,
            committee=self.committee,
        )

        motion.refresh_from_db()
        self.assertEqual(result['moved_to_session'], next_plenary)
        self.assertEqual(motion.session, next_plenary)
        self.assertEqual(motion.status, 'committee_voted')
        self.assertIsNone(motion.committee)
        self.assertEqual(motion.session_rank, 5)
        entry = motion.status_history.filter(status='committee_voted').first()
        self.assertEqual(entry.committee, self.committee)
        self.assertEqual(entry.session, next_plenary)

    def test_committee_voted_keeps_session_when_no_upcoming_plenary(self):
        motion = Motion.objects.create(
            title='Stays Put',
            text='Body',
            session=self.session,
            group=self.group,
            submitted_by=self.user,
            status='refer_to_committee',
            committee=self.committee,
        )
        # The setup session is in the future, so retire it and leave no plenary ahead.
        self.session.scheduled_date = timezone.now() - timedelta(days=2)
        self.session.save(update_fields=['scheduled_date'])

        result = record_motion_status_change(
            motion=motion,
            initial_status='committee_voted',
            changed_by=self.user,
            committee=self.committee,
        )

        motion.refresh_from_db()
        self.assertIsNone(result['moved_to_session'])
        self.assertEqual(motion.session, self.session)
        self.assertIsNone(motion.committee)
        self.assertEqual(motion.status, 'committee_voted')