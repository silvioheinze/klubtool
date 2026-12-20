import hashlib
import secrets

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _
from auditlog.registry import auditlog
from auditlog.models import AuditlogHistoryField


class SystemSettings(models.Model):
    """Singleton installation settings edited on the admin settings page."""

    admin_contact_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name=_('Name'),
    )
    admin_contact_email = models.EmailField(
        blank=True,
        verbose_name=_('Email'),
    )

    class Meta:
        verbose_name = _('System settings')
        verbose_name_plural = _('System settings')

    def __str__(self):
        return str(_('System settings'))

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        return

    @classmethod
    def load(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def has_admin_contact(self):
        return bool(self.admin_contact_name and self.admin_contact_email)


class Role(models.Model):
    """Role model for role-based access control"""
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    permissions = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def get_permissions(self):
        """Get list of permissions for this role"""
        return self.permissions.get('permissions', [])

    def has_permission(self, permission):
        """Check if role has specific permission"""
        return permission in self.get_permissions()


class CustomUser(AbstractUser):
    history = AuditlogHistoryField()
    
    # Add role field
    role = models.ForeignKey(
        Role, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='users'
    )
    
    # Language preference
    language = models.CharField(
        max_length=10,
        choices=[
            ('en', _('English')),
            ('de', _('German')),
        ],
        default='de',
        help_text=_('Preferred language for the interface')
    )

    # Contact phone (editable by user in settings, shown for group members)
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name=_('Phone'),
        help_text=_('Your phone number for group contact purposes')
    )
    
    # Add related_name to avoid field clashes
    groups = models.ManyToManyField(
        'auth.Group',
        verbose_name='groups',
        blank=True,
        help_text='The groups this user belongs to.',
        related_name='custom_user_set',
        related_query_name='custom_user',
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        verbose_name='user permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        related_name='custom_user_set',
        related_query_name='custom_user',
    )

    class Meta:
        ordering = ['username']

    def __str__(self):
        return f"{self.username} ({self.email})"

    def has_role_permission(self, permission):
        """Check if user has permission through their role"""
        if self.role and self.role.is_active:
            return self.role.has_permission(permission)
        return False

    def get_all_permissions(self):
        """Get all permissions for the user (Django + role-based)"""
        permissions = set()
        
        # Django permissions
        permissions.update(self.get_group_permissions())
        permissions.update(self.get_user_permissions())
        
        # Role-based permissions
        if self.role and self.role.is_active:
            permissions.update(self.role.get_permissions())
        
        return permissions

    def has_any_permission(self, permissions):
        """Check if user has any of the given permissions"""
        user_permissions = self.get_all_permissions()
        return any(perm in user_permissions for perm in permissions)

    def is_group_admin_of(self, group):
        """Check if user is a group admin of a specific group"""
        return group.has_group_admin(self)

    def get_group_admin_groups(self):
        """Get all groups where the user is a group admin"""
        from group.models import Group
        return Group.objects.filter(
            members__user=self,
            members__role='admin',
            members__is_active=True
        )

    def is_group_admin_anywhere(self):
        """Check if user is a group admin of any group"""
        return self.get_group_admin_groups().exists()


def _hash_token(token: str) -> str:
    """Hash a subscription token for storage and lookup."""
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


class CalendarSubscriptionToken(models.Model):
    """Token for calendar subscription feed. Allows unauthenticated access to user's personal calendar via URL."""

    user = models.ForeignKey(
        'user.CustomUser',
        on_delete=models.CASCADE,
        related_name='calendar_subscription_tokens',
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _('Calendar subscription token')
        verbose_name_plural = _('Calendar subscription tokens')

    def __str__(self):
        return f"Calendar subscription for {self.user}"

    @classmethod
    def create_token(cls, user):
        """Create a new token and return (instance, raw_token)."""
        raw = secrets.token_urlsafe(48)
        token_hash = _hash_token(raw)
        inst = cls.objects.create(user=user, token_hash=token_hash)
        return inst, raw

    @classmethod
    def lookup(cls, raw_token):
        """Look up token by raw value. Returns CalendarSubscriptionToken or None."""
        if not raw_token:
            return None
        token_hash = _hash_token(raw_token)
        return cls.objects.filter(
            token_hash=token_hash,
            is_active=True,
        ).select_related('user').first()

    def update_last_used(self):
        """Update last_used_at (call on each subscription fetch)."""
        from django.utils import timezone
        CalendarSubscriptionToken.objects.filter(pk=self.pk).update(last_used_at=timezone.now())


class McpToken(models.Model):
    """Personal bearer token for MCP clients (Cursor, etc.)."""

    user = models.ForeignKey(
        'user.CustomUser',
        on_delete=models.CASCADE,
        related_name='mcp_tokens',
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _('MCP token')
        verbose_name_plural = _('MCP tokens')

    def __str__(self):
        return f"MCP token for {self.user}"

    @classmethod
    def create_token(cls, user):
        """Deactivate existing tokens, create a new one, return (instance, raw_token)."""
        cls.objects.filter(user=user).update(is_active=False)
        raw = secrets.token_urlsafe(48)
        token_hash = _hash_token(raw)
        inst = cls.objects.create(user=user, token_hash=token_hash)
        return inst, raw

    @classmethod
    def lookup(cls, raw_token):
        """Look up token by raw value. Returns McpToken or None."""
        if not raw_token:
            return None
        token_hash = _hash_token(raw_token)
        return cls.objects.filter(
            token_hash=token_hash,
            is_active=True,
        ).select_related('user').first()

    def update_last_used(self):
        from django.utils import timezone
        McpToken.objects.filter(pk=self.pk).update(last_used_at=timezone.now())


class LoginEvent(models.Model):
    """One row per successful login for admin statistics."""

    user = models.ForeignKey(
        'user.CustomUser',
        on_delete=models.CASCADE,
        related_name='login_events',
    )
    logged_in_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _('Login event')
        verbose_name_plural = _('Login events')
        ordering = ['-logged_in_at']

    def __str__(self):
        return f"Login {self.user_id} at {self.logged_in_at}"


class PageView(models.Model):
    """Authenticated page views by URL name for admin statistics."""

    user = models.ForeignKey(
        'user.CustomUser',
        on_delete=models.CASCADE,
        related_name='page_views',
    )
    view_name = models.CharField(max_length=200)
    viewed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _('Page view')
        verbose_name_plural = _('Page views')
        ordering = ['-viewed_at']
        indexes = [
            models.Index(fields=['user', 'view_name', 'viewed_at']),
        ]

    def __str__(self):
        return f"{self.view_name} ({self.user_id})"


class RequestError(models.Model):
    """Unhandled request exception fingerprint for admin statistics."""

    user = models.ForeignKey(
        'user.CustomUser',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='request_errors',
    )
    view_name = models.CharField(max_length=200, blank=True)
    exception_type = models.CharField(max_length=200)
    message = models.CharField(max_length=500, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _('Request error')
        verbose_name_plural = _('Request errors')
        ordering = ['-occurred_at']
        indexes = [
            models.Index(fields=['exception_type', 'view_name', 'occurred_at']),
        ]

    def __str__(self):
        return f"{self.exception_type} at {self.occurred_at}"


# Register models for audit logging
auditlog.register(CustomUser)
auditlog.register(Role)
auditlog.register(SystemSettings)