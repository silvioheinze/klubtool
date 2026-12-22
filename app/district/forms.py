from django import forms
from django.core.exceptions import ValidationError as ModelValidationError
from django.forms import inlineformset_factory, BaseInlineFormSet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from .models import (
    District, Council, Committee, CommitteeMeeting, CommitteeMeetingAttachment,
    CommitteeMember, CommitteeMembershipPeriod, CommitteeParticipationSubstitute, Session, Term, Party,
    TermSeatDistribution, SessionAttachment, DistrictEvent, DistrictEventAttachment,
    DistrictEventTag,
)


class DistrictEventTagsField(forms.CharField):
    """Comma-separated district event keywords."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': _('Enter tags separated by commas (e.g., environment, budget, housing)'),
        }))
        kwargs.setdefault('required', False)
        kwargs.setdefault('label', _('Tags'))
        super().__init__(*args, **kwargs)

    def to_python(self, value):
        if not value:
            return []
        return [name.strip() for name in str(value).split(',') if name.strip()]

    def prepare_value(self, value):
        if not value:
            return ''
        if isinstance(value, str):
            return value
        if hasattr(value, 'all'):
            return ', '.join(tag.name for tag in value.all())
        if isinstance(value, list):
            if value and hasattr(value[0], 'name'):
                return ', '.join(tag.name for tag in value)
            return ', '.join(str(v) for v in value)
        return ''


class DistrictForm(forms.ModelForm):
    """Form for creating and editing District objects"""

    council_name = forms.CharField(
        max_length=200,
        required=False,
        label=_('Council Name'),
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    council_calendar_badge_name = forms.CharField(
        max_length=80,
        required=False,
        label=_('Calendar badge name'),
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    
    class Meta:
        model = District
        fields = ['name', 'code', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.include_council_fields = bool(self.instance and self.instance.pk)
        if self.include_council_fields:
            council = getattr(self.instance, 'council', None)
            if council:
                self.fields['council_name'].initial = council.name
                self.fields['council_calendar_badge_name'].initial = council.calendar_badge_name
            self.fields['council_name'].required = True
        else:
            self.fields.pop('council_name')
            self.fields.pop('council_calendar_badge_name')
        if self.is_bound:
            for name, field in self.fields.items():
                if self.errors.get(name):
                    css = field.widget.attrs.get('class', '')
                    if 'is-invalid' not in css.split():
                        field.widget.attrs['class'] = f'{css} is-invalid'.strip()

    def clean_code(self):
        """Ensure code is uppercase and contains only letters and numbers"""
        code = self.cleaned_data.get('code')
        if code:
            code = code.upper()
            if not code.isalnum():
                raise forms.ValidationError(_("Code must contain only letters and numbers."))
        return code

    def save(self, commit=True):
        district = super().save(commit=commit)
        if commit and self.include_council_fields:
            council, _created = Council.objects.get_or_create(
                district=district,
                defaults={
                    'name': self.cleaned_data.get('council_name') or f'Council of {district.name}',
                    'is_active': True,
                },
            )
            council.name = self.cleaned_data['council_name']
            council.calendar_badge_name = self.cleaned_data.get('council_calendar_badge_name', '')
            council.save()
        return district


class DistrictFilterForm(forms.Form):
    """Form for filtering District objects"""
    name = forms.CharField(required=False, widget=forms.TextInput(attrs={'placeholder': 'Search by name'}))
    code = forms.CharField(required=False, widget=forms.TextInput(attrs={'placeholder': 'Search by code'}))
    is_active = forms.ChoiceField(
        choices=[('', 'All'), ('True', 'Active'), ('False', 'Inactive')],
        required=False,
        initial=''
    )


class CouncilNameForm(forms.ModelForm):
    """Form for editing only the council name"""
    
    class Meta:
        model = Council
        fields = ['name']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
        }


class CouncilForm(forms.ModelForm):
    """Form for creating and editing Council objects"""
    
    class Meta:
        model = Council
        fields = ['name', 'district', 'calendar_badge_name']
        widgets = {
            'district': forms.Select(attrs={'class': 'form-select'}),
            'calendar_badge_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': ''}),
        }


class CouncilFilterForm(forms.Form):
    """Form for filtering Council objects"""
    name = forms.CharField(required=False, widget=forms.TextInput(attrs={'placeholder': 'Search by name'}))
    district = forms.ModelChoiceField(
        queryset=District.objects.filter(is_active=True),
        required=False,
        empty_label="All Districts",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    is_active = forms.ChoiceField(
        choices=[('', 'All'), ('True', 'Active'), ('False', 'Inactive')],
        required=False,
        initial=''
    )


class TermForm(forms.ModelForm):
    """Form for creating and editing Term objects"""
    
    class Meta:
        model = Term
        fields = ['name', 'start_date', 'end_date', 'total_seats', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'total_seats': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Ensure date fields are formatted correctly for HTML5 date inputs
        if self.instance and self.instance.pk:
            if self.instance.start_date:
                self.fields['start_date'].widget.attrs['value'] = self.instance.start_date.strftime('%Y-%m-%d')
            if self.instance.end_date:
                self.fields['end_date'].widget.attrs['value'] = self.instance.end_date.strftime('%Y-%m-%d')

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        
        if start_date and end_date and start_date >= end_date:
            raise forms.ValidationError(_("End date must be after start date."))

        total_seats = cleaned_data.get('total_seats')
        if self.instance.pk and total_seats is not None:
            allocated = self.instance.allocated_seats
            if total_seats < allocated:
                raise forms.ValidationError(
                    _("Total seats cannot be less than already allocated seats (%(allocated)s).")
                    % {'allocated': allocated}
                )

        return cleaned_data


class TermFilterForm(forms.Form):
    """Form for filtering Term objects"""
    name = forms.CharField(required=False, widget=forms.TextInput(attrs={'placeholder': 'Search by name'}))
    is_active = forms.ChoiceField(
        choices=[('', 'All'), ('True', 'Active'), ('False', 'Inactive')],
        required=False,
        initial=''
    )


class PartyForm(forms.ModelForm):
    """Form for creating and editing Party objects"""
    
    class Meta:
        model = Party
        fields = ['name', 'short_name', 'district', 'description', 'color', 'logo']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'short_name': forms.TextInput(attrs={'class': 'form-control'}),
            'district': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'color': forms.TextInput(attrs={'class': 'form-control', 'type': 'color'}),
            'logo': forms.FileInput(attrs={'class': 'form-control'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter locals to only show active ones
        self.fields['district'].queryset = District.objects.filter(is_active=True)
        
        # Set initial local if provided in URL
        district_id = self.initial.get('district') or self.data.get('district')
        if district_id:
            try:
                district_obj = District.objects.get(pk=district_id)
                self.fields['district'].initial = district_obj.pk
                # Don't hide the field - let template handle display
            except District.DoesNotExist:
                pass


class PartyFilterForm(forms.Form):
    """Form for filtering Party objects"""
    name = forms.CharField(required=False, widget=forms.TextInput(attrs={'placeholder': 'Search by name'}))
    district = forms.ModelChoiceField(
        queryset=District.objects.filter(is_active=True),
        required=False,
        empty_label="All Districts",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    is_active = forms.ChoiceField(
        choices=[('', 'All'), ('True', 'Active'), ('False', 'Inactive')],
        required=False,
        initial=''
    )


class TermSeatDistributionForm(forms.ModelForm):
    """Form for creating and editing TermSeatDistribution objects"""
    
    class Meta:
        model = TermSeatDistribution
        fields = ['term', 'party', 'seats']
        widgets = {
            'term': forms.Select(attrs={'class': 'form-select'}),
            'party': forms.Select(attrs={'class': 'form-select'}),
            'seats': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter terms to only show active ones
        self.fields['term'].queryset = Term.objects.filter(is_active=True)
        # Filter parties to only show active ones
        self.fields['party'].queryset = Party.objects.filter(is_active=True)
        
        # Set initial term if provided in URL
        term_id = self.initial.get('term') or self.data.get('term')
        if term_id:
            try:
                term = Term.objects.get(pk=term_id)
                self.fields['term'].initial = term.pk
                # Hide the term field when it's pre-set
                self.fields['term'].widget = forms.HiddenInput()
            except Term.DoesNotExist:
                pass

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data:
            return cleaned_data
        instance = self.instance or TermSeatDistribution()
        if not instance.pk:
            instance.term = cleaned_data.get('term')
            instance.party = cleaned_data.get('party')
        instance.seats = cleaned_data.get('seats', 0)
        try:
            instance.clean()
        except ModelValidationError as e:
            raise forms.ValidationError(e.messages)
        return cleaned_data


class SessionForm(forms.ModelForm):
    """Form for creating and editing Session objects"""
    
    class Meta:
        model = Session
        fields = ['title', 'council', 'committee', 'term', 'session_type', 'status', 'scheduled_date', 'location', 'agenda', 'minutes', 'notes']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'council': forms.Select(attrs={'class': 'form-select'}),
            'committee': forms.Select(attrs={'class': 'form-select'}),
            'term': forms.Select(attrs={'class': 'form-select'}),
            'session_type': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'scheduled_date': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'}, format='%Y-%m-%dT%H:%M'),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'agenda': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'minutes': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter councils and terms
        self.fields['council'].queryset = Council.objects.filter(is_active=True)
        self.fields['committee'].queryset = Committee.objects.filter(is_active=True)
        self.fields['term'].queryset = Term.objects.filter(is_active=True).order_by('-start_date')
        
        if not self.instance.pk:
            # On create: hide title (set in save()); hide council and term (auto-set)
            if 'title' in self.fields:
                del self.fields['title']
            # Council: from URL/initial if provided, else first active council
            council_id = self.initial.get('council') or (self.data.get('council') if self.data else None)
            if council_id:
                try:
                    council = Council.objects.get(pk=council_id)
                    self.fields['council'].initial = council
                    self.fields['committee'].queryset = Committee.objects.filter(council=council, is_active=True)
                except Council.DoesNotExist:
                    council = Council.objects.filter(is_active=True).first()
                    self.fields['council'].initial = council
            else:
                council = Council.objects.filter(is_active=True).first()
                self.fields['council'].initial = council
            if council:
                self.fields['committee'].queryset = Committee.objects.filter(council=council, is_active=True)
            # Term: latest (most recent) active term
            latest_term = Term.objects.filter(is_active=True).order_by('-start_date').first()
            if latest_term:
                self.fields['term'].initial = latest_term
            # Status: set to 'scheduled' on create and hide
            self.fields['status'].initial = 'scheduled'
            self.fields['status'].widget = forms.HiddenInput()
            # Hide council and term on create
            self.fields['council'].widget = forms.HiddenInput()
            self.fields['term'].widget = forms.HiddenInput()
        else:
            # On edit: if instance has council, filter committees
            if self.instance.council:
                self.fields['committee'].queryset = Committee.objects.filter(
                    council=self.instance.council, is_active=True
                )

    def clean_scheduled_date(self):
        """Ensure scheduled_date is timezone-aware to avoid DateTimeField warnings."""
        value = self.cleaned_data.get('scheduled_date')
        if value and timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value

    def save(self, commit=True):
        if not self.instance.pk:
            council = self.cleaned_data.get('council')
            scheduled_date = self.cleaned_data.get('scheduled_date')
            if council and scheduled_date:
                self.instance.title = f"Bezirksvertretungssitzung {scheduled_date.strftime('%d.%m.%Y')}"
        return super().save(commit=commit)


class SessionFilterForm(forms.Form):
    """Form for filtering sessions in the session list view"""
    search = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Search by title, location, or notes'
        })
    )
    session_type = forms.ChoiceField(
        choices=[('', 'All Types')] + Session.SESSION_TYPE_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    status = forms.ChoiceField(
        choices=[('', 'All Statuses')] + Session.STATUS_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    council = forms.ModelChoiceField(
        queryset=Council.objects.filter(is_active=True),
        required=False,
        empty_label="All Councils",
        widget=forms.Select(attrs={'class': 'form-select'})
    )


class CommitteeForm(forms.ModelForm):
    """Form for creating and editing Committee objects"""
    
    class Meta:
        model = Committee
        fields = ['name', 'abbreviation', 'council', 'term', 'committee_type', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'abbreviation': forms.TextInput(attrs={'class': 'form-control', 'maxlength': '20'}),
            'council': forms.Select(attrs={'class': 'form-select'}),
            'term': forms.Select(attrs={'class': 'form-select'}),
            'committee_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        # On create: auto-select the last (most recent) term before super() so initial is used
        instance = kwargs.get('instance')
        if instance is None or getattr(instance, 'pk', None) is None:
            initial = kwargs.get('initial') or {}
            if 'term' not in initial and not (kwargs.get('data') and 'term' in kwargs.get('data')):
                last_term = Term.objects.filter(is_active=True).order_by('-start_date').first()
                if last_term:
                    initial = dict(initial)
                    initial['term'] = last_term
                    kwargs['initial'] = initial
        super().__init__(*args, **kwargs)
        # Filter councils to only show active ones
        self.fields['council'].queryset = Council.objects.filter(is_active=True)
        # Filter terms to show active ones, ordered by start_date descending (most recent first)
        self.fields['term'].queryset = Term.objects.filter(is_active=True).order_by('-start_date')
        self.fields['term'].required = False
        
        # Set initial council if provided in URL
        council_id = self.initial.get('council') or self.data.get('council')
        if council_id:
            try:
                council = Council.objects.get(pk=council_id)
                self.fields['council'].initial = council
                # Hide the council field when it's pre-set
                self.fields['council'].widget = forms.HiddenInput()
            except Council.DoesNotExist:
                pass


class CommitteeFilterForm(forms.Form):
    """Form for filtering committees in the committee list view"""
    search = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Search by name, chairperson, or description'
        })
    )
    committee_type = forms.ChoiceField(
        choices=[('', 'All Types')] + Committee.COMMITTEE_TYPE_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    council = forms.ModelChoiceField(
        queryset=Council.objects.filter(is_active=True),
        required=False,
        empty_label="All Councils",
        widget=forms.Select(attrs={'class': 'form-select'})
    )


class CommitteeMemberForm(forms.ModelForm):
    """Form for creating and editing CommitteeMember objects"""
    
    class Meta:
        model = CommitteeMember
        fields = ['committee', 'user', 'role', 'joined_date', 'notes']
        widgets = {
            'committee': forms.Select(attrs={'class': 'form-select'}),
            'user': forms.Select(attrs={'class': 'form-select'}),
            'role': forms.Select(attrs={'class': 'form-select'}),
            'joined_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Ensure joined_date displays and parses as YYYY-MM-DD for HTML5 date input
        self.fields['joined_date'].input_formats = ['%Y-%m-%d']
        # Filter committees to only show active ones
        self.fields['committee'].queryset = Committee.objects.filter(is_active=True)
        
        # Filter users to only show active ones from groups linked to the committee's local
        from django.contrib.auth import get_user_model
        from group.models import GroupMember, Group
        User = get_user_model()
        
        # Show first name, last name and email in the user dropdown (not username)
        def user_label(obj):
            name = f"{obj.first_name or ''} {obj.last_name or ''}".strip()
            display = name or obj.username
            return f"{display} ({obj.email})" if obj.email else display
        
        self.fields['user'].label_from_instance = user_label
        
        # Get the committee from initial data or form data
        committee_id = self.initial.get('committee') or self.data.get('committee')
        if committee_id:
            try:
                committee = Committee.objects.get(pk=committee_id)
                # Get the local through council
                district_obj = committee.council.district
                # Get all groups for parties in this local
                groups = Group.objects.filter(party__district=district_obj, is_active=True)
                # Get all users who are members of these groups
                user_ids = GroupMember.objects.filter(
                    group__in=groups, 
                    is_active=True
                ).values_list('user_id', flat=True)
                # Exclude users who already have a membership in this committee
                # (when editing, exclude other members so current user stays in the list)
                already_member_ids = CommitteeMember.objects.filter(
                    committee=committee
                ).exclude(pk=self.instance.pk).values_list('user_id', flat=True)
                # Filter users to group members who are not yet in this committee
                self.fields['user'].queryset = User.objects.filter(
                    id__in=user_ids, 
                    is_active=True
                ).exclude(id__in=already_member_ids).order_by('first_name', 'last_name')
                self.fields['committee'].initial = committee
            except Committee.DoesNotExist:
                # Fallback to all active users if committee not found
                self.fields['user'].queryset = User.objects.filter(is_active=True)
        else:
            # If no committee specified, show all active users
            self.fields['user'].queryset = User.objects.filter(is_active=True).order_by('first_name', 'last_name')


class CommitteeMembershipPeriodForm(forms.ModelForm):
    """Form for a single committee membership period."""

    class Meta:
        model = CommitteeMembershipPeriod
        fields = ['start_date', 'end_date']
        widgets = {
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }
        labels = {
            'start_date': _('Start date'),
            'end_date': _('End date'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['end_date'].required = False
        self.fields['end_date'].help_text = _('Leave empty if the member is currently active.')


class BaseCommitteeMembershipPeriodFormSet(BaseInlineFormSet):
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


CommitteeMembershipPeriodFormSet = inlineformset_factory(
    CommitteeMember,
    CommitteeMembershipPeriod,
    form=CommitteeMembershipPeriodForm,
    formset=BaseCommitteeMembershipPeriodFormSet,
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=True,
)


class CommitteeMeetingForm(forms.ModelForm):
    """Form for creating and editing CommitteeMeeting objects. On create, title and is_active are hidden; title is set to committee name + meeting date."""

    class Meta:
        model = CommitteeMeeting
        fields = ['committee', 'title', 'scheduled_date', 'location', 'description', 'status', 'is_active']
        widgets = {
            'committee': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'scheduled_date': forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'}, format='%Y-%m-%dT%H:%M'),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        committee = kwargs.pop('committee', None)
        super().__init__(*args, **kwargs)
        self.fields['committee'].queryset = Committee.objects.filter(is_active=True)
        if committee:
            self.fields['committee'].queryset = Committee.objects.filter(pk=committee.pk)
            self.fields['committee'].initial = committee
            if not self.instance.pk:
                self.initial['committee'] = committee.pk
        # On create: hide title, status, and is_active; they are set in save()
        if not self.instance.pk:
            del self.fields['title']
            del self.fields['status']
            del self.fields['is_active']
        else:
            # On edit: hide title label, remove is_active (always True, not user-editable)
            self.fields['title'].label = ''
            del self.fields['is_active']

    def clean_scheduled_date(self):
        """Ensure scheduled_date is timezone-aware to avoid DateTimeField warnings."""
        value = self.cleaned_data.get('scheduled_date')
        if value and timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value

    def save(self, commit=True):
        if not self.instance.pk:
            committee = self.cleaned_data.get('committee')
            scheduled_date = self.cleaned_data.get('scheduled_date')
            if committee and scheduled_date:
                self.instance.title = f"{committee.name} {scheduled_date.strftime('%d.%m.%Y')}"
            self.instance.status = 'scheduled'
            self.instance.is_active = True
        return super().save(commit=commit)


class CommitteeMemberFilterForm(forms.Form):
    """Form for filtering committee members in the member list view"""
    search = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Search by user name or committee name'
        })
    )
    role = forms.ChoiceField(
        choices=[('', _('All Roles'))] + list(CommitteeMember.ROLE_CHOICES),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    committee = forms.ModelChoiceField(
        queryset=Committee.objects.filter(is_active=True),
        required=False,
        empty_label="All Committees",
        widget=forms.Select(attrs={'class': 'form-select'})
    )


class SessionAttachmentForm(forms.ModelForm):
    """Form for uploading attachments to sessions"""
    
    class Meta:
        model = SessionAttachment
        fields = ['file', 'file_type', 'description']
        widgets = {
            'file': forms.FileInput(attrs={'class': 'form-control'}),
            'file_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }
    
    def __init__(self, *args, **kwargs):
        self.session = kwargs.pop('session', None)
        self.uploaded_by = kwargs.pop('uploaded_by', None)
        super().__init__(*args, **kwargs)
    
    def clean_file(self):
        file = self.cleaned_data.get('file')
        if file:
            # Check file size (max 50MB)
            if file.size > 50 * 1024 * 1024:
                raise forms.ValidationError("File size must be under 50MB.")
            
            # Check file extension
            allowed_extensions = ['.pdf', '.doc', '.docx', '.txt', '.jpg', '.jpeg', '.png', '.gif', '.xls', '.xlsx', '.ppt', '.pptx']
            import os
            ext = os.path.splitext(file.name)[1].lower()
            if ext not in allowed_extensions:
                raise forms.ValidationError(f"File type not allowed. Allowed types: {', '.join(allowed_extensions)}")
        
        return file
    
    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.session:
            instance.session = self.session
        if self.uploaded_by:
            instance.uploaded_by = self.uploaded_by
        
        # Set filename
        if instance.file:
            import os
            instance.filename = os.path.basename(instance.file.name)
        
        if commit:
            instance.save()
        return instance


class SessionInvitationForm(forms.Form):
    """Form for uploading invitation PDF and setting session status to invited"""
    file = forms.FileField(
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf'}),
        help_text="PDF file only"
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2})
    )

    def clean_file(self):
        import os
        file = self.cleaned_data.get('file')
        if file:
            if file.size > 50 * 1024 * 1024:
                raise forms.ValidationError("File size must be under 50MB.")
            ext = os.path.splitext(file.name)[1].lower()
            if ext != '.pdf':
                raise forms.ValidationError("Only PDF files are allowed for the invitation.")
        return file


class SessionMinutesForm(forms.Form):
    """Form for adding or editing session minutes"""
    minutes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 8})
    )


class CommitteeMeetingAttachmentForm(forms.ModelForm):
    """Form for uploading attachments to committee meetings"""

    class Meta:
        model = CommitteeMeetingAttachment
        fields = ['file', 'file_type', 'description']
        widgets = {
            'file': forms.FileInput(attrs={'class': 'form-control'}),
            'file_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        self.committee_meeting = kwargs.pop('committee_meeting', None)
        self.uploaded_by = kwargs.pop('uploaded_by', None)
        super().__init__(*args, **kwargs)

    def clean_file(self):
        file = self.cleaned_data.get('file')
        if file:
            if file.size > 50 * 1024 * 1024:
                raise forms.ValidationError("File size must be under 50MB.")
            import os
            allowed_extensions = ['.pdf', '.doc', '.docx', '.txt', '.jpg', '.jpeg', '.png', '.gif', '.xls', '.xlsx', '.ppt', '.pptx']
            ext = os.path.splitext(file.name)[1].lower()
            if ext not in allowed_extensions:
                raise forms.ValidationError(f"File type not allowed. Allowed types: {', '.join(allowed_extensions)}")
        return file

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.committee_meeting:
            instance.committee_meeting = self.committee_meeting
        if self.uploaded_by:
            instance.uploaded_by = self.uploaded_by
        if instance.file:
            import os
            instance.filename = os.path.basename(instance.file.name)
        if commit:
            instance.save()
        return instance


class CommitteeParticipationSubstituteForm(forms.Form):
    """Form for selecting a substitute member for a committee meeting (for the current user)."""
    substitute_member = forms.ModelChoiceField(
        queryset=CommitteeMember.objects.none(),
        required=False,
        empty_label=_("— None / Clear —"),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label=_("Substitute member"),
    )

    def __init__(self, *args, committee=None, **kwargs):
        super().__init__(*args, **kwargs)
        if committee:
            self.fields['substitute_member'].queryset = (
                committee.members
                .filter(is_active=True, role='substitute_member')
                .order_by('user__last_name', 'user__first_name')
            )
            # Show user full name in dropdown
            def label_from_instance(obj):
                return obj.user.get_full_name() or obj.user.username
            self.fields['substitute_member'].label_from_instance = label_from_instance


class DistrictEventAttachmentForm(forms.ModelForm):
    """Form for uploading attachments to district events."""

    class Meta:
        model = DistrictEventAttachment
        fields = ['file', 'file_type', 'description']
        widgets = {
            'file': forms.FileInput(attrs={'class': 'form-control'}),
            'file_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        self.event = kwargs.pop('event', None)
        self.uploaded_by = kwargs.pop('uploaded_by', None)
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['file'].required = False

    def clean_file(self):
        file = self.cleaned_data.get('file')
        if not file:
            if self.instance.pk:
                return self.instance.file
            raise forms.ValidationError(_("This field is required."))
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
        if self.event:
            instance.event = self.event
        if self.uploaded_by:
            instance.uploaded_by = self.uploaded_by
        if instance.file:
            import os
            instance.filename = os.path.basename(instance.file.name)
        if commit:
            instance.save()
        return instance


class DistrictEventForm(forms.ModelForm):
    """Form for creating and editing district events."""

    tags = DistrictEventTagsField()

    class Meta:
        model = DistrictEvent
        fields = [
            'title', 'scheduled_date', 'end_date', 'location', 'description',
            'external_link', 'district',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'scheduled_date': forms.DateTimeInput(
                attrs={'class': 'form-control', 'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
            'end_date': forms.DateTimeInput(
                attrs={'class': 'form-control', 'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'external_link': forms.URLInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        datetime_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']
        self.fields['scheduled_date'].input_formats = datetime_formats
        self.fields['end_date'].required = False
        self.fields['end_date'].input_formats = datetime_formats
        self.fields['location'].required = False
        district_id = self.initial.get('district') or self.data.get('district')
        if not district_id and self.instance and self.instance.pk:
            district_id = self.instance.district_id
        if district_id:
            self.fields['district'].widget = forms.HiddenInput()
            self.fields['district'].initial = district_id
        self.fields['district'].queryset = District.objects.filter(is_active=True)
        if self.instance and self.instance.pk:
            self.fields['tags'].initial = self.instance.tags.all()

    def _district_for_tags(self):
        district_id = self.cleaned_data.get('district')
        if district_id:
            return district_id
        if self.instance and self.instance.pk:
            return self.instance.district
        initial_district = self.initial.get('district')
        if initial_district:
            if hasattr(initial_district, 'pk'):
                return initial_district
            try:
                return District.objects.get(pk=initial_district)
            except (District.DoesNotExist, TypeError, ValueError):
                pass
        raw = self.data.get('district')
        if raw:
            try:
                return District.objects.get(pk=raw)
            except (District.DoesNotExist, TypeError, ValueError):
                pass
        return None

    def clean_tags(self):
        tag_names = self.cleaned_data.get('tags', [])
        if not tag_names:
            return []
        district = self._district_for_tags()
        if district is None:
            raise forms.ValidationError(_('District is required to set tags.'))
        tag_objects = []
        for tag_name in tag_names:
            tag = DistrictEventTag.objects.filter(
                district=district, name__iexact=tag_name,
            ).first()
            if not tag:
                tag = DistrictEventTag.objects.create(district=district, name=tag_name)
            tag_objects.append(tag)
        return tag_objects

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('scheduled_date')
        end = cleaned.get('end_date')
        if start and end and end <= start:
            self.add_error('end_date', _('End time must be after the start time.'))
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=commit)
        if commit and 'tags' in self.cleaned_data and instance.pk:
            instance.tags.set(self.cleaned_data['tags'])
        return instance
