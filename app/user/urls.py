from django.urls import path, include
from django.shortcuts import redirect

from user.views import (
    AccountDeleteView, SettingsView, SignupPageView,
    UsersUpdateView, UsersListView, RoleListView, RoleCreateView,
    RoleUpdateView, RoleDeleteView, AdminUserCreateView, AdminSettingsView, SystemStatsView,
    send_welcome_email, user_remove_view, user_delete_view, CustomConfirmEmailView,
    calendar_subscription_create,
    magic_link_login_view, resend_email_verification, mcp_token_create,
)


def redirect_password_change(request):
    """Redirect /user/edit/password/ to the correct Allauth password change URL"""
    return redirect('account_change_password')

urlpatterns = [
    # User Management
    path('delete/', AccountDeleteView.as_view(), name='user-delete'),
    path('settings/', SettingsView, name='user-settings'),
    path('settings/resend-verification/', resend_email_verification, name='user-resend-email-verification'),
    path('login/link/<path:token>/', magic_link_login_view, name='user-login-link'),
    path('settings/calendar-subscription/create/', calendar_subscription_create, name='calendar-subscription-create'),
    path('settings/mcp-token/create/', mcp_token_create, name='mcp-token-create'),
    path("signup/", SignupPageView.as_view(), name="user-signup"),
    path('list/', UsersListView.as_view(), name='user-list'),
    path('edit/<int:user_id>/', UsersUpdateView.as_view(), name='user-edit'),
    path('edit/password/', redirect_password_change, name='user-password-change-redirect'),
    path('send-welcome-email/<int:user_id>/', send_welcome_email, name='user-send-welcome-email'),
    path('remove/<int:user_id>/', user_remove_view, name='user-remove'),
    path('delete/<int:user_id>/', user_delete_view, name='user-permanent-delete'),
    
    # Role Management
    path('roles/', RoleListView.as_view(), name='role-list'),
    path('roles/create/', RoleCreateView.as_view(), name='role-create'),
    path('roles/<int:pk>/edit/', RoleUpdateView.as_view(), name='role-edit'),
    path('roles/<int:pk>/delete/', RoleDeleteView.as_view(), name='role-delete'),
    
    # User Management Dashboard
    path('admin-create/', AdminUserCreateView.as_view(), name='admin-user-create'),
    
    # Admin Settings
    path('admin-settings/', AdminSettingsView.as_view(), name='admin-settings'),
    path('system-stats/', SystemStatsView.as_view(), name='system-stats'),
    
    # Custom email confirmation view (override allauth's default - must come before include)
    path('confirm-email/<str:key>/', CustomConfirmEmailView.as_view(), name='account_confirm_email'),
    
    # Allauth URLs
    path("", include("allauth.account.urls")),
]