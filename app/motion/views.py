from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy, reverse
from django.http import JsonResponse, HttpResponseRedirect
from django.utils.html import linebreaks
from django.db.models import Q, Count, Max
from django.core.paginator import Paginator
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from django.core.exceptions import PermissionDenied

from .models import (
    Motion, MotionVote, MotionComment, MotionAttachment, MotionStatus,
    MotionStatusAnswerFile, MotionGroupDecision, Inquiry, InquiryStatus,
    InquiryStatusAnswerFile, InquiryAttachment,
)
from .versioning import (
    InquiryVersionSaveError,
    MotionVersionSaveError,
    save_inquiry_text_version,
    save_motion_text_version,
    user_can_add_inquiry_text_version,
    user_can_add_motion_text_version,
)
from .forms import MotionForm, MotionFilterForm, MotionVoteForm, MotionVoteFormSetFactory, MotionVoteTypeForm, MotionCommentForm, MotionAttachmentForm, MotionStatusForm, MotionGroupDecisionForm, InquiryForm, InquiryFilterForm, InquiryStatusForm, InquiryAttachmentForm
from user.models import CustomUser
from district.models import Session, Party
from district.views import _get_user_accessible_council_ids
from group.models import Group, GroupMember


def _get_user_accessible_group_ids(user):
    """Return set of group PKs the user can access (active group membership)."""
    if user.is_superuser:
        return None  # None means "all groups" for filtering
    return set(
        GroupMember.objects.filter(
            user=user,
            is_active=True,
        ).values_list('group_id', flat=True).distinct()
    )


def user_can_view_motion(user, motion_pk):
    """Return True if user may view this motion (same rules as MotionDetailView)."""
    if user.is_superuser or user.has_role_permission('motion.view'):
        return True
    if motion_pk is None:
        return False
    try:
        motion_pk = int(motion_pk)
    except (TypeError, ValueError):
        return False
    group_id = Motion.objects.filter(pk=motion_pk).values_list('group_id', flat=True).first()
    if group_id is None:
        return False
    group_ids = _get_user_accessible_group_ids(user)
    return group_ids is not None and group_id in group_ids


def user_can_view_inquiry(user, inquiry_pk):
    """Return True if user may view this inquiry (same rules as InquiryDetailView)."""
    if user.is_superuser or user.has_role_permission('motion.view'):
        return True
    if inquiry_pk is None:
        return False
    try:
        inquiry_pk = int(inquiry_pk)
    except (TypeError, ValueError):
        return False
    group_id = Inquiry.objects.filter(pk=inquiry_pk).values_list('group_id', flat=True).first()
    if group_id is None:
        return False
    group_ids = _get_user_accessible_group_ids(user)
    return group_ids is not None and group_id in group_ids


def _pagination_querystring(request_get):
    """URL-encoded GET params without ``page``, for pagination links (avoids duplicate ``page`` keys)."""
    q = request_get.copy()
    q.pop('page', None)
    return q.urlencode()


def is_superuser_or_has_permission(permission):
    """Decorator to check if user is superuser or has specific permission"""
    def check_permission(user):
        return user.is_superuser or user.has_role_permission(permission)
    return check_permission


def is_leader_or_deputy_leader_of_group(user, group):
    """True if user is Leader or Deputy Leader in this group (no superuser shortcut)."""
    if not group:
        return False
    from user.models import Role
    try:
        leader_role = Role.objects.get(name='Leader')
        deputy_leader_role = Role.objects.get(name='Deputy Leader')
        return GroupMember.objects.filter(
            user=user,
            group=group,
            is_active=True,
            roles__in=[leader_role, deputy_leader_role],
        ).exists()
    except Role.DoesNotExist:
        return False


def is_leader_or_deputy_leader(user, motion):
    """Check if user is a leader or deputy leader of the motion's group"""
    if user.is_superuser:
        return True
    return is_leader_or_deputy_leader_of_group(user, motion.group)


def user_can_upload_motion_attachment(user, motion):
    """Same rules as MCP/web motion attachment upload."""
    if user.is_superuser or user.has_role_permission('motion.attach'):
        return True
    if motion.group_id is None:
        return False
    group_ids = _get_user_accessible_group_ids(user)
    return group_ids is not None and motion.group_id in group_ids


def user_can_upload_inquiry_attachment(user, inquiry):
    """Same rules as MCP/web inquiry attachment upload."""
    if user.is_superuser or user.has_role_permission('motion.attach'):
        return True
    if inquiry.group_id is None:
        return False
    group_ids = _get_user_accessible_group_ids(user)
    return group_ids is not None and inquiry.group_id in group_ids


def user_can_delete_motion_attachment(user, attachment):
    """Superuser, uploader, or leader/deputy of the motion's group."""
    if user.is_superuser or attachment.uploaded_by_id == user.pk:
        return True
    return is_leader_or_deputy_leader_of_group(user, attachment.motion.group)


def user_can_delete_inquiry_attachment(user, attachment):
    """Superuser, uploader, or leader/deputy of the inquiry's group."""
    if user.is_superuser or attachment.uploaded_by_id == user.pk:
        return True
    return is_leader_or_deputy_leader_of_group(user, attachment.inquiry.group)


def _get_group_member_users(group):
    """Active users who are members of the given group."""
    if not group:
        return CustomUser.objects.none()
    return CustomUser.objects.filter(
        group_memberships__group=group,
        group_memberships__is_active=True,
    ).distinct().order_by('last_name', 'first_name', 'username')


def _serialize_user_for_intervention(user):
    return {
        'id': user.pk,
        'name': user.get_full_name() or user.username,
    }


def _get_intervention_candidates(group):
    """Serialize group members for Wortmeldung autocomplete."""
    return [_serialize_user_for_intervention(u) for u in _get_group_member_users(group)]


def _interventions_response(m2m_manager):
    """JSON payload for current Wortmeldung list."""
    interventions = [
        _serialize_user_for_intervention(u)
        for u in m2m_manager.all().order_by('last_name', 'first_name', 'username')
    ]
    return JsonResponse({'success': True, 'interventions': interventions})


def user_can_edit_interventions(user, group):
    """Same rules as motion/inquiry edit: superuser, motion.edit, or active group member."""
    if not group:
        return False
    if user.is_superuser or user.has_role_permission('motion.edit'):
        return True
    group_ids = _get_user_accessible_group_ids(user)
    return group_ids is not None and group.pk in group_ids


def _parse_intervention_user_id(request):
    """Extract user_id from POST body."""
    user_id = request.POST.get('user_id')
    if not user_id:
        return None
    try:
        return int(user_id)
    except (TypeError, ValueError):
        return None


def _save_motion_status_answer_files(status_entry, files):
    """Persist uploaded PDF answer files for a motion status entry."""
    import os
    for uploaded_file in files:
        if not uploaded_file:
            continue
        filename = os.path.basename(getattr(uploaded_file, 'name', '') or '') or 'answer.pdf'
        MotionStatusAnswerFile.objects.create(
            status_entry=status_entry,
            file=uploaded_file,
            filename=filename,
        )


def _save_inquiry_status_answer_files(status_entry, files):
    """Persist uploaded PDF answer files for an inquiry status entry."""
    import os
    for uploaded_file in files:
        if not uploaded_file:
            continue
        filename = os.path.basename(getattr(uploaded_file, 'name', '') or '') or 'answer.pdf'
        InquiryStatusAnswerFile.objects.create(
            status_entry=status_entry,
            file=uploaded_file,
            filename=filename,
        )


def can_change_motion_status(user, motion):
    """Check if user can change motion status (superuser, motion.edit, or group manager)."""
    if user.is_superuser or user.has_role_permission('motion.edit'):
        return True
    if not motion.group:
        return False
    return motion.group.can_user_manage_group(user)


def can_change_inquiry_status(user, inquiry):
    """Check if user can change inquiry status (superuser, group admin, leader, or deputy leader)"""
    if user.is_superuser:
        return True
    if not inquiry.group:
        return False
    return inquiry.group.can_user_manage_group(user)


def motion_status_requires_votes(status):
    """Return True if the given target status requires party vote counts."""
    return status in ['approved', 'rejected', 'refer_to_committee', 'voted_in_committee', 'committee_voted']


def next_plenary_session(motion):
    """Next upcoming council session (Bezirksvertretung), not a committee session."""
    current = getattr(motion, 'session', None)
    if current is None or not current.council_id:
        return None
    return (
        Session.objects.filter(
            council_id=current.council_id,
            committee__isnull=True,
            is_active=True,
            scheduled_date__gt=timezone.now(),
        )
        .exclude(status='cancelled')
        .order_by('scheduled_date')
        .first()
    )


def party_seat_map_for_motion(motion):
    """Map party PK to max seats for the motion session's term."""
    from district.models import Term, TermSeatDistribution

    session = motion.session
    term = session.term
    if not term and session.council and session.council.district:
        today = timezone.now().date()
        term = Term.objects.filter(
            start_date__lte=today,
            end_date__gte=today,
            is_active=True,
        ).first()
    if not term:
        return {}
    seat_distributions = TermSeatDistribution.objects.filter(
        term=term,
        party__district=session.council.district,
        party__is_active=True,
    ).select_related('party')
    return {dist.party.pk: dist.seats for dist in seat_distributions}


def record_motion_status_change(
    *,
    motion,
    initial_status,
    changed_by,
    reason='',
    committee=None,
    session=None,
    vote_formset=None,
    answer_files=None,
):
    """
    Apply a motion status change and optionally persist votes from a validated formset.
    Returns dict with new_status, refer_no_majority (bool), votes_created (int),
    and moved_to_session (Session or None when status is committee_voted).
    """
    import logging

    logger = logging.getLogger(__name__)
    requires_votes = motion_status_requires_votes(initial_status)
    new_status = initial_status
    reason = (reason or '').strip()
    moved_to_session = None

    if initial_status == 'refer_to_committee' and requires_votes and vote_formset is not None:
        total_approve = 0
        total_reject = 0
        for vote_form in vote_formset:
            if vote_form.cleaned_data and not vote_form.cleaned_data.get('DELETE', False):
                total_approve += (vote_form.cleaned_data.get('approve_votes') or 0)
                total_reject += (vote_form.cleaned_data.get('reject_votes') or 0)
        if total_approve <= total_reject:
            new_status = 'refer_no_majority'
            reason_note = _(
                'Referral to committee rejected – no majority (in favor: %(approve)s, against: %(reject)s).'
            ) % {
                'approve': total_approve,
                'reject': total_reject,
            }
            reason = f"{reason_note}\n{reason}" if reason else reason_note
            committee = None
            logger.info(
                'Refer to committee: no majority (approve=%s, reject=%s). Setting status to refer_no_majority.',
                total_approve,
                total_reject,
            )

    motion._status_changed_by = changed_by
    motion._status_change_reason = reason
    motion._status_committee = committee
    motion._status_session = session
    motion.status = new_status

    if new_status in ['refer_to_committee', 'voted_in_committee'] and committee:
        motion.committee = committee
    if new_status == 'committee_voted':
        # Leave the committee and place the motion on the next plenary session.
        next_session = next_plenary_session(motion)
        if next_session is not None:
            if next_session.pk != motion.session_id:
                max_rank = (
                    Motion.objects.filter(session=next_session).aggregate(max_rank=Max('session_rank'))['max_rank']
                    or 0
                )
                motion.session = next_session
                motion.session_rank = max_rank + 1
            motion._status_session = next_session
            moved_to_session = next_session
        motion.committee = None
    if new_status == 'tabled' and session:
        motion.session = session

    motion.save()

    status_entry = (
        MotionStatus.objects.filter(motion_id=motion.pk)
        .order_by('-changed_at')
        .first()
    )

    if new_status == 'answered' and answer_files and status_entry:
        _save_motion_status_answer_files(status_entry, answer_files)

    votes_created = 0
    if new_status in ['approved', 'rejected', 'refer_to_committee', 'refer_no_majority', 'voted_in_committee', 'committee_voted']:
        if status_entry is None:
            logger.error(
                'Status entry was not created for motion %s with status %s',
                motion.pk,
                new_status,
            )
        elif vote_formset is not None:
            logger.info('Creating votes for status entry %s', status_entry.pk)
            for vote_form in vote_formset:
                if vote_form.cleaned_data and not vote_form.cleaned_data.get('DELETE', False):
                    party = vote_form.cleaned_data.get('party')
                    approve_votes = vote_form.cleaned_data.get('approve_votes', 0) or 0
                    reject_votes = vote_form.cleaned_data.get('reject_votes', 0) or 0
                    stance = (vote_form.cleaned_data.get('stance') or '').strip()
                    if not stance and approve_votes == 0 and reject_votes == 0:
                        continue
                    if not stance:
                        if approve_votes > 0 and reject_votes == 0:
                            stance = 'approve'
                        elif reject_votes > 0 and approve_votes == 0:
                            stance = 'reject'
                        elif approve_votes == 0 and reject_votes == 0:
                            continue
                        else:
                            stance = 'mixed'
                    if party:
                        MotionVote.objects.create(
                            motion=motion,
                            party=party,
                            status=status_entry,
                            stance=stance,
                            approve_votes=approve_votes,
                            reject_votes=reject_votes,
                            notes='',
                        )
                        votes_created += 1
            logger.info('Created %s votes for status change', votes_created)

    return {
        'new_status': new_status,
        'refer_no_majority': new_status == 'refer_no_majority',
        'votes_created': votes_created,
        'moved_to_session': moved_to_session,
    }


class MotionListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """View for listing all Motion objects"""
    model = Motion
    context_object_name = 'motions'
    template_name = 'motion/motion_list.html'
    paginate_by = 20

    def test_func(self):
        """Allow superuser, motion.view permission, or regular group members (see motions of their groups)."""
        user = self.request.user
        if user.is_superuser or user.has_role_permission('motion.view'):
            return True
        group_ids = _get_user_accessible_group_ids(user)
        return group_ids is not None and len(group_ids) > 0

    def get_queryset(self):
        """Filter queryset based on search parameters and access: group members see only their groups' motions."""
        user = self.request.user
        base = Motion.objects.all().select_related(
            'session', 'group', 'submitted_by'
        ).prefetch_related('parties', 'tags').order_by('-submitted_date')
        if user.is_superuser or user.has_role_permission('motion.view'):
            queryset = base
        else:
            group_ids = _get_user_accessible_group_ids(user)
            queryset = base.filter(group__pk__in=group_ids) if group_ids else base.none()
        
        # Get filter form
        filter_form = MotionFilterForm(self.request.GET)
        
        if filter_form.is_valid():
            # Filter by search query
            search_query = filter_form.cleaned_data.get('search')
            if search_query:
                queryset = queryset.filter(
                    Q(title__icontains=search_query) |
                    Q(file_number__icontains=search_query) |
                    Q(text__icontains=search_query) |
                    Q(rationale__icontains=search_query) |
                    Q(group__name__icontains=search_query)
                )
            
            # Filter by motion type
            motion_type = filter_form.cleaned_data.get('motion_type')
            if motion_type:
                queryset = queryset.filter(motion_type=motion_type)
            
            # Filter by status
            status = filter_form.cleaned_data.get('status')
            if status:
                queryset = queryset.filter(status=status)
            

            
            # Filter by session
            session = filter_form.cleaned_data.get('session')
            if session:
                queryset = queryset.filter(session=session)
            
            # Filter by party
            party = filter_form.cleaned_data.get('party')
            if party:
                queryset = queryset.filter(parties=party)
            
            # Filter by tags
            tags = filter_form.cleaned_data.get('tags')
            if tags:
                queryset = queryset.filter(tags__in=tags).distinct()
        
        return queryset

    def get_context_data(self, **kwargs):
        """Add filter form to context"""
        context = super().get_context_data(**kwargs)
        context['filter_form'] = MotionFilterForm(self.request.GET)
        
        # Get tag counts for word cloud (from all motions, not just filtered)
        from .models import Tag
        from django.db.models import Count
        # Get all tags used in motions, with their counts
        tag_counts = Tag.objects.filter(
            motions__isnull=False,
            is_active=True
        ).annotate(
            count=Count('motions', distinct=True)
        ).order_by('-count', 'name')
        context['tag_counts'] = tag_counts
        
        # Get currently selected tags from GET parameters
        selected_tag_ids = []
        if 'tags' in self.request.GET:
            try:
                selected_tag_ids = [int(tid) for tid in self.request.GET.getlist('tags')]
            except (ValueError, TypeError):
                pass
        context['selected_tag_ids'] = selected_tag_ids
        
        # Add user to context for permission checks in template
        context['user'] = self.request.user
        context['pagination_query'] = _pagination_querystring(self.request.GET)

        return context


class MotionDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    """View for displaying a single Motion object"""
    model = Motion
    context_object_name = 'motion'
    template_name = 'motion/motion_detail.html'

    def test_func(self):
        """Allow superuser, motion.view permission, or regular group members for motions of their group."""
        return user_can_view_motion(self.request.user, self.kwargs.get('pk'))

    def get_queryset(self):
        """Prefetch related objects for better performance"""
        return Motion.objects.prefetch_related(
            'interventions',
            'parties',
            'group_decisions',
            'text_versions__created_by',
        )

    def get_context_data(self, **kwargs):
        """Add additional context data"""
        context = super().get_context_data(**kwargs)
        motion = self.object
        
        # Add vote formset
        parties = Party.objects.filter(
            district=motion.session.council.district,
            is_active=True
        )
        context['vote_formset'] = MotionVoteFormSetFactory(
            motion=motion,
            initial=[{'party': party.pk} for party in parties]
        )
        
        # Add comment form
        context['comment_form'] = MotionCommentForm(motion=motion, author=self.request.user)
        
        # Add attachment form
        context['attachment_form'] = MotionAttachmentForm(motion=motion, uploaded_by=self.request.user)
        
        # Add status change form
        context['status_form'] = MotionStatusForm(motion=motion, changed_by=self.request.user)
        
        # Add group decision form
        context['group_decision_form'] = MotionGroupDecisionForm(motion=motion, created_by=self.request.user)
        
        # Add permission checks for group decisions
        context['can_add_group_decision'] = self.request.user.is_superuser or is_leader_or_deputy_leader(self.request.user, motion)
        context['can_delete_group_decision'] = self.request.user.is_superuser or is_leader_or_deputy_leader(self.request.user, motion)
        
        # Add permission check for vote deletion
        context['can_delete_votes'] = self.request.user.is_superuser or self.request.user.has_role_permission('motion.vote')
        
        # Add permission check for status changes
        context['can_change_status'] = can_change_motion_status(self.request.user, motion)
        
        # Always determine action buttons from the last non-deleted status in history
        last_non_deleted = motion.status_history.exclude(status='deleted').order_by('-changed_at').first()
        context['status_for_buttons'] = last_non_deleted.status if last_non_deleted else motion.status
        
        # Get all votes for this motion
        votes = motion.votes.all().select_related('party', 'status', 'vote_session').order_by('-voted_at', 'party__name')
        
        # Get term and seat distributions for displaying max seats
        from district.models import Term, TermSeatDistribution
        from django.utils.translation import gettext_lazy as _
        session = motion.session
        term = session.term
        if not term and session.council and session.council.district:
            today = timezone.now().date()
            term = Term.objects.filter(
                start_date__lte=today,
                end_date__gte=today,
                is_active=True
            ).first()

        party_seat_map = {}
        if term:
            seat_distributions = TermSeatDistribution.objects.filter(
                term=term,
                party__district=session.council.district,
                party__is_active=True
            ).select_related('party')
            party_seat_map = {dist.party.pk: dist.seats for dist in seat_distributions}

        context['term'] = term
        context['party_seat_map'] = party_seat_map
        
        # Group votes by vote_type and vote_name
        vote_rounds = {}
        vote_overview_list = []
        
        for vote in votes:
            # Create a key for grouping: vote_type and vote_name combination
            round_key = f"{vote.vote_type}_{vote.vote_name or 'default'}"
            
            if round_key not in vote_rounds:
                vote_rounds[round_key] = {
                    'round_key': round_key,
                    'vote_name': vote.vote_name or '',
                    'vote_type': vote.vote_type,
                    'vote_session': vote.vote_session,
                    'voted_at': vote.voted_at,
                    'votes': [],
                    'total_approve': 0,
                    'total_reject': 0,
                    'total_cast': 0,
                    'parties_count': 0,
                    'parties': set(),
                    'outcome': vote.outcome or '',
                }
            
            # Add max seats to vote data for template
            vote.max_seats = party_seat_map.get(vote.party.pk, 0)
            vote_rounds[round_key]['votes'].append(vote)
            vote_rounds[round_key]['total_approve'] += vote.approve_votes
            vote_rounds[round_key]['total_reject'] += vote.reject_votes
            vote_rounds[round_key]['total_cast'] += vote.total_votes_cast
            vote_rounds[round_key]['parties'].add(vote.party)
            vote_rounds[round_key]['parties_count'] = len(vote_rounds[round_key]['parties'])
        
        # Calculate outcome for each vote round and create overview list
        for round_key, round_data in vote_rounds.items():
            total_favor = round_data['total_approve']
            total_against = round_data['total_reject']
            
            # Use stored outcome if available, otherwise calculate
            if not round_data['outcome']:
                if round_data['vote_type'] == 'regular':
                    if total_favor > total_against:
                        round_data['outcome'] = 'adopted'
                        round_data['outcome_text'] = _('Motion adopted by majority')
                    elif total_against > total_favor:
                        round_data['outcome'] = 'rejected'
                        round_data['outcome_text'] = _('Motion rejected by majority')
                    else:
                        round_data['outcome'] = 'tie'
                        round_data['outcome_text'] = _('Tie - no majority')
                elif round_data['vote_type'] == 'refer_to_committee':
                    if total_favor > total_against:
                        round_data['outcome'] = 'referred'
                        round_data['outcome_text'] = _('Motion referred to committee by majority')
                    else:
                        round_data['outcome'] = 'not_referred'
                        round_data['outcome_text'] = _('Motion not referred to committee')
            else:
                # Map outcome to text
                outcome_map = {
                    'adopted': _('Motion adopted by majority'),
                    'rejected': _('Motion rejected by majority'),
                    'tie': _('Tie - no majority'),
                    'referred': _('Motion referred to committee by majority'),
                    'not_referred': _('Motion not referred to committee'),
                }
                round_data['outcome_text'] = outcome_map.get(round_data['outcome'], '')
            
            # Add to overview list (sorted by voted_at, most recent first)
            vote_overview_list.append(round_data)
        
        # Sort overview list by voted_at (most recent first)
        vote_overview_list.sort(key=lambda x: x['voted_at'], reverse=True)
        
        context['vote_rounds'] = vote_rounds
        context['vote_overview_list'] = vote_overview_list
        
        # Overall vote statistics (across all rounds)
        total_approve = sum(vote.approve_votes for vote in votes)
        total_reject = sum(vote.reject_votes for vote in votes)
        total_votes_cast = total_approve + total_reject
        
        context['vote_stats'] = {
            'approve': total_approve,
            'reject': total_reject,
            'total_cast': total_votes_cast,
            'parties_voted': len(set(vote.party for vote in votes)),
            'rounds_count': len(vote_rounds)
        }
        
        # Get comments: all for superuser, author, or regular group members of the motion's group; else public only
        user = self.request.user
        group_ids = _get_user_accessible_group_ids(user)
        can_see_all_comments = (
            user.is_superuser
            or motion.submitted_by == user
            or (motion.group_id and group_ids is not None and motion.group_id in group_ids)
        )
        if can_see_all_comments:
            context['comments'] = motion.comments.all()
        else:
            context['comments'] = motion.comments.filter(is_public=True)
        
        # Get attachments
        attachments = list(motion.attachments.all())
        context['attachments'] = attachments
        context['motion_attachment_delete_ids'] = [
            a.pk for a in attachments if user_can_delete_motion_attachment(user, a)
        ]

        # Get status history with votes for vote-results popup
        context['status_history'] = motion.status_history.prefetch_related(
            'votes', 'votes__party', 'answer_files',
        ).all()

        context['can_edit_interventions'] = user_can_edit_interventions(user, motion.group)
        context['intervention_candidates'] = _get_intervention_candidates(motion.group)
        context['intervention_add_url'] = reverse(
            'motion:motion-intervention-add', kwargs={'pk': motion.pk}
        )
        context['intervention_delete_url'] = reverse(
            'motion:motion-intervention-delete', kwargs={'pk': motion.pk}
        )

        text_versions = list(
            motion.text_versions.select_related('created_by').order_by('-number')
        )
        context['motion_text_versions'] = text_versions
        context['older_motion_text_versions'] = text_versions[1:] if len(text_versions) > 1 else []
        context['can_add_motion_text_version'] = user_can_add_motion_text_version(
            user, motion
        )
        context['motion_text_version_save_url'] = reverse(
            'motion:motion-text-version-save',
            kwargs={'pk': motion.pk},
        )

        return context


@login_required
@require_POST
def motion_text_version_save_view(request, pk):
    """Save a new append-only motion text/rationale version (draft only)."""
    motion = get_object_or_404(Motion, pk=pk)
    if not user_can_add_motion_text_version(request.user, motion):
        raise PermissionDenied
    text = request.POST.get('text', '')
    rationale = request.POST.get('rationale', '')
    try:
        version = save_motion_text_version(motion, request.user, text, rationale)
    except MotionVersionSaveError as exc:
        messages.error(request, str(exc))
        return redirect('motion:motion-detail', pk=pk)
    if version:
        messages.success(
            request,
            _('Version %(number)s saved.') % {'number': version.number},
        )
    else:
        messages.info(request, _('No changes to save.'))
    return redirect('motion:motion-detail', pk=pk)


class MotionCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """View for creating a new Motion object"""
    model = Motion
    form_class = MotionForm
    template_name = 'motion/motion_form.html'
    success_url = reverse_lazy('motion:motion-list')

    def test_func(self):
        """Allow superuser, motion.create permission, or regular group members."""
        user = self.request.user
        if user.is_superuser or user.has_role_permission('motion.create'):
            return True
        group_ids = _get_user_accessible_group_ids(user)
        if group_ids is not None and len(group_ids) > 0:
            return True
        return False

    def get_form_kwargs(self):
        """Pass user to form for automatic group assignment"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_initial(self):
        """Set initial values based on URL parameters"""
        initial = super().get_initial()
        session_id = self.request.GET.get('session')
        if session_id:
            try:
                session = Session.objects.get(pk=session_id)
                initial['session'] = session.pk
            except Session.DoesNotExist:
                pass
        return initial

    def get_success_url(self):
        """Redirect to session detail page after successful motion creation"""
        if hasattr(self.object, 'session') and self.object.session:
            return reverse('district:session-detail', kwargs={'pk': self.object.session.pk})
        return super().get_success_url()

    def form_valid(self, form):
        """Set submitted_by and display success message"""
        form.instance.submitted_by = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, f"Motion '{form.instance.title}' created successfully.")
        return response


class MotionUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """View for updating an existing Motion object"""
    model = Motion
    form_class = MotionForm
    template_name = 'motion/motion_form.html'
    success_url = reverse_lazy('motion:motion-list')

    def test_func(self):
        """Allow superuser, motion.edit permission, or regular group members for motions of their group."""
        user = self.request.user
        if user.is_superuser or user.has_role_permission('motion.edit'):
            return True
        motion_pk = self.kwargs.get('pk')
        if motion_pk is None:
            return False
        try:
            motion_pk = int(motion_pk)
        except (TypeError, ValueError):
            return False
        group_id = Motion.objects.filter(pk=motion_pk).values_list('group_id', flat=True).first()
        if group_id is None:
            return False
        group_ids = _get_user_accessible_group_ids(user)
        return group_ids is not None and group_id in group_ids

    def get_form_kwargs(self):
        """Pass user to form for automatic group assignment"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_success_url(self):
        """Redirect to motion detail page after successful update"""
        return reverse('motion:motion-detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        """Display success message on form validation"""
        response = super().form_valid(form)
        messages.success(self.request, f"Motion '{form.instance.title}' updated successfully.")
        return response

    def get_context_data(self, **kwargs):
        """Add can_delete_motion for group leaders"""
        context = super().get_context_data(**kwargs)
        motion = self.object
        user = self.request.user
        context['can_delete_motion'] = (
            user.is_superuser
            or (motion.submitted_by == user if motion.submitted_by else False)
            or (motion.group and is_leader_or_deputy_leader(user, motion))
        )
        return context


class MotionDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """View for deleting a Motion object"""
    model = Motion
    template_name = 'motion/motion_confirm_delete.html'
    success_url = reverse_lazy('motion:motion-list')

    def test_func(self):
        """Check if user has permission to delete Motion objects"""
        motion = self.get_object()
        
        # Superusers can delete any motion
        if self.request.user.is_superuser:
            return True
        
        # Users can delete their own motions
        if motion.submitted_by == self.request.user:
            return True
        
        # Group admins can delete motions from their groups
        if motion.group and is_leader_or_deputy_leader(self.request.user, motion):
            return True
        
        return False

    def delete(self, request, *args, **kwargs):
        """Display success message on deletion"""
        motion_obj = self.get_object()
        messages.success(request, f"Motion '{motion_obj.title}' deleted successfully.")
        return super().delete(request, *args, **kwargs)


@login_required
@user_passes_test(is_superuser_or_has_permission('motion.vote'))
def motion_vote_view(request, pk):
    """View for recording party votes on a motion"""
    from district.models import Term, TermSeatDistribution

    motion = get_object_or_404(Motion, pk=pk)

    # Get parties for this motion's session council
    parties = Party.objects.filter(
        district=motion.session.council.district,
        is_active=True
    )

    # Get term and seat distributions for formset validation
    session = motion.session
    term = session.term
    if not term and session.council and session.council.district:
        today = timezone.now().date()
        term = Term.objects.filter(
            start_date__lte=today,
            end_date__gte=today,
            is_active=True
        ).first()
    party_seat_map = {}
    if term:
        seat_distributions = TermSeatDistribution.objects.filter(
            term=term,
            party__district=session.council.district,
            party__is_active=True
        ).select_related('party')
        party_seat_map = {dist.party.pk: dist.seats for dist in seat_distributions}
    parties_with_seats = [p for p in parties if p.pk in party_seat_map] if party_seat_map else list(parties)

    if request.method == 'POST':
        vote_type_form = MotionVoteTypeForm(request.POST, motion=motion)
        formset = MotionVoteFormSetFactory(
            request.POST,
            motion=motion,
            initial=[{'party': p.pk} for p in parties_with_seats],
            party_seat_map=party_seat_map
        )
        if vote_type_form.is_valid() and formset.is_valid():
            new_vote_type = vote_type_form.cleaned_data['vote_type']
            new_vote_name = (vote_type_form.cleaned_data.get('vote_name') or '').strip()
            new_vote_session = vote_type_form.cleaned_data.get('vote_session') or motion.session
            new_committee = vote_type_form.cleaned_data.get('committee')

            total_favor = 0
            total_against = 0
            for form in formset:
                if form.cleaned_data and not form.cleaned_data.get('DELETE', False):
                    party = form.cleaned_data['party']
                    approve_votes = form.cleaned_data.get('approve_votes', 0) or 0
                    reject_votes = form.cleaned_data.get('reject_votes', 0) or 0
                    stance = (form.cleaned_data.get('stance') or '').strip()
                    if not stance:
                        if approve_votes > 0 and reject_votes == 0:
                            stance = 'approve'
                        elif reject_votes > 0 and approve_votes == 0:
                            stance = 'reject'
                        elif approve_votes == 0 and reject_votes == 0:
                            stance = 'mixed'
                        else:
                            stance = 'mixed'
                    total_favor += approve_votes
                    total_against += reject_votes
                    MotionVote.objects.create(
                        motion=motion,
                        party=party,
                        vote_type=new_vote_type,
                        vote_name=new_vote_name,
                        vote_session=new_vote_session,
                        stance=stance,
                        approve_votes=approve_votes,
                        reject_votes=reject_votes,
                        notes=''
                    )

            # Update motion status based on outcome
            if new_vote_type == 'regular':
                if total_favor > total_against:
                    motion.status = 'approved'
                elif total_against > total_favor:
                    motion.status = 'rejected'
                motion.save(update_fields=['status'])
            elif new_vote_type == 'refer_to_committee' and total_favor > total_against and new_committee:
                motion.status = 'refer_to_committee'
                motion.committee = new_committee
                motion.save(update_fields=['status', 'committee'])

            messages.success(request, _("All party votes have been recorded successfully."))
            return redirect('motion:motion-detail', pk=pk)
        else:
            formset = MotionVoteFormSetFactory(
                request.POST,
                motion=motion,
                initial=[{'party': p.pk} for p in parties_with_seats],
                party_seat_map=party_seat_map
            )
    else:
        vote_type_form = MotionVoteTypeForm(motion=motion, initial={
            'vote_type': 'regular',
            'vote_session': motion.session,
        })
        formset = MotionVoteFormSetFactory(
            motion=motion,
            initial=[{'party': p.pk} for p in parties_with_seats],
            party_seat_map=party_seat_map
        )

    # Build forms_with_data for template (party_info: party, max_seats)
    party_data = []
    for party in parties_with_seats:
        party_data.append({
            'party': party,
            'max_seats': party_seat_map.get(party.pk, 0),
        })
    forms_with_data = []
    for i, form in enumerate(formset):
        forms_with_data.append({
            'form': form,
            'party_info': party_data[i] if i < len(party_data) else None,
        })

    return render(request, 'motion/motion_vote.html', {
        'motion': motion,
        'vote_type_form': vote_type_form,
        'formset': formset,
        'forms_with_data': forms_with_data,
        'term': term,
        'party_seat_map': party_seat_map,
    })


@login_required
def motion_comment_view(request, pk):
    """View for adding comments to a motion. Access: superuser, motion.comment, or regular group members of the motion's group."""
    motion = get_object_or_404(Motion, pk=pk)
    user = request.user
    group_ids = _get_user_accessible_group_ids(user)
    can_comment = (
        user.is_superuser
        or user.has_role_permission('motion.comment')
        or (motion.group_id and group_ids is not None and motion.group_id in group_ids)
    )
    if not can_comment:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied

    if request.method == 'POST':
        form = MotionCommentForm(request.POST, motion=motion, author=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your comment has been added.")
            return redirect('motion:motion-detail', pk=pk)
    else:
        form = MotionCommentForm(motion=motion, author=request.user)
    
    return render(request, 'motion/motion_comment.html', {
        'motion': motion,
        'form': form
    })


@login_required
def motion_comment_edit_view(request, motion_pk, comment_pk):
    """Edit a motion comment. Only the comment author can edit. Returns JSON for AJAX."""
    from django.core.exceptions import PermissionDenied
    motion = get_object_or_404(Motion, pk=motion_pk)
    comment = get_object_or_404(MotionComment, pk=comment_pk, motion=motion)
    if comment.author_id != request.user.pk:
        raise PermissionDenied

    if request.method == 'POST':
        form = MotionCommentForm(request.POST, motion=motion, author=request.user, instance=comment)
        if form.is_valid():
            form.save()
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': True,
                    'content': comment.content,
                    'content_html': linebreaks(comment.content),
                    'is_public': comment.is_public,
                })
            messages.success(request, _("Your comment has been updated."))
            return redirect('motion:motion-detail', pk=motion_pk)
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'success': False, 'errors': form.errors}, status=400)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': False}, status=405)

    form = MotionCommentForm(motion=motion, author=request.user, instance=comment)
    return render(request, 'motion/motion_comment_edit.html', {
        'motion': motion,
        'comment': comment,
        'form': form,
    })


@login_required
def motion_comment_delete_view(request, motion_pk, comment_pk):
    """Delete a motion comment. Only the comment author can delete. Returns JSON for AJAX."""
    from django.core.exceptions import PermissionDenied
    motion = get_object_or_404(Motion, pk=motion_pk)
    comment = get_object_or_404(MotionComment, pk=comment_pk, motion=motion)
    if comment.author_id != request.user.pk:
        raise PermissionDenied

    if request.method == 'POST':
        comment.delete()
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'success': True})
        messages.success(request, _("Your comment has been deleted."))
        return redirect('motion:motion-detail', pk=motion_pk)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': False}, status=405)
    return redirect('motion:motion-detail', pk=motion_pk)


@login_required
def motion_attachment_view(request, pk):
    """View for uploading attachments to a motion. Access: superuser, motion.attach, or regular group members of the motion's group."""
    motion = get_object_or_404(Motion, pk=pk)
    user = request.user
    group_ids = _get_user_accessible_group_ids(user)
    can_attach = (
        user.is_superuser
        or user.has_role_permission('motion.attach')
        or (motion.group_id and group_ids is not None and motion.group_id in group_ids)
    )
    if not can_attach:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied

    if request.method == 'POST':
        form = MotionAttachmentForm(request.POST, request.FILES, motion=motion, uploaded_by=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Attachment uploaded successfully.")
            return redirect('motion:motion-detail', pk=pk)
    else:
        form = MotionAttachmentForm(motion=motion, uploaded_by=request.user)
    
    return render(request, 'motion/motion_attachment.html', {
        'motion': motion,
        'form': form
    })


@login_required
@require_POST
def motion_attachment_delete_view(request, motion_pk, pk):
    """Delete a motion attachment (superuser, uploader, or group leader/deputy)."""
    attachment = get_object_or_404(MotionAttachment, pk=pk, motion_id=motion_pk)
    if not user_can_delete_motion_attachment(request.user, attachment):
        raise PermissionDenied
    name = attachment.filename
    if attachment.file:
        attachment.file.delete(save=False)
    attachment.delete()
    messages.success(request, _('Attachment "%(name)s" has been removed.') % {'name': name})
    return redirect('motion:motion-detail', pk=motion_pk)


@login_required
def motion_attachment_download_view(request, motion_pk, pk):
    """Download a motion attachment (same visibility as motion detail)."""
    from main.downloads import serve_uploaded_file

    attachment = get_object_or_404(MotionAttachment, pk=pk, motion_id=motion_pk)
    if not user_can_view_motion(request.user, motion_pk):
        raise PermissionDenied
    return serve_uploaded_file(attachment.file, attachment.filename)


@login_required
def motion_answer_file_download_view(request, motion_pk, pk):
    """Download a motion status answer file (same visibility as motion detail)."""
    from main.downloads import serve_uploaded_file

    answer_file = get_object_or_404(
        MotionStatusAnswerFile.objects.select_related('status_entry'),
        pk=pk,
        status_entry__motion_id=motion_pk,
    )
    if not user_can_view_motion(request.user, motion_pk):
        raise PermissionDenied
    return serve_uploaded_file(answer_file.file, answer_file.filename)


@login_required
def motion_status_change_view(request, pk):
    """View for changing motion status with integrated voting"""
    motion = get_object_or_404(Motion, pk=pk)

    if not can_change_motion_status(request.user, motion):
        messages.error(request, _("You don't have permission to change the status of this motion."))
        return redirect('motion:motion-detail', pk=pk)
    
    # Get parties for this motion's session council
    parties = Party.objects.filter(
        district=motion.session.council.district,
        is_active=True
    )
    
    # Get term and seat distributions for vote validation
    from district.models import Term, TermSeatDistribution
    from django.utils import timezone
    session = motion.session
    term = session.term
    if not term and session.council and session.council.district:
        today = timezone.now().date()
        term = Term.objects.filter(
            start_date__lte=today,
            end_date__gte=today,
            is_active=True,
            district=session.council.district
        ).first()
    
    party_seat_map = {}
    if term:
        seat_distributions = TermSeatDistribution.objects.filter(
            term=term,
            party__district=session.council.district,
            party__is_active=True
        ).select_related('party')
        party_seat_map = {dist.party.pk: dist.seats for dist in seat_distributions}
    
    # Get status from query parameter (required)
    initial_status = request.GET.get('status', None)
    if not initial_status:
        messages.error(request, "Status parameter is required.")
        return redirect('motion:motion-detail', pk=pk)
    
    # Check if votes are required for this status
    requires_votes = initial_status in ['approved', 'rejected', 'refer_to_committee', 'voted_in_committee', 'committee_voted']
    
    if request.method == 'POST':
        # Use the status from query parameter, not from POST data (include FILES for answer file uploads)
        form = MotionStatusForm(request.POST, request.FILES, motion=motion, changed_by=request.user, locked_status=initial_status)
        
        # Only create and validate vote formset if votes are required
        if requires_votes:
            vote_formset = MotionVoteFormSetFactory(
                request.POST,
                motion=motion,
                initial=[{'party': party.pk} for party in parties],
                party_seat_map=party_seat_map
            )
            vote_formset_valid = vote_formset.is_valid()
        else:
            # For statuses that don't require votes, create formset with minimal POST data
            # Only include management form fields to prevent validation errors
            from django.http import QueryDict
            minimal_post = QueryDict(mutable=True)
            # Add management form fields if they exist in POST (to prevent formset errors)
            if 'form-TOTAL_FORMS' in request.POST:
                minimal_post['form-TOTAL_FORMS'] = request.POST.get('form-TOTAL_FORMS', '0')
                minimal_post['form-INITIAL_FORMS'] = request.POST.get('form-INITIAL_FORMS', '0')
                minimal_post['form-MIN_NUM_FORMS'] = request.POST.get('form-MIN_NUM_FORMS', '0')
                minimal_post['form-MAX_NUM_FORMS'] = request.POST.get('form-MAX_NUM_FORMS', '1000')
            vote_formset = MotionVoteFormSetFactory(
                minimal_post,
                motion=motion,
                initial=[{'party': party.pk} for party in parties],
                party_seat_map=party_seat_map
            )
            # Don't validate - votes aren't required for this status
            # Just mark as valid without calling is_valid() which would trigger clean()
            vote_formset_valid = True
        
        # Validate form
        form_valid = form.is_valid()
        
        # Debug logging
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Status change form submission - Form valid: {form_valid}, Vote formset valid: {vote_formset_valid}, Requires votes: {requires_votes}, Status: {initial_status}")
        if not form_valid:
            logger.warning(f"Form validation failed. Errors: {form.errors}")
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")
        if requires_votes and not vote_formset_valid:
            logger.warning(f"Vote formset validation failed. Errors: {vote_formset.non_form_errors()}")
            for error in vote_formset.non_form_errors():
                messages.error(request, f"Votes: {error}")
        
        # Log validation results
        logger.info(f"Validation results - Form valid: {form_valid}, Vote formset valid: {vote_formset_valid}, Requires votes: {requires_votes}")
        
        if form_valid and vote_formset_valid:
            logger.info(f"Form and formset are valid. Proceeding with status change to: {initial_status}")

            result = record_motion_status_change(
                motion=motion,
                initial_status=initial_status,
                changed_by=request.user,
                reason=form.cleaned_data.get('reason', ''),
                committee=form.cleaned_data.get('committee'),
                session=form.cleaned_data.get('session'),
                vote_formset=vote_formset if requires_votes else None,
                answer_files=form.cleaned_data.get('answer_files'),
            )
            new_status = result['new_status']
            motion.refresh_from_db()

            # Create success message
            if new_status == 'refer_no_majority':
                messages.warning(
                    request,
                    _("Referral to committee was rejected – no majority. Votes have been recorded and the motion remains on the agenda.")
                )
            elif requires_votes:
                messages.success(request, f"Motion status changed to '{motion.get_status_display()}' and votes recorded successfully.")
            else:
                messages.success(request, f"Motion status changed to '{motion.get_status_display()}'.")
            
            logger.debug(f"Redirecting to motion detail page for motion {pk}")
            return redirect('motion:motion-detail', pk=pk)
        else:
            # Form is invalid - re-render with errors
            # Get the status display name for the template
            status_display = dict(Motion.STATUS_CHOICES).get(initial_status, initial_status)
            
            # Log detailed error information
            logger.warning(f"Form validation failed. Form errors: {form.errors if not form_valid else 'None'}")
            logger.warning(f"Vote formset errors: {vote_formset.non_form_errors() if requires_votes and not vote_formset_valid else 'N/A'}")
            
            # Show form errors as messages
            if not form_valid:
                logger.warning(f"Form has {len(form.errors)} error fields")
                for field, errors in form.errors.items():
                    for error in errors:
                        logger.warning(f"Form error - {field}: {error}")
                        messages.error(request, f"{field}: {error}")
            # Only show vote formset errors if votes are required
            if requires_votes and not vote_formset_valid:
                for error in vote_formset.non_form_errors():
                    logger.warning(f"Vote formset error: {error}")
                    messages.error(request, f"Votes: {error}")
            
            # Also check for individual form errors in the formset
            # Only show errors for forms that have votes entered (to avoid confusing errors on empty forms)
            if requires_votes:
                for i, vote_form in enumerate(vote_formset):
                    if vote_form.errors:
                        # Check if this form has votes - if not, skip showing errors (it's just an empty form)
                        prefix = vote_form.prefix
                        has_votes = False
                        if request.POST:
                            stance_str = (request.POST.get(f'{prefix}-stance') or '').strip()
                            has_votes = bool(stance_str)
                        
                        # Only show errors if this form has votes (empty forms can have errors but we'll ignore them)
                        if has_votes:
                            logger.warning(f"Vote form {i} errors: {vote_form.errors}")
                            for field, errors in vote_form.errors.items():
                                for error in errors:
                                    messages.error(request, f"Vote form {i+1} - {field}: {error}")
            
            return render(request, 'motion/motion_status_change.html', {
                'motion': motion,
                'form': form,
                'vote_formset': vote_formset,
                'status_display': status_display,
            })
    else:
        # Status must be provided via query parameter
        form = MotionStatusForm(motion=motion, changed_by=request.user, locked_status=initial_status)
        # Create vote formset (will be shown/hidden based on status via JavaScript)
        vote_formset = MotionVoteFormSetFactory(
            motion=motion,
            initial=[{'party': party.pk} for party in parties],
            party_seat_map=party_seat_map
        )
    
    # Get the status display name for the template
    status_display = dict(Motion.STATUS_CHOICES).get(initial_status, initial_status)
    
    return render(request, 'motion/motion_status_change.html', {
        'motion': motion,
        'form': form,
        'status_display': status_display,
        'vote_formset': vote_formset
    })


@login_required
@user_passes_test(lambda u: u.is_superuser)
def motion_status_delete_view(request, motion_pk, status_pk):
    """View for deleting a motion status entry (superuser only)"""
    motion = get_object_or_404(Motion, pk=motion_pk)
    status_entry = get_object_or_404(MotionStatus, pk=status_pk, motion=motion)
    
    if request.method == 'POST':
        status_entry.delete()
        messages.success(request, f"Status entry '{status_entry.get_status_display()}' deleted successfully.")
        return redirect('motion:motion-detail', pk=motion_pk)
    
    return render(request, 'motion/motion_status_confirm_delete.html', {
        'motion': motion,
        'status_entry': status_entry
    })


@login_required
def motion_group_decision_view(request, pk):
    """View for creating group decisions on motions"""
    motion = get_object_or_404(Motion, pk=pk)
    
    # Check if user has permission (superuser, leader, or deputy leader)
    if not (request.user.is_superuser or is_leader_or_deputy_leader(request.user, motion)):
        messages.error(request, "You don't have permission to add group decisions.")
        return redirect('motion:motion-detail', pk=pk)
    
    if request.method == 'POST':
        form = MotionGroupDecisionForm(request.POST, motion=motion, created_by=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Group decision '{form.instance.get_decision_display()}' added successfully.")
            return redirect('motion:motion-detail', pk=pk)
    else:
        form = MotionGroupDecisionForm(motion=motion, created_by=request.user)
    
    return render(request, 'motion/motion_group_decision.html', {
        'motion': motion,
        'form': form
    })


@login_required
@require_POST
def motion_intervention_add_view(request, pk):
    """Add a Wortmeldung (intervention) user to a motion via AJAX."""
    motion = get_object_or_404(Motion, pk=pk)
    if not user_can_edit_interventions(request.user, motion.group):
        return JsonResponse({'success': False, 'error': _('Permission denied.')}, status=403)

    user_id = _parse_intervention_user_id(request)
    if user_id is None:
        return JsonResponse({'success': False, 'error': _('Invalid user.')}, status=400)

    group_member_users = _get_group_member_users(motion.group)
    try:
        target_user = group_member_users.get(pk=user_id)
    except CustomUser.DoesNotExist:
        return JsonResponse({'success': False, 'error': _('User is not a member of this group.')}, status=400)

    if motion.interventions.filter(pk=target_user.pk).exists():
        return JsonResponse({'success': False, 'error': _('User is already listed.')}, status=400)

    motion.interventions.add(target_user)
    return _interventions_response(motion.interventions)


@login_required
@require_POST
def motion_intervention_delete_view(request, pk):
    """Remove a Wortmeldung (intervention) user from a motion via AJAX."""
    motion = get_object_or_404(Motion, pk=pk)
    if not user_can_edit_interventions(request.user, motion.group):
        return JsonResponse({'success': False, 'error': _('Permission denied.')}, status=403)

    user_id = _parse_intervention_user_id(request)
    if user_id is None:
        return JsonResponse({'success': False, 'error': _('Invalid user.')}, status=400)

    motion.interventions.remove(user_id)
    return _interventions_response(motion.interventions)


@login_required
@require_POST
def inquiry_intervention_add_view(request, pk):
    """Add a Wortmeldung (intervention) user to an inquiry via AJAX."""
    inquiry = get_object_or_404(Inquiry, pk=pk)
    if not user_can_edit_interventions(request.user, inquiry.group):
        return JsonResponse({'success': False, 'error': _('Permission denied.')}, status=403)

    user_id = _parse_intervention_user_id(request)
    if user_id is None:
        return JsonResponse({'success': False, 'error': _('Invalid user.')}, status=400)

    group_member_users = _get_group_member_users(inquiry.group)
    try:
        target_user = group_member_users.get(pk=user_id)
    except CustomUser.DoesNotExist:
        return JsonResponse({'success': False, 'error': _('User is not a member of this group.')}, status=400)

    if inquiry.interventions.filter(pk=target_user.pk).exists():
        return JsonResponse({'success': False, 'error': _('User is already listed.')}, status=400)

    inquiry.interventions.add(target_user)
    return _interventions_response(inquiry.interventions)


@login_required
@require_POST
def inquiry_intervention_delete_view(request, pk):
    """Remove a Wortmeldung (intervention) user from an inquiry via AJAX."""
    inquiry = get_object_or_404(Inquiry, pk=pk)
    if not user_can_edit_interventions(request.user, inquiry.group):
        return JsonResponse({'success': False, 'error': _('Permission denied.')}, status=403)

    user_id = _parse_intervention_user_id(request)
    if user_id is None:
        return JsonResponse({'success': False, 'error': _('Invalid user.')}, status=400)

    inquiry.interventions.remove(user_id)
    return _interventions_response(inquiry.interventions)


@login_required
def motion_group_decision_delete_view(request, motion_pk, decision_pk):
    """View for deleting a motion group decision entry (superuser, leader, or deputy leader only)"""
    motion = get_object_or_404(Motion, pk=motion_pk)
    decision_entry = get_object_or_404(MotionGroupDecision, pk=decision_pk, motion=motion)
    
    # Check if user has permission (superuser, leader, or deputy leader)
    if not (request.user.is_superuser or is_leader_or_deputy_leader(request.user, motion)):
        messages.error(request, "You don't have permission to delete group decisions.")
        return redirect('motion:motion-detail', pk=motion_pk)
    
    if request.method == 'POST':
        decision_entry.delete()
        messages.success(request, f"Group decision '{decision_entry.get_decision_display()}' deleted successfully.")
        return redirect('motion:motion-detail', pk=motion_pk)
    
    return render(request, 'motion/motion_group_decision_confirm_delete.html', {
        'motion': motion,
        'decision_entry': decision_entry
    })


@login_required
@user_passes_test(is_superuser_or_has_permission('motion.vote'))
def motion_vote_delete_view(request, motion_pk, vote_type, vote_name_encoded):
    """View for deleting a vote round (all votes with the same vote_type and vote_name)"""
    from urllib.parse import unquote
    from django.utils.translation import gettext_lazy as _
    
    motion = get_object_or_404(Motion, pk=motion_pk)
    
    # Decode vote_name from URL (or use 'default' if empty)
    vote_name = unquote(vote_name_encoded) if vote_name_encoded != 'default' else ''
    
    if request.method == 'POST':
        # Get all votes for this round
        round_filter = {'motion': motion, 'vote_type': vote_type}
        if vote_name:
            round_filter['vote_name'] = vote_name
        else:
            round_filter['vote_name'] = ''
        
        votes_to_delete = MotionVote.objects.filter(**round_filter)
        votes_count = votes_to_delete.count()
        
        if votes_count == 0:
            messages.error(request, _("No votes found to delete."))
            return redirect('motion:motion-detail', pk=motion_pk)
        
        # Delete all votes in this round
        votes_to_delete.delete()
        
        messages.success(request, _("Vote round deleted successfully. %(count)d vote(s) removed.") % {'count': votes_count})
        return redirect('motion:motion-detail', pk=motion_pk)
    
    # GET request - show confirmation page
    round_filter = {'motion': motion, 'vote_type': vote_type}
    if vote_name:
        round_filter['vote_name'] = vote_name
    else:
        round_filter['vote_name'] = ''
    
    votes_in_round = MotionVote.objects.filter(**round_filter).select_related('party').order_by('party__name')
    
    if votes_in_round.count() == 0:
        messages.error(request, _("No votes found for this round."))
        return redirect('motion:motion-detail', pk=motion_pk)
    
    # Calculate round statistics
    total_approve = sum(vote.approve_votes for vote in votes_in_round)
    total_reject = sum(vote.reject_votes for vote in votes_in_round)
    
    return render(request, 'motion/motion_vote_confirm_delete.html', {
        'motion': motion,
        'vote_type': vote_type,
        'vote_name': vote_name,
        'votes': votes_in_round,
        'votes_count': votes_in_round.count(),
        'total_approve': total_approve,
        'total_reject': total_reject,
    })


@login_required
@user_passes_test(is_superuser_or_has_permission('motion.vote'))
def motion_vote_edit_view(request, motion_pk, vote_type, vote_name_encoded):
    """View for editing a vote round (all votes with the same vote_type and vote_name)"""
    from urllib.parse import unquote
    from django.utils.translation import gettext_lazy as _
    from django.utils import timezone
    from district.models import Term, TermSeatDistribution, Party, Session, Committee
    import logging
    logger = logging.getLogger(__name__)
    
    motion = get_object_or_404(Motion, pk=motion_pk)
    
    # Decode vote_name from URL (or use 'default' if empty)
    vote_name = unquote(vote_name_encoded) if vote_name_encoded != 'default' else ''
    
    # Get existing votes for this round
    round_filter = {'motion': motion, 'vote_type': vote_type}
    if vote_name:
        round_filter['vote_name'] = vote_name
    else:
        round_filter['vote_name'] = ''
    
    existing_votes = MotionVote.objects.filter(**round_filter).select_related('party').order_by('party__name')
    
    if existing_votes.count() == 0:
        messages.error(request, _("No votes found for this round."))
        return redirect('motion:motion-detail', pk=motion_pk)
    
    # Get term and seat distributions
    session = motion.session
    term = session.term
    
    if not term and session.council and session.council.district:
        today = timezone.now().date()
        term = Term.objects.filter(
            start_date__lte=today,
            end_date__gte=today,
            is_active=True
        ).first()
    
    if not term:
        messages.error(request, _("No active term found for this session. Please ensure the session has a term assigned."))
        return redirect('motion:motion-detail', pk=motion_pk)
    
    parties = Party.objects.filter(
        district=session.council.district,
        is_active=True
    ).order_by('name')
    
    seat_distributions = TermSeatDistribution.objects.filter(
        term=term,
        party__in=parties
    ).select_related('party')
    
    party_seat_map = {dist.party.pk: dist.seats for dist in seat_distributions}
    parties = [p for p in parties if p.pk in party_seat_map]
    
    if request.method == 'POST':
        vote_type_form = MotionVoteTypeForm(request.POST, motion=motion)
        
        # Prepare initial data for formset from existing votes
        initial_data = []
        for party in parties:
            existing_vote = existing_votes.filter(party=party).first()
            if existing_vote:
                initial_data.append({
                    'party': party.pk,
                    'approve_votes': existing_vote.approve_votes,
                    'reject_votes': existing_vote.reject_votes,
                    'notes': existing_vote.notes,
                })
            else:
                initial_data.append({'party': party.pk})
        
        formset = MotionVoteFormSetFactory(
            request.POST,
            motion=motion,
            initial=initial_data,
            vote_type=request.POST.get('vote_type', vote_type),
            party_seat_map=party_seat_map
        )
        
        if vote_type_form.is_valid() and formset.is_valid():
            new_vote_type = vote_type_form.cleaned_data['vote_type']
            new_vote_name = vote_type_form.cleaned_data.get('vote_name', '').strip()
            new_vote_session = vote_type_form.cleaned_data.get('vote_session') or motion.session
            new_committee = vote_type_form.cleaned_data.get('committee')
            
            # Update or create votes for each party
            votes_updated = 0
            for form in formset:
                if form.cleaned_data and not form.cleaned_data.get('DELETE', False):
                    party = form.cleaned_data['party']
                    approve_votes = form.cleaned_data.get('approve_votes', 0) or 0
                    reject_votes = form.cleaned_data.get('reject_votes', 0) or 0
                    notes = form.cleaned_data.get('notes', '')
                    
                    # Get or create vote for this party in this round
                    vote, created = MotionVote.objects.update_or_create(
                        motion=motion,
                        party=party,
                        vote_type=new_vote_type,
                        vote_name=new_vote_name or '',
                        defaults={
                            'vote_session': new_vote_session,
                            'approve_votes': approve_votes,
                            'reject_votes': reject_votes,
                            'notes': notes,
                        }
                    )
                    votes_updated += 1
                    logger.debug(f"Vote {'created' if created else 'updated'} for party {party.name}: approve={approve_votes}, reject={reject_votes}")
            
            # Delete votes for parties that are no longer in the formset or have been removed
            # (This handles cases where a party was removed from the council)
            current_party_ids = {form.cleaned_data['party'].pk for form in formset if form.cleaned_data and not form.cleaned_data.get('DELETE', False)}
            votes_to_delete = existing_votes.exclude(party_id__in=current_party_ids)
            deleted_count = votes_to_delete.count()
            if deleted_count > 0:
                votes_to_delete.delete()
                logger.debug(f"Deleted {deleted_count} votes for parties no longer in the formset")
            
            # Recalculate totals and outcome for the updated round
            updated_round_filter = {'motion': motion, 'vote_type': new_vote_type}
            if new_vote_name:
                updated_round_filter['vote_name'] = new_vote_name
            else:
                updated_round_filter['vote_name'] = ''
            
            round_votes = MotionVote.objects.filter(**updated_round_filter)
            
            total_favor = sum(vote.approve_votes for vote in round_votes)
            total_against = sum(vote.reject_votes for vote in round_votes)
            
            # Calculate outcome
            if new_vote_type == 'regular':
                if total_favor > total_against:
                    outcome = 'adopted'
                elif total_against > total_favor:
                    outcome = 'rejected'
                else:
                    outcome = 'tie'
            elif new_vote_type == 'refer_to_committee':
                if total_favor > total_against:
                    outcome = 'referred'
                else:
                    outcome = 'not_referred'
            else:
                outcome = ''
            
            # Update totals and outcome for all votes in this round
            round_votes.update(
                total_favor=total_favor,
                total_against=total_against,
                outcome=outcome
            )
            
            messages.success(request, _("Vote round updated successfully. %(count)d vote(s) updated.") % {'count': votes_updated})
            return redirect('motion:motion-detail', pk=motion_pk)
        else:
            # Form validation failed
            if not vote_type_form.is_valid():
                for field, errors in vote_type_form.errors.items():
                    for error in errors:
                        messages.error(request, f"Vote Type Form - {field}: {error}")
            if not formset.is_valid():
                for error in formset.non_form_errors():
                    messages.error(request, f"Formset Error: {error}")
    else:
        # GET request - prepare forms with existing data
        # Get first vote to determine initial values
        first_vote = existing_votes.first()
        
        vote_type_form = MotionVoteTypeForm(motion=motion, initial={
            'vote_type': vote_type,
            'vote_name': vote_name,
            'vote_session': first_vote.vote_session if first_vote and first_vote.vote_session else motion.session,
        })
        
        # Prepare initial data for formset from existing votes
        initial_data = []
        for party in parties:
            existing_vote = existing_votes.filter(party=party).first()
            if existing_vote:
                initial_data.append({
                    'party': party.pk,
                    'approve_votes': existing_vote.approve_votes,
                    'reject_votes': existing_vote.reject_votes,
                    'notes': existing_vote.notes,
                })
            else:
                initial_data.append({'party': party.pk})
        
        formset = MotionVoteFormSetFactory(
            motion=motion,
            initial=initial_data,
            vote_type=vote_type,
            party_seat_map=party_seat_map
        )
    
    # Prepare party data with seat information for template
    party_data = []
    for party in parties:
        max_seats = party_seat_map.get(party.pk, 0)
        existing_vote = existing_votes.filter(party=party).first()
        
        party_data.append({
            'party': party,
            'max_seats': max_seats,
            'existing_vote': existing_vote
        })
    
    # Create a combined list for the template
    forms_with_data = []
    for i, form in enumerate(formset):
        if i < len(party_data):
            forms_with_data.append({
                'form': form,
                'party_info': party_data[i]
            })
        else:
            forms_with_data.append({
                'form': form,
                'party_info': None
            })
    
    return render(request, 'motion/motion_vote.html', {
        'motion': motion,
        'vote_type_form': vote_type_form,
        'formset': formset,
        'forms_with_data': forms_with_data,
        'term': term,
        'party_seat_map': party_seat_map,
        'is_edit': True,
        'vote_type': vote_type,
        'vote_name': vote_name,
    })


class MotionExportPDFView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    """View for exporting motion information as PDF"""
    model = Motion
    context_object_name = 'motion'
    template_name = 'motion/motion_export_pdf.html'

    def test_func(self):
        """Allow superuser, motion.view permission, or regular group members for motions of their group."""
        return user_can_view_motion(self.request.user, self.kwargs.get('pk'))

    def get_context_data(self, **kwargs):
        """Add additional context data"""
        context = super().get_context_data(**kwargs)
        # Get votes for this motion (party-based votes)
        votes = self.object.votes.all().select_related('party', 'status').order_by('party__name')
        context['votes'] = votes
        
        # Calculate vote statistics
        total_approve = sum(vote.approve_votes for vote in votes)
        total_reject = sum(vote.reject_votes for vote in votes)
        total_cast = total_approve + total_reject
        
        context['vote_stats'] = {
            'approve': total_approve,
            'reject': total_reject,
            'total_cast': total_cast,
            'parties_voted': len(set(vote.party for vote in votes)),
            'total': votes.count(),
        }
        
        # Get comments for this motion
        context['comments'] = self.object.comments.filter(is_public=True).select_related('author').order_by('created_at')
        # Get attachments for this motion
        context['attachments'] = self.object.attachments.all().order_by('uploaded_at')
        
        # Prepare parties with logo paths for PDF generation
        # Order parties by seat count in the council (if available)
        from django.utils import timezone
        from district.models import Term, TermSeatDistribution
        
        parties_with_logos = []
        party_seat_map = {}
        
        # Get the council from the motion's session
        council = None
        if self.object.session and self.object.session.council:
            council = self.object.session.council
            
            # Get current term and seat distributions
            today = timezone.now().date()
            current_term = Term.objects.filter(
                start_date__lte=today,
                end_date__gte=today,
                is_active=True
            ).first()
            
            if current_term and council.district:
                # Get seat distributions for parties in this council's local
                seat_distributions = TermSeatDistribution.objects.filter(
                    term=current_term,
                    party__district=council.district
                ).select_related('party')
                
                # Create a map of party ID to seat count
                for distribution in seat_distributions:
                    party_seat_map[distribution.party.pk] = distribution.seats
        
        # Get all parties for this motion and sort by seat count (descending)
        parties = list(self.object.parties.all())
        parties.sort(key=lambda p: (-party_seat_map.get(p.pk, 0), p.name))
        
        # Prepare parties with logo paths
        for party in parties:
            party_data = {
                'party': party,
                'logo_name': None
            }
            if party.logo:
                # Store the relative path from MEDIA_ROOT (just the filename/relative path)
                party_data['logo_name'] = party.logo.name
            parties_with_logos.append(party_data)
        
        context['parties_with_logos'] = parties_with_logos
        # Also provide ordered parties list for use in text
        context['ordered_parties'] = parties

        from motion.pdf_export import gruene_footer_label, use_gruene_ci_for_parties

        context['use_gruene_ci'] = use_gruene_ci_for_parties(parties)
        if context['use_gruene_ci']:
            context['gruene_footer_label'] = gruene_footer_label(parties)
            context['document_stoerer_label'] = self.object.get_motion_type_display()

        return context

    def render_to_response(self, context, **response_kwargs):
        """Render PDF response"""
        from django.template.loader import render_to_string
        from django.http import HttpResponse
        from weasyprint import HTML, CSS
        from django.conf import settings
        from motion.pdf_export import GRUENE_CI_CSS, MOTION_NEUTRAL_CSS
        import os
        
        # Render the template to HTML
        html_string = render_to_string(self.template_name, context)
        
        # Create PDF using WeasyPrint
        # Use MEDIA_ROOT as base_url so WeasyPrint can find images via file paths
        css_string = GRUENE_CI_CSS if context.get('use_gruene_ci') else MOTION_NEUTRAL_CSS
        css = CSS(string=css_string)
        
        if settings.MEDIA_ROOT:
            # Use file:// protocol with absolute path for WeasyPrint
            base_url = f"file://{os.path.abspath(settings.MEDIA_ROOT)}/"
        else:
            base_url = None
        
        try:
            html = HTML(string=html_string, base_url=base_url)
            # Generate PDF
            pdf = html.write_pdf(stylesheets=[css])
        except (AttributeError, TypeError) as e:
            # Handle Python 3.13 compatibility issue with WeasyPrint
            # Try without base_url as a workaround
            if 'transform' in str(e) or 'super' in str(e) or 'base_url' in str(e):
                html = HTML(string=html_string)
                pdf = html.write_pdf(stylesheets=[css])
            else:
                raise
        
        # Create response
        # Generate filename: motion_type_motion_title.pdf (with spaces replaced by underscores)
        motion_type = self.object.get_motion_type_display().replace(" ", "_")
        motion_title = self.object.title.replace(" ", "_")
        filename = f"{motion_type}_{motion_title}.pdf"
        
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        
        return response


class InquiryExportPDFView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    """Export inquiry information as PDF (WeasyPrint)."""

    model = Inquiry
    context_object_name = 'inquiry'
    template_name = 'motion/inquiry_export_pdf.html'

    def test_func(self):
        return user_can_view_inquiry(self.request.user, self.kwargs.get('pk'))

    def get_queryset(self):
        return Inquiry.objects.select_related(
            'session', 'session__council', 'group', 'submitted_by'
        ).prefetch_related('parties', 'tags', 'interventions', 'attachments', 'status_history')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        inquiry = self.object
        context['attachments'] = inquiry.attachments.all().order_by('uploaded_at')
        context['status_history'] = inquiry.status_history.prefetch_related(
            'answer_files',
        ).all().order_by('-changed_at')

        from district.models import Term, TermSeatDistribution

        parties_with_logos = []
        party_seat_map = {}
        council = None
        if inquiry.session and inquiry.session.council:
            council = inquiry.session.council
            today = timezone.now().date()
            current_term = Term.objects.filter(
                start_date__lte=today,
                end_date__gte=today,
                is_active=True,
            ).first()
            if current_term and council.district:
                for distribution in TermSeatDistribution.objects.filter(
                    term=current_term,
                    party__district=council.district,
                ).select_related('party'):
                    party_seat_map[distribution.party.pk] = distribution.seats

        parties = list(inquiry.parties.all())
        parties.sort(key=lambda p: (-party_seat_map.get(p.pk, 0), p.name))
        for party in parties:
            parties_with_logos.append({
                'party': party,
                'logo_name': party.logo.name if party.logo else None,
            })
        context['parties_with_logos'] = parties_with_logos
        context['ordered_parties'] = parties

        from motion.pdf_export import gruene_footer_label, use_gruene_ci_for_parties

        context['use_gruene_ci'] = use_gruene_ci_for_parties(parties)
        if context['use_gruene_ci']:
            context['gruene_footer_label'] = gruene_footer_label(parties)
            context['document_stoerer_label'] = 'Anfrage'

        return context

    def render_to_response(self, context, **response_kwargs):
        from django.template.loader import render_to_string
        from django.http import HttpResponse
        from django.conf import settings
        from weasyprint import HTML, CSS
        from motion.pdf_export import GRUENE_CI_CSS, INQUIRY_NEUTRAL_CSS
        import os

        html_string = render_to_string(self.template_name, context)
        css_string = GRUENE_CI_CSS if context.get('use_gruene_ci') else INQUIRY_NEUTRAL_CSS
        css = CSS(string=css_string)

        if settings.MEDIA_ROOT:
            base_url = f"file://{os.path.abspath(settings.MEDIA_ROOT)}/"
        else:
            base_url = None

        try:
            html = HTML(string=html_string, base_url=base_url)
            pdf = html.write_pdf(stylesheets=[css])
        except (AttributeError, TypeError) as e:
            if 'transform' in str(e) or 'super' in str(e) or 'base_url' in str(e):
                html = HTML(string=html_string)
                pdf = html.write_pdf(stylesheets=[css])
            else:
                raise

        safe_title = self.object.title.replace(' ', '_').replace('/', '-')[:80]
        filename = f'Anfrage_{safe_title}.pdf'
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


# Inquiry Views
class InquiryListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """View for listing Inquiry objects"""
    model = Inquiry
    context_object_name = 'inquiries'
    template_name = 'motion/inquiry_list.html'
    paginate_by = 20

    def test_func(self):
        """Allow superuser, motion.view permission, or regular group members (see inquiries of their groups)."""
        user = self.request.user
        if user.is_superuser or user.has_role_permission('motion.view'):
            return True
        group_ids = _get_user_accessible_group_ids(user)
        return group_ids is not None and len(group_ids) > 0

    def get_queryset(self):
        """Filter queryset based on search parameters and access: group members see only their groups' inquiries."""
        user = self.request.user
        base = Inquiry.objects.filter(is_active=True).select_related(
            'session', 'group', 'submitted_by'
        ).prefetch_related('parties', 'tags').order_by('-submitted_date')
        if user.is_superuser or user.has_role_permission('motion.view'):
            queryset = base
        else:
            group_ids = _get_user_accessible_group_ids(user)
            queryset = base.filter(group__pk__in=group_ids) if group_ids else base.none()

        # Get filter form
        filter_form = InquiryFilterForm(self.request.GET)
        
        if filter_form.is_valid():
            # Filter by search query
            search_query = filter_form.cleaned_data.get('search')
            if search_query:
                queryset = queryset.filter(
                    Q(title__icontains=search_query) |
                    Q(file_number__icontains=search_query) |
                    Q(text__icontains=search_query) |
                    Q(group__name__icontains=search_query)
                )

            # Filter by status
            status = filter_form.cleaned_data.get('status')
            if status:
                queryset = queryset.filter(status=status)

            # Filter by session
            session = filter_form.cleaned_data.get('session')
            if session:
                queryset = queryset.filter(session=session)

            # Filter by party
            party = filter_form.cleaned_data.get('party')
            if party:
                queryset = queryset.filter(parties=party)

            # Filter by tags
            tags = filter_form.cleaned_data.get('tags')
            if tags:
                queryset = queryset.filter(tags__in=tags).distinct()

        return queryset

    def get_context_data(self, **kwargs):
        """Add filter form to context"""
        context = super().get_context_data(**kwargs)
        context['filter_form'] = InquiryFilterForm(self.request.GET)

        # Get tag counts for word cloud (from all inquiries, not just filtered)
        from .models import Tag
        from django.db.models import Count
        # Get all tags used in inquiries, with their counts
        tag_counts = Tag.objects.filter(
            inquiries__isnull=False,
            is_active=True
        ).annotate(
            count=Count('inquiries', distinct=True)
        ).order_by('-count', 'name')
        context['tag_counts'] = tag_counts
        
        # Get currently selected tags from GET parameters
        selected_tag_ids = []
        if 'tags' in self.request.GET:
            try:
                selected_tag_ids = [int(tag_id) for tag_id in self.request.GET.getlist('tags')]
            except (ValueError, TypeError):
                pass
        context['selected_tag_ids'] = selected_tag_ids

        # Add user to context for permission checks in template
        context['user'] = self.request.user
        context['pagination_query'] = _pagination_querystring(self.request.GET)

        return context


class InquiryDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    """View for displaying a single Inquiry object"""
    model = Inquiry
    context_object_name = 'inquiry'
    template_name = 'motion/inquiry_detail.html'

    def test_func(self):
        """Allow superuser, motion.view permission, or regular group members for inquiries of their group."""
        return user_can_view_inquiry(self.request.user, self.kwargs.get('pk'))

    def get_queryset(self):
        return Inquiry.objects.prefetch_related(
            'interventions', 'parties', 'group', 'attachments',
            'text_versions__created_by',
        )
    
    def get_context_data(self, **kwargs):
        """Add additional context data"""
        context = super().get_context_data(**kwargs)
        inquiry = self.object
        user = self.request.user

        # Add permission check for status changes
        context['can_change_status'] = can_change_inquiry_status(user, inquiry)

        # Get attachments
        attachments = list(inquiry.attachments.all().order_by('-uploaded_at'))
        context['attachments'] = attachments
        context['inquiry_attachment_delete_ids'] = [
            a.pk for a in attachments if user_can_delete_inquiry_attachment(user, a)
        ]

        # Get status history
        context['status_history'] = inquiry.status_history.prefetch_related('answer_files').all()

        context['can_edit_interventions'] = user_can_edit_interventions(user, inquiry.group)
        context['intervention_candidates'] = _get_intervention_candidates(inquiry.group)
        context['intervention_add_url'] = reverse(
            'inquiry:inquiry-intervention-add', kwargs={'pk': inquiry.pk}
        )
        context['intervention_delete_url'] = reverse(
            'inquiry:inquiry-intervention-delete', kwargs={'pk': inquiry.pk}
        )

        text_versions = list(
            inquiry.text_versions.select_related('created_by').order_by('-number')
        )
        context['inquiry_text_versions'] = text_versions
        context['older_inquiry_text_versions'] = text_versions[1:] if len(text_versions) > 1 else []
        context['can_add_inquiry_text_version'] = user_can_add_inquiry_text_version(
            user, inquiry
        )
        context['inquiry_text_version_save_url'] = reverse(
            'inquiry:inquiry-text-version-save',
            kwargs={'pk': inquiry.pk},
        )
        
        return context


@login_required
@require_POST
def inquiry_text_version_save_view(request, pk):
    """Save a new append-only inquiry text version (draft only)."""
    inquiry = get_object_or_404(Inquiry, pk=pk)
    if not user_can_add_inquiry_text_version(request.user, inquiry):
        raise PermissionDenied
    text = request.POST.get('text', '')
    try:
        version = save_inquiry_text_version(inquiry, request.user, text)
    except InquiryVersionSaveError as exc:
        messages.error(request, str(exc))
        return redirect('inquiry:inquiry-detail', pk=pk)
    if version:
        messages.success(
            request,
            _('Version %(number)s saved.') % {'number': version.number},
        )
    else:
        messages.info(request, _('No changes to save.'))
    return redirect('inquiry:inquiry-detail', pk=pk)


class InquiryCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """View for creating a new Inquiry object"""
    model = Inquiry
    form_class = InquiryForm
    template_name = 'motion/inquiry_form.html'
    success_url = reverse_lazy('inquiry:inquiry-list')

    def test_func(self):
        """Allow superuser, motion.create permission, or regular group members."""
        user = self.request.user
        if user.is_superuser or user.has_role_permission('motion.create'):
            return True
        group_ids = _get_user_accessible_group_ids(user)
        if group_ids is not None and len(group_ids) > 0:
            return True
        return False

    def get_form_kwargs(self):
        """Pass user to form for automatic group assignment"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_initial(self):
        """Set initial values based on URL parameters"""
        initial = super().get_initial()
        session_id = self.request.GET.get('session')
        if session_id:
            try:
                session = Session.objects.get(pk=session_id)
                initial['session'] = session.pk
            except Session.DoesNotExist:
                pass
        return initial

    def get_success_url(self):
        """Redirect to session detail page after successful inquiry creation"""
        if hasattr(self.object, 'session') and self.object.session:
            return reverse('district:session-detail', kwargs={'pk': self.object.session.pk})
        return super().get_success_url()

    def form_valid(self, form):
        """Set submitted_by and display success message"""
        form.instance.submitted_by = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, f"Inquiry '{form.instance.title}' created successfully.")
        return response


class InquiryUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """View for updating an existing Inquiry object"""
    model = Inquiry
    form_class = InquiryForm
    template_name = 'motion/inquiry_form.html'
    success_url = reverse_lazy('inquiry:inquiry-list')

    def test_func(self):
        """Allow superuser, motion.edit permission, or regular group members for inquiries of their group."""
        user = self.request.user
        if user.is_superuser or user.has_role_permission('motion.edit'):
            return True
        inquiry_pk = self.kwargs.get('pk')
        if inquiry_pk is None:
            return False
        try:
            inquiry_pk = int(inquiry_pk)
        except (TypeError, ValueError):
            return False
        group_id = Inquiry.objects.filter(pk=inquiry_pk).values_list('group_id', flat=True).first()
        if group_id is None:
            return False
        group_ids = _get_user_accessible_group_ids(user)
        return group_ids is not None and group_id in group_ids

    def get_form_kwargs(self):
        """Pass user to form for automatic group assignment"""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def get_success_url(self):
        """Redirect to inquiry detail page after successful update"""
        return reverse('inquiry:inquiry-detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        """Display success message on form validation"""
        response = super().form_valid(form)
        messages.success(self.request, f"Inquiry '{form.instance.title}' updated successfully.")
        return response

    def get_context_data(self, **kwargs):
        """Add can_delete_inquiry for group leaders"""
        context = super().get_context_data(**kwargs)
        inquiry = self.object
        user = self.request.user
        context['can_delete_inquiry'] = (
            user.is_superuser
            or (inquiry.submitted_by == user if inquiry.submitted_by else False)
            or (inquiry.group and is_leader_or_deputy_leader_of_group(user, inquiry.group))
        )
        return context


class InquiryDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """View for deleting an Inquiry object"""
    model = Inquiry
    template_name = 'motion/inquiry_confirm_delete.html'
    success_url = reverse_lazy('inquiry:inquiry-list')

    def test_func(self):
        """Check if user has permission to delete Inquiry objects"""
        inquiry = self.get_object()
        
        # Superusers can delete any inquiry
        if self.request.user.is_superuser:
            return True
        
        # Users can delete their own inquiries
        if inquiry.submitted_by == self.request.user:
            return True
        
        # Group admins can delete inquiries from their groups
        if inquiry.group:
            from group.models import GroupMember
            from user.models import Role
            
            try:
                leader_role = Role.objects.get(name='Leader')
                deputy_leader_role = Role.objects.get(name='Deputy Leader')
                
                membership = GroupMember.objects.filter(
                    user=self.request.user,
                    group=inquiry.group,
                    is_active=True,
                    roles__in=[leader_role, deputy_leader_role]
                ).first()
                
                if membership:
                    return True
            except Role.DoesNotExist:
                pass
        
        return False

    def delete(self, request, *args, **kwargs):
        """Display success message on deletion"""
        inquiry_obj = self.get_object()
        messages.success(request, f"Inquiry '{inquiry_obj.title}' deleted successfully.")
        return super().delete(request, *args, **kwargs)


@login_required
def inquiry_attachment_view(request, pk):
    """View for uploading attachments to an inquiry. Access: superuser, motion.attach, or regular group members of the inquiry's group."""
    inquiry = get_object_or_404(Inquiry, pk=pk)
    user = request.user
    group_ids = _get_user_accessible_group_ids(user)
    can_attach = (
        user.is_superuser
        or user.has_role_permission('motion.attach')
        or (inquiry.group_id and group_ids is not None and inquiry.group_id in group_ids)
    )
    if not can_attach:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied

    if request.method == 'POST':
        form = InquiryAttachmentForm(request.POST, request.FILES, inquiry=inquiry, uploaded_by=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Attachment uploaded successfully.")
            return redirect('inquiry:inquiry-detail', pk=pk)
    else:
        form = InquiryAttachmentForm(inquiry=inquiry, uploaded_by=request.user)
    
    return render(request, 'motion/inquiry_attachment.html', {
        'inquiry': inquiry,
        'form': form
    })


@login_required
@require_POST
def inquiry_attachment_delete_view(request, inquiry_pk, pk):
    """Delete an inquiry attachment (superuser, uploader, or group leader/deputy)."""
    attachment = get_object_or_404(InquiryAttachment, pk=pk, inquiry_id=inquiry_pk)
    if not user_can_delete_inquiry_attachment(request.user, attachment):
        raise PermissionDenied
    name = attachment.filename
    if attachment.file:
        attachment.file.delete(save=False)
    attachment.delete()
    messages.success(request, _('Attachment "%(name)s" has been removed.') % {'name': name})
    return redirect('inquiry:inquiry-detail', pk=inquiry_pk)


@login_required
def inquiry_attachment_download_view(request, inquiry_pk, pk):
    """Download an inquiry attachment (same visibility as inquiry detail)."""
    from main.downloads import serve_uploaded_file

    attachment = get_object_or_404(InquiryAttachment, pk=pk, inquiry_id=inquiry_pk)
    if not user_can_view_inquiry(request.user, inquiry_pk):
        raise PermissionDenied
    return serve_uploaded_file(attachment.file, attachment.filename)


@login_required
def inquiry_answer_file_download_view(request, inquiry_pk, pk):
    """Download an inquiry status answer file (same visibility as inquiry detail)."""
    from main.downloads import serve_uploaded_file

    answer_file = get_object_or_404(
        InquiryStatusAnswerFile.objects.select_related('status_entry'),
        pk=pk,
        status_entry__inquiry_id=inquiry_pk,
    )
    if not user_can_view_inquiry(request.user, inquiry_pk):
        raise PermissionDenied
    return serve_uploaded_file(answer_file.file, answer_file.filename)


@login_required
def inquiry_status_change_view(request, pk):
    """View for changing inquiry status"""
    inquiry = get_object_or_404(Inquiry, pk=pk)
    
    # Check permissions
    if not can_change_inquiry_status(request.user, inquiry):
        messages.error(request, "You don't have permission to change the status of this inquiry.")
        return redirect('inquiry:inquiry-detail', pk=pk)
    
    if request.method == 'POST':
        form = InquiryStatusForm(
            request.POST,
            request.FILES,
            inquiry=inquiry,
            changed_by=request.user,
        )
        
        if form.is_valid():
            # Get the new status
            new_status = form.cleaned_data['status']
            reason = form.cleaned_data['reason']
            committee = form.cleaned_data.get('committee')
            
            # Set attributes for the save method to use
            inquiry._status_changed_by = request.user
            inquiry._status_change_reason = reason
            inquiry._status_committee = committee
            
            # Update the inquiry status
            inquiry.status = new_status
            
            # Save the inquiry (this will trigger the save method which creates the status history entry)
            inquiry.save()

            if new_status == 'answered':
                status_entry = inquiry.status_history.first()
                answer_files = form.cleaned_data.get('answer_files', [])
                if status_entry and answer_files:
                    _save_inquiry_status_answer_files(status_entry, answer_files)
            
            messages.success(request, f"Inquiry status changed to '{inquiry.get_status_display()}'.")
            return redirect('inquiry:inquiry-detail', pk=pk)
    else:
        form = InquiryStatusForm(inquiry=inquiry, changed_by=request.user)
    
    return render(request, 'motion/inquiry_status_change.html', {
        'inquiry': inquiry,
        'form': form
    })


@login_required
@user_passes_test(lambda u: u.is_superuser)
def inquiry_status_delete_view(request, inquiry_pk, status_pk):
    """View for deleting an inquiry status entry (superuser only)"""
    inquiry = get_object_or_404(Inquiry, pk=inquiry_pk)
    status_entry = get_object_or_404(InquiryStatus, pk=status_pk, inquiry=inquiry)
    
    if request.method == 'POST':
        status_entry.delete()
        messages.success(request, "Status entry deleted successfully.")
        return redirect('inquiry:inquiry-detail', pk=inquiry_pk)
    
    return render(request, 'motion/inquiry_status_confirm_delete.html', {
        'inquiry': inquiry,
        'status_entry': status_entry
    })
