from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'user'
    
    def ready(self):
        import logging

        import sys

        from django.contrib.auth.signals import user_logged_in
        from django.core.signals import got_request_exception
        from django.db.models.signals import post_save
        from django.dispatch import receiver
        from django.contrib.auth import get_user_model
        from .models import CalendarSubscriptionToken, McpToken

        analytics_logger = logging.getLogger('user.analytics')

        @receiver(user_logged_in)
        def record_login_on_sign_in(sender, request, user, **kwargs):
            from user.analytics import record_login_event

            try:
                record_login_event(user)
            except Exception:
                analytics_logger.exception('Failed to record login event')

        @receiver(got_request_exception)
        def record_error_on_request_exception(sender, request, **kwargs):
            from user.analytics import record_request_error

            exc = sys.exc_info()[1]
            if exc is None:
                return
            try:
                record_request_error(request, exc)
            except Exception:
                analytics_logger.exception('Failed to record request error')

        @receiver(post_save, sender=get_user_model())
        def invalidate_tokens_on_user_deactivation(sender, instance, **kwargs):
            if not instance.is_active:
                CalendarSubscriptionToken.objects.filter(user=instance).update(is_active=False)
                McpToken.objects.filter(user=instance).update(is_active=False)

        from django.contrib import admin
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import User
        from django.contrib.auth.admin import UserAdmin
        from allauth.account.models import EmailAddress
        from .forms import CustomUserCreationForm, CustomUserEditForm
        from .models import Role
        
        CustomUser = get_user_model()
        
        class CustomUserAdmin(UserAdmin):
            add_form = CustomUserCreationForm
            form = CustomUserEditForm
            model = CustomUser
            list_display = [
                "email",
                "username",
                "is_superuser",
            ]
            list_filter = ['is_active', 'is_staff', 'is_superuser']
            fieldsets = (
                (None, {'fields': ('username', 'password')}),
                ('Personal info', {'fields': ('first_name', 'last_name', 'email')}),
                ('Role & Permissions', {'fields': ('role', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
                ('Important dates', {'fields': ('last_login', 'date_joined')}),
            )
            add_fieldsets = (
                (None, {
                    'classes': ('wide',),
                    'fields': ('username', 'email', 'first_name', 'last_name', 'role', 'password1', 'password2'),
                }),
            )
        
        # Unregister the default User model if it's registered
        try:
            admin.site.unregister(User)
        except admin.sites.NotRegistered:
            pass
        
        # Register our custom user model
        try:
            admin.site.register(CustomUser, CustomUserAdmin)
        except admin.sites.AlreadyRegistered:
            pass
        
        # Register Role model
        try:
            admin.site.register(Role)
        except admin.sites.AlreadyRegistered:
            pass
        
        # Unregister the EmailAddress model from admin
        try:
            admin.site.unregister(EmailAddress)
        except admin.sites.NotRegistered:
            pass