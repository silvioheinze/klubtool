from django import forms
from django.db import models
from django.contrib.auth import get_user_model
from django.forms import inlineformset_factory, BaseInlineFormSet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
import bleach
from .models import (
    Group, GroupMember, MembershipPeriod, GroupMeeting, GroupEvent,
    AgendaItem, MinuteItem, GroupMeetingAttachment,
)
from district.models import Party
from user.models import Role

# Allowed HTML for minute item rich text description (sanitized on save)
MINUTE_DESCRIPTION_ALLOWED_TAGS = ['p', 'br', 'strong', 'b', 'em', 'i', 'u', 'ul', 'ol', 'li', 'a', 'span', 'div']
MINUTE_DESCRIPTION_ALLOWED_ATTRS = {'a': ['href', 'title'], 'span': ['class'], 'div': ['class']}

User = get_user_model()

class GroupForm(forms.ModelForm):
    """Form for creating and editing groups"""
    class Meta:
        model = Group
        fields = ['name', 'party', 'calendar_badge_name']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'party': forms.Select(attrs={'class': 'form-select'}),
            'calendar_badge_name': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, district_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['party'].queryset = Party.objects.filter(is_active=True)
        occupied = Group.objects.all()
        if self.instance.pk:
            occupied = occupied.exclude(pk=self.instance.pk)
        occupied_district_ids = occupied.exclude(
            party__district_id__isnull=True
        ).values_list('party__district_id', flat=True)
        self.fields['party'].queryset = self.fields['party'].queryset.exclude(
            district_id__in=occupied_district_ids
        )
        if district_id is not None:
            self.fields['party'].queryset = self.fields['party'].queryset.filter(district_id=district_id)
            parties = self.fields['party'].queryset
            if parties.count() == 1 and not self.instance.pk:
                self.initial.setdefault('party', parties.first().pk)

    def clean_party(self):
        party = self.cleaned_data.get('party')
        if not party or not party.district_id:
            return party
        qs = Group.objects.filter(party__district_id=party.district_id)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(_('Each district can have only one political group.'))
        return party

class GroupFilterForm(forms.Form):
    """Form for filtering groups"""
    name = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Search by name'}))
    party = forms.ModelChoiceField(queryset=Party.objects.all(), required=False, widget=forms.Select(attrs={'class': 'form-select'}))
    is_active = forms.ChoiceField(choices=[('', 'All'), ('True', 'Active'), ('False', 'Inactive')], required=False, widget=forms.Select(attrs={'class': 'form-select'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter parties to only show active ones
        self.fields['party'].queryset = Party.objects.filter(is_active=True)

class GroupMemberForm(forms.ModelForm):
    """Form for creating and editing group memberships"""

    is_mitarbeiterin = forms.BooleanField(
        required=False,
        label=_('Mitarbeiterin'),
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    is_group_admin = forms.BooleanField(
        required=False,
        label=_('Group Admin'),
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = GroupMember
        fields = ['user', 'group', 'notes']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-select'}),
            'group': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['user'].queryset = self.fields['user'].queryset.filter(is_active=True)
        self.fields['group'].queryset = self.fields['group'].queryset.filter(is_active=True)
        if self.instance and self.instance.pk:
            self.fields['is_mitarbeiterin'].initial = self.instance.has_role('Mitarbeiterin')
            self.fields['is_group_admin'].initial = self.instance.has_role('Group Admin')

    def apply_additional_roles(self, member):
        """Apply Mitarbeiterin and Group Admin flags to the member's roles."""
        for role_name, field_name in (
            ('Mitarbeiterin', 'is_mitarbeiterin'),
            ('Group Admin', 'is_group_admin'),
        ):
            role, _ = Role.objects.get_or_create(
                name=role_name,
                defaults={'description': f'{role_name} role', 'is_active': True},
            )
            if self.cleaned_data.get(field_name):
                member.roles.add(role)
            else:
                member.roles.remove(role)


class MembershipPeriodForm(forms.ModelForm):
    """Form for a single membership period."""

    class Meta:
        model = MembershipPeriod
        fields = ['role', 'start_date', 'end_date']
        widgets = {
            'role': forms.Select(attrs={'class': 'form-select'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }
        labels = {
            'role': _('Role'),
            'start_date': _('Start date'),
            'end_date': _('End date'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['end_date'].required = False
        self.fields['end_date'].help_text = _('Leave empty if the member is currently active.')


class BaseMembershipPeriodFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        open_count = 0
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get('DELETE'):
                continue
            if form.cleaned_data.get('end_date') is None:
                open_count += 1
        if open_count > 1:
            raise forms.ValidationError(_("Only one active membership period is allowed."))


MembershipPeriodFormSet = inlineformset_factory(
    GroupMember,
    MembershipPeriod,
    form=MembershipPeriodForm,
    formset=BaseMembershipPeriodFormSet,
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=True,
)


class GroupInviteForm(forms.Form):
    """Form for inviting a new member by email (sends signup link)"""
    email = forms.EmailField(
        label=_("Email address"),
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': _('Enter email address')}),
        help_text=_("The person will receive an email with a link to create an account.")
    )


class GroupMemberFilterForm(forms.Form):
    """Form for filtering group members"""
    user = forms.ModelChoiceField(queryset=User.objects.all(), required=False, widget=forms.Select(attrs={'class': 'form-select'}))
    group = forms.ModelChoiceField(queryset=Group.objects.all(), required=False, widget=forms.Select(attrs={'class': 'form-select'}))
    role = forms.ModelChoiceField(queryset=Role.objects.all(), required=False, widget=forms.Select(attrs={'class': 'form-select'}))
    is_active = forms.ChoiceField(choices=[('', 'All'), ('True', 'Active'), ('False', 'Inactive')], required=False, widget=forms.Select(attrs={'class': 'form-select'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter to only show active users and groups
        self.fields['user'].queryset = User.objects.filter(is_active=True)
        self.fields['group'].queryset = Group.objects.filter(is_active=True)
        # Filter to only show active roles
        self.fields['role'].queryset = Role.objects.filter(is_active=True)


class GroupEventForm(forms.ModelForm):
    """Form for creating and editing group (party) events"""
    class Meta:
        model = GroupEvent
        fields = ['title', 'scheduled_date', 'location', 'description', 'group']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'scheduled_date': forms.DateTimeInput(
                attrs={'class': 'form-control', 'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        self.can_manage_event = kwargs.pop('can_manage_event', False)
        super().__init__(*args, **kwargs)
        self.fields['scheduled_date'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']
        group_id = self.initial.get('group') or self.data.get('group')
        if not group_id and self.instance and self.instance.pk:
            group_id = self.instance.group_id
        if group_id:
            self.fields['group'].widget = forms.HiddenInput()
            self.fields['group'].initial = group_id
        self.fields['group'].queryset = Group.objects.filter(is_active=True)

        if self.can_manage_event:
            group = None
            if self.instance and self.instance.pk:
                group = self.instance.group
            elif group_id:
                group = Group.objects.filter(pk=group_id).first()
            if group:
                self.fields['invited_members_only'] = forms.BooleanField(
                    required=False,
                    initial=getattr(self.instance, 'invited_members_only', False),
                    label=_('Restrict visibility to selected members'),
                    help_text=_('Only selected members will see this event. Others will not see it. Group managers and leaders always see all events.'),
                    widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
                )
                self.fields['invited_members'] = forms.ModelMultipleChoiceField(
                    queryset=group.members.filter(is_active=True).select_related('user').order_by('user__last_name', 'user__first_name'),
                    required=False,
                    widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
                    label=_('Members who can see this event'),
                    help_text=_('Select the members who should be able to see this event when visibility is restricted.'),
                )
                if self.instance and self.instance.pk:
                    self.fields['invited_members'].initial = self.instance.invited_members.all()

    def clean_scheduled_date(self):
        value = self.cleaned_data.get('scheduled_date')
        if value and timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value

    def save(self, commit=True):
        if self.can_manage_event and 'invited_members_only' in self.cleaned_data:
            self.instance.invited_members_only = self.cleaned_data['invited_members_only']
        instance = super().save(commit=commit)
        if self.can_manage_event and 'invited_members' in self.cleaned_data and commit:
            instance.invited_members.set(self.cleaned_data['invited_members'])
        return instance


class GroupMeetingForm(forms.ModelForm):
    """Form for creating and editing group meetings"""

    STATUS_CHOICES = [
        ('scheduled', _('Scheduled')),
        ('invited', _('Invited')),
        ('completed', _('Completed')),
        ('cancelled', _('Cancelled')),
    ]

    class Meta:
        model = GroupMeeting
        fields = ['title', 'scheduled_date', 'location', 'description', 'status', 'group']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'scheduled_date': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Ensure scheduled_date displays and parses as YYYY-MM-DDTHH:MM for datetime-local input
        self.fields['scheduled_date'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']
        # On create: hide title (set in save() as "Klubsitzung" + date)
        if not self.instance.pk and 'title' in self.fields:
            del self.fields['title']
        if not self.instance.pk and 'status' in self.fields:
            del self.fields['status']
        elif 'status' in self.fields:
            self.fields['status'].choices = self.STATUS_CHOICES
        if 'title' in self.fields:
            self.fields['title'].label = _('Title')
            self.fields['title'].help_text = _(
                'Title (set automatically on create: Klubsitzung + date)'
            )
        if 'scheduled_date' in self.fields:
            self.fields['scheduled_date'].label = _('Date and time')
            self.fields['scheduled_date'].help_text = _('When the meeting will take place')
        if 'location' in self.fields:
            self.fields['location'].label = _('Location')
            self.fields['location'].help_text = _('Where the meeting will take place')
        if 'description' in self.fields:
            self.fields['description'].label = _('Description')
            self.fields['description'].help_text = _('Agenda or additional details')
        if 'status' in self.fields:
            self.fields['status'].label = _('Status')
            self.fields['status'].help_text = _('Current status of the meeting')
        # Set the group field as hidden if editing or provided in initial/data
        group_id = self.initial.get('group') or self.data.get('group')
        if self.instance.pk:
            self.fields['group'].widget = forms.HiddenInput()
            if self.instance.group_id:
                self.fields['group'].initial = self.instance.group_id
        elif group_id:
            self.fields['group'].widget = forms.HiddenInput()
            self.fields['group'].initial = group_id
        else:
            self.fields['group'].widget = forms.Select(attrs={'class': 'form-select'})

        # Filter groups to only show active ones
        self.fields['group'].queryset = Group.objects.filter(is_active=True)

    def clean_scheduled_date(self):
        """Ensure scheduled_date is timezone-aware to avoid DateTimeField warnings."""
        value = self.cleaned_data.get('scheduled_date')
        if value and timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value

    def save(self, commit=True):
        if not self.instance.pk:
            scheduled_date = self.cleaned_data.get('scheduled_date')
            if scheduled_date:
                self.instance.title = f"Klubsitzung {scheduled_date.strftime('%d.%m.%Y')}"
        return super().save(commit=commit)


class AgendaItemForm(forms.ModelForm):
    """Form for creating and editing agenda items"""
    class Meta:
        model = AgendaItem
        fields = ['title', 'description', 'parent_item', 'order']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'parent_item': forms.Select(attrs={'class': 'form-select'}),
            'order': forms.NumberInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        self.meeting = kwargs.pop('meeting', None)
        super().__init__(*args, **kwargs)
        
        if self.meeting:
            # Filter parent items to only show items from the same meeting
            self.fields['parent_item'].queryset = AgendaItem.objects.filter(
                meeting=self.meeting, 
                is_active=True
            ).exclude(pk=self.instance.pk if self.instance.pk else None)
            
            # Set initial order to be the next available order
            if not self.instance.pk:
                max_order = AgendaItem.objects.filter(meeting=self.meeting).aggregate(
                    max_order=models.Max('order')
                )['max_order'] or 0
                self.fields['order'].initial = max_order + 1
        else:
            self.fields['parent_item'].queryset = AgendaItem.objects.none()
    
    def clean(self):
        """Add custom validation and debugging"""
        cleaned_data = super().clean()
        
        # Debug logging
        import logging
        logger = logging.getLogger(__name__)
        logger.debug(f"AgendaItemForm clean - meeting: {self.meeting}")
        logger.debug(f"AgendaItemForm clean - cleaned_data: {cleaned_data}")
        logger.debug(f"AgendaItemForm clean - form data: {self.data}")
        
        return cleaned_data


class MinuteItemForm(forms.ModelForm):
    """Form for creating and editing minute items (title and description only; order is auto-set)."""
    class Meta:
        model = MinuteItem
        fields = ['title', 'description']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        self.meeting = kwargs.pop('meeting', None)
        super().__init__(*args, **kwargs)

    def clean_description(self):
        """Sanitize rich text HTML before saving."""
        value = self.cleaned_data.get('description') or ''
        return bleach.clean(
            value,
            tags=MINUTE_DESCRIPTION_ALLOWED_TAGS,
            attributes=MINUTE_DESCRIPTION_ALLOWED_ATTRS,
            strip=True,
        )


class GroupMeetingAttachmentForm(forms.ModelForm):
    """Form for uploading attachments to group meetings."""

    class Meta:
        model = GroupMeetingAttachment
        fields = ['file', 'file_type', 'description']
        widgets = {
            'file': forms.FileInput(attrs={'class': 'form-control'}),
            'file_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        self.meeting = kwargs.pop('meeting', None)
        self.uploaded_by = kwargs.pop('uploaded_by', None)
        super().__init__(*args, **kwargs)

    def clean_file(self):
        file = self.cleaned_data.get('file')
        if file:
            if file.size > 50 * 1024 * 1024:
                raise forms.ValidationError(_("File size must be under 50MB."))
            import os
            allowed_extensions = [
                '.pdf', '.doc', '.docx', '.txt', '.jpg', '.jpeg', '.png', '.gif',
                '.xls', '.xlsx', '.ppt', '.pptx',
            ]
            ext = os.path.splitext(file.name)[1].lower()
            if ext not in allowed_extensions:
                raise forms.ValidationError(
                    _("File type not allowed. Allowed types: %(types)s")
                    % {'types': ', '.join(allowed_extensions)}
                )
        return file

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.meeting:
            instance.meeting = self.meeting
        if self.uploaded_by:
            instance.uploaded_by = self.uploaded_by
        if instance.file:
            import os
            instance.filename = os.path.basename(instance.file.name)
        if commit:
            instance.save()
        return instance
