from django.urls import path
from .views import (
    DocumentationAccountView,
    DocumentationDistrictView,
    DocumentationGroupView,
    DocumentationLeadershipView,
    DocumentationMcpView,
    DocumentationMotionsView,
    DocumentationPageView,
    HelpPageView,
    HomePageView,
    PrivacyPageView,
    personal_calendar_export_ics,
    personal_calendar_export_pdf,
    calendar_subscription_feed,
)

urlpatterns = [
    path("privacy", PrivacyPageView.as_view(), name="privacy"),
    path("documentation", DocumentationPageView.as_view(), name="documentation"),
    path("documentation/account", DocumentationAccountView.as_view(), name="documentation-account"),
    path("documentation/district", DocumentationDistrictView.as_view(), name="documentation-district"),
    path("documentation/motions", DocumentationMotionsView.as_view(), name="documentation-motions"),
    path("documentation/group", DocumentationGroupView.as_view(), name="documentation-group"),
    path("documentation/leadership", DocumentationLeadershipView.as_view(), name="documentation-leadership"),
    path("documentation/mcp", DocumentationMcpView.as_view(), name="documentation-mcp"),
    path("help", HelpPageView.as_view(), name="help"),
    path("", HomePageView.as_view(), name="home"),
    path("calendar/export.ics", personal_calendar_export_ics, name="personal-calendar-export-ics"),
    path("calendar/export.pdf", personal_calendar_export_pdf, name="personal-calendar-export-pdf"),
    path("calendar/subscribe/<str:token>/", calendar_subscription_feed, name="calendar-subscription-feed"),
]