from django.urls import path
from django.views.generic import RedirectView
from .views import (
    DistrictListView, DistrictDetailView, DistrictPartiesListView, DistrictTermsListView,
    DistrictGroupsListView,
    DistrictCreateView, DistrictUpdateView, DistrictDeleteView,
    CouncilDetailView, CouncilCreateView,
    CouncilUpdateView, CouncilDeleteView, CouncilNameUpdateView, CouncilCommitteesExportPDFView,
    council_sessions_partial,
    committee_motions_partial,
    district_events_partial,
    TermListView, TermDetailView, TermCreateView,
    TermDeleteView,
    TermSeatDistributionView,
    term_edit_redirect,
    term_seat_distribution_update_term, term_seat_distribution_save, term_seat_distribution_delete_ajax,
    PartyListView, PartyDetailView, PartyCreateView, PartyUpdateView, PartyDeleteView,
    SessionDetailView, SessionCreateView, SessionUpdateView, SessionDeleteView, SessionExportPDFView, SessionExcuseView, SessionAttachmentView, session_attachment_delete_view, session_attachment_download_view, SessionInvitationUploadView, SessionCancelView, SessionMinutesUpdateView, update_motion_order, update_inquiry_order, update_session_presence, session_export_ics,
    CommitteeListView, CommitteeDetailView, CommitteeCreateView, CommitteeUpdateView, CommitteeDeleteView,
    CommitteeMeetingCreateView, CommitteeMeetingDetailView, CommitteeMeetingUpdateView, CommitteeMeetingDeleteView, CommitteeMeetingSetSubstituteView, committee_meeting_export_ics, CommitteeMeetingAttachmentView, committee_meeting_attachment_download_view,
    CommitteeMemberListView, CommitteeMemberCreateView, CommitteeMemberUpdateView, CommitteeMemberDeleteView,
    CommitteeMembershipHistoryView,
    DistrictEventListView, DistrictEventCreateView, DistrictEventDetailView, DistrictEventUpdateView, DistrictEventDeleteView,
    district_event_attend, district_event_export_ics, DistrictEventAttachmentView,
    DistrictEventAttachmentUpdateView, district_event_attachment_delete_view, district_event_attachment_download_view,
)

app_name = 'district'

urlpatterns = [
    # District URLs
    path('', DistrictListView.as_view(), name='district-list'),
    path('create/', DistrictCreateView.as_view(), name='district-create'),
    path('<int:pk>/', DistrictDetailView.as_view(), name='district-detail'),
    path('<int:pk>/events/partial/', district_events_partial, name='district-events-partial'),
    path('<int:pk>/parties/', DistrictPartiesListView.as_view(), name='district-parties'),
    path('<int:pk>/terms/', DistrictTermsListView.as_view(), name='district-terms'),
    path('<int:pk>/groups/', DistrictGroupsListView.as_view(), name='district-groups'),
    path('<int:pk>/edit/', DistrictUpdateView.as_view(), name='district-edit'),
    path('<int:pk>/delete/', DistrictDeleteView.as_view(), name='district-delete'),
    path('<int:district_pk>/events/', DistrictEventListView.as_view(), name='event-list'),
    path('<int:pk>/events/create/', DistrictEventCreateView.as_view(), name='event-create'),

    # District event URLs
    path('events/<int:pk>/', DistrictEventDetailView.as_view(), name='event-detail'),
    path('events/<int:pk>/attach/', DistrictEventAttachmentView.as_view(), name='event-attach'),
    path('events/<int:event_pk>/attachments/<int:pk>/edit/', DistrictEventAttachmentUpdateView.as_view(), name='event-attachment-edit'),
    path('events/<int:event_pk>/attachments/<int:pk>/delete/', district_event_attachment_delete_view, name='event-attachment-delete'),
    path('events/<int:event_pk>/attachments/<int:pk>/download/', district_event_attachment_download_view, name='event-attachment-download'),
    path('events/<int:pk>/edit/', DistrictEventUpdateView.as_view(), name='event-edit'),
    path('events/<int:pk>/delete/', DistrictEventDeleteView.as_view(), name='event-delete'),
    path('events/<int:pk>/attend/', district_event_attend, name='event-attend'),
    path('events/<int:pk>/export-ics/', district_event_export_ics, name='event-export-ics'),
    
    # Council URLs
    path(
        'councils/',
        RedirectView.as_view(pattern_name='district:district-list', permanent=False),
        name='council-list',
    ),
    path('councils/create/', CouncilCreateView.as_view(), name='council-create'),
    path('councils/<int:pk>/', CouncilDetailView.as_view(), name='council-detail'),
    path('councils/<int:pk>/sessions/partial/', council_sessions_partial, name='council-sessions-partial'),
    path('councils/<int:pk>/edit/', CouncilUpdateView.as_view(), name='council-edit'),
    path('councils/<int:pk>/delete/', CouncilDeleteView.as_view(), name='council-delete'),
    path('councils/<int:pk>/edit-name/', CouncilNameUpdateView.as_view(), name='council-edit-name'),
    path('councils/<int:pk>/committees-export-pdf/', CouncilCommitteesExportPDFView.as_view(), name='council-committees-export-pdf'),
    
    # Term URLs
    path('terms/', TermListView.as_view(), name='term-list'),
    path('terms/create/', TermCreateView.as_view(), name='term-create'),
    path('terms/<int:pk>/', TermDetailView.as_view(), name='term-detail'),
    path('terms/<int:pk>/edit/', term_edit_redirect, name='term-edit'),
    path('terms/<int:pk>/delete/', TermDeleteView.as_view(), name='term-delete'),
    path('terms/<int:pk>/seat-distribution/', TermSeatDistributionView.as_view(), name='term-seat-distribution'),
    path('terms/<int:pk>/seat-distribution/term/', term_seat_distribution_update_term, name='term-seat-distribution-update-term'),
    path('terms/<int:pk>/seat-distribution/save/', term_seat_distribution_save, name='term-seat-distribution-save'),
    path('terms/<int:pk>/seat-distribution/<int:distribution_pk>/delete/', term_seat_distribution_delete_ajax, name='term-seat-distribution-delete-ajax'),
    
    # Party URLs
    path('parties/', PartyListView.as_view(), name='party-list'),
    path('parties/create/', PartyCreateView.as_view(), name='party-create'),
    path('parties/<int:pk>/', PartyDetailView.as_view(), name='party-detail'),
    path('parties/<int:pk>/edit/', PartyUpdateView.as_view(), name='party-edit'),
    path('parties/<int:pk>/delete/', PartyDeleteView.as_view(), name='party-delete'),
    
    # Session URLs
    path('sessions/create/', SessionCreateView.as_view(), name='session-create'),
    path('sessions/<int:pk>/', SessionDetailView.as_view(), name='session-detail'),
    path('sessions/<int:pk>/edit/', SessionUpdateView.as_view(), name='session-edit'),
    path('sessions/<int:pk>/delete/', SessionDeleteView.as_view(), name='session-delete'),
    path('sessions/<int:pk>/export-pdf/', SessionExportPDFView.as_view(), name='session-export-pdf'),
    path('sessions/<int:pk>/export-ics/', session_export_ics, name='session-export-ics'),
    path('sessions/<int:session_pk>/attach/', SessionAttachmentView.as_view(), name='session-attach'),
    path('sessions/<int:session_pk>/attachments/<int:pk>/delete/', session_attachment_delete_view, name='session-attachment-delete'),
    path('sessions/<int:session_pk>/attachments/<int:pk>/download/', session_attachment_download_view, name='session-attachment-download'),
    path('sessions/<int:session_pk>/invitation/', SessionInvitationUploadView.as_view(), name='session-invitation'),
    path('sessions/<int:pk>/cancel/', SessionCancelView.as_view(), name='session-cancel'),
    path('sessions/<int:pk>/excuse/', SessionExcuseView.as_view(), name='session-excuse'),
    path('sessions/<int:session_pk>/minutes/', SessionMinutesUpdateView.as_view(), name='session-minutes'),
    path('sessions/<int:session_pk>/update-motion-order/', update_motion_order, name='session-update-motion-order'),
    path('sessions/<int:session_pk>/update-inquiry-order/', update_inquiry_order, name='session-update-inquiry-order'),
    path('sessions/<int:session_pk>/presence/<int:party_pk>/update/', update_session_presence, name='session-update-presence'),
    
    # Committee URLs
    path('committees/', CommitteeListView.as_view(), name='committee-list'),
    path('committees/create/', CommitteeCreateView.as_view(), name='committee-create'),
    path('committees/<int:pk>/', CommitteeDetailView.as_view(), name='committee-detail'),
    path('committees/<int:pk>/motions/partial/', committee_motions_partial, name='committee-motions-partial'),
    path('committees/<int:pk>/membership-history/', CommitteeMembershipHistoryView.as_view(), name='committee-membership-history'),
    path('committees/<int:pk>/edit/', CommitteeUpdateView.as_view(), name='committee-edit'),
    path('committees/<int:pk>/delete/', CommitteeDeleteView.as_view(), name='committee-delete'),
    path('committees/<int:committee_pk>/meetings/create/', CommitteeMeetingCreateView.as_view(), name='committee-meeting-create'),
    path('committee-meetings/<int:pk>/', CommitteeMeetingDetailView.as_view(), name='committee-meeting-detail'),
    path('committee-meetings/<int:pk>/edit/', CommitteeMeetingUpdateView.as_view(), name='committee-meeting-edit'),
    path('committee-meetings/<int:pk>/delete/', CommitteeMeetingDeleteView.as_view(), name='committee-meeting-delete'),
    path('committee-meetings/<int:pk>/export-ics/', committee_meeting_export_ics, name='committee-meeting-export-ics'),
    path('committee-meetings/<int:pk>/set-substitute/', CommitteeMeetingSetSubstituteView.as_view(), name='committee-meeting-set-substitute'),
    path('committee-meetings/<int:committee_meeting_pk>/attach/', CommitteeMeetingAttachmentView.as_view(), name='committee-meeting-attach'),
    path(
        'committee-meetings/<int:committee_meeting_pk>/attachments/<int:pk>/download/',
        committee_meeting_attachment_download_view,
        name='committee-meeting-attachment-download',
    ),

    # Committee Member URLs
    path('committee-members/', CommitteeMemberListView.as_view(), name='committee-member-list'),
    path('committee-members/create/', CommitteeMemberCreateView.as_view(), name='committee-member-create'),
    path('committee-members/<int:pk>/edit/', CommitteeMemberUpdateView.as_view(), name='committee-member-edit'),
    path('committee-members/<int:pk>/delete/', CommitteeMemberDeleteView.as_view(), name='committee-member-delete'),
]
