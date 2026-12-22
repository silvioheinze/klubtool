from django.contrib import admin
from django.utils.html import format_html

from main.downloads import build_attachment_download_url
from .models import (
    Tag, Motion, MotionTextVersion, MotionVote, MotionComment, MotionAttachment,
    MotionStatus, MotionStatusAnswerFile, Inquiry, InquiryTextVersion, InquiryStatus,
    InquiryStatusAnswerFile, InquiryAttachment,
)


class MotionTextVersionInline(admin.TabularInline):
    model = MotionTextVersion
    extra = 0
    can_delete = False
    readonly_fields = ['number', 'text', 'rationale', 'created_by', 'created_at']
    ordering = ['-number']

    def has_add_permission(self, request, obj=None):
        return False


class InquiryTextVersionInline(admin.TabularInline):
    model = InquiryTextVersion
    extra = 0
    can_delete = False
    readonly_fields = ['number', 'text', 'created_by', 'created_at']
    ordering = ['-number']

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    """Admin configuration for Tag model"""
    list_display = ['name', 'slug', 'color', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['slug', 'created_at', 'updated_at']
    prepopulated_fields = {'slug': ('name',)}
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'slug', 'color', 'description')
        }),
        ('Status', {
            'fields': ('is_active',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Motion)
class MotionAdmin(admin.ModelAdmin):
    """Admin configuration for Motion model"""
    list_display = [
        'title', 'file_number', 'motion_type', 'status', 'group', 'session',
        'submitted_by', 'submitted_date', 'supporting_parties_count'
    ]
    list_filter = [
        'motion_type', 'status', 'tags', 'group__party__district', 
        'session__council', 'submitted_date', 'is_active'
    ]
    search_fields = ['title', 'file_number', 'text', 'rationale', 'group__name', 'submitted_by__username']
    readonly_fields = [
        'text', 'rationale', 'submitted_date', 'last_modified', 'created_at', 'updated_at',
    ]
    filter_horizontal = ['parties', 'tags']
    date_hierarchy = 'submitted_date'
    inlines = [MotionTextVersionInline]

    fieldsets = (
        ('Basic Information', {
            'fields': ('title', 'file_number', 'text', 'rationale', 'motion_type', 'status'),
            'description': 'Text and rationale reflect the latest version; edit via the web UI.',
        }),
        ('Relationships', {
            'fields': ('session', 'group', 'parties', 'tags')
        }),

        ('Metadata', {
            'fields': ('submitted_by', 'submitted_date', 'last_modified', 'is_active'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def supporting_parties_count(self, obj):
        """Display count of supporting parties"""
        return obj.supporting_parties_count
    supporting_parties_count.short_description = 'Supporting Parties'


@admin.register(MotionVote)
class MotionVoteAdmin(admin.ModelAdmin):
    """Admin configuration for MotionVote model"""
    list_display = ['motion', 'party', 'vote_type', 'vote_name', 'outcome', 'total_favor', 'total_against', 'voted_at']
    list_filter = ['vote_type', 'outcome', 'vote_session']
    search_fields = ['motion__title', 'party__name', 'vote_name']
    readonly_fields = ['total_favor', 'total_against', 'outcome', 'voted_at']
    list_display = ['motion', 'party', 'status', 'get_vote_summary', 'total_votes_cast', 'participation_rate', 'voted_at']
    list_filter = ['voted_at', 'motion__status', 'party__district', 'status__status']
    search_fields = ['motion__title', 'party__name', 'notes']
    readonly_fields = ['voted_at', 'total_votes_cast', 'participation_rate']
    date_hierarchy = 'voted_at'
    
    fieldsets = (
        ('Vote Information', {
            'fields': ('motion', 'party', 'status', 'approve_votes', 'reject_votes')
        }),
        ('Vote Summary', {
            'fields': ('total_votes_cast', 'participation_rate', 'notes'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('voted_at',),
            'classes': ('collapse',)
        }),
    )
    
    def get_vote_summary(self, obj):
        """Display vote summary"""
        return obj.get_vote_summary()
    get_vote_summary.short_description = 'Vote Summary'
    
    def total_votes_cast(self, obj):
        """Display total votes cast"""
        return obj.total_votes_cast
    total_votes_cast.short_description = 'Total Votes Cast'
    
    def participation_rate(self, obj):
        """Display participation rate"""
        return f"{obj.participation_rate:.1f}%"
    participation_rate.short_description = 'Participation Rate'


@admin.register(MotionComment)
class MotionCommentAdmin(admin.ModelAdmin):
    """Admin configuration for MotionComment model"""
    list_display = ['motion', 'author', 'is_public', 'created_at']
    list_filter = ['is_public', 'created_at', 'motion__status']
    search_fields = ['motion__title', 'author__username', 'content']
    readonly_fields = ['created_at', 'updated_at']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('Comment Information', {
            'fields': ('motion', 'author', 'content', 'is_public')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(MotionAttachment)
class MotionAttachmentAdmin(admin.ModelAdmin):
    """Admin configuration for MotionAttachment model"""
    list_display = ['filename', 'motion', 'file_type', 'uploaded_by', 'uploaded_at', 'download_link']
    list_filter = ['file_type', 'uploaded_at', 'motion__status']
    search_fields = ['filename', 'motion__title', 'uploaded_by__username', 'description']
    readonly_fields = ['uploaded_at', 'download_link']
    date_hierarchy = 'uploaded_at'
    
    fieldsets = (
        ('Attachment Information', {
            'fields': ('motion', 'file', 'filename', 'file_type', 'description')
        }),
        ('Upload Information', {
            'fields': ('uploaded_by', 'uploaded_at', 'download_link'),
            'classes': ('collapse',)
        }),
    )

    @admin.display(description='Download')
    def download_link(self, obj):
        if not obj or not obj.pk:
            return '—'
        url = build_attachment_download_url(obj)
        if not url:
            return '—'
        return format_html('<a href="{}">Download</a>', url)


@admin.register(MotionStatus)
class MotionStatusAdmin(admin.ModelAdmin):
    """Admin configuration for MotionStatus model"""
    list_display = ['motion', 'status', 'changed_by', 'changed_at']
    list_filter = ['status', 'changed_at', 'motion__status']
    search_fields = ['motion__title', 'changed_by__username', 'reason']
    readonly_fields = ['changed_at']
    date_hierarchy = 'changed_at'
    
    fieldsets = (
        ('Status Change Information', {
            'fields': ('motion', 'status', 'changed_by', 'reason')
        }),
        ('Timestamps', {
            'fields': ('changed_at',),
            'classes': ('collapse',)
        }),
    )


@admin.register(InquiryStatus)
class InquiryStatusAdmin(admin.ModelAdmin):
    """Admin configuration for InquiryStatus model"""
    list_display = ['inquiry', 'status', 'changed_by', 'changed_at']
    list_filter = ['status', 'changed_at', 'inquiry__status']
    search_fields = ['inquiry__title', 'changed_by__username', 'reason']
    readonly_fields = ['changed_at']
    date_hierarchy = 'changed_at'
    
    fieldsets = (
        ('Status Change Information', {
            'fields': ('inquiry', 'status', 'committee', 'changed_by', 'reason')
        }),
        ('Timestamps', {
            'fields': ('changed_at',),
            'classes': ('collapse',)
        }),
    )


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    """Admin configuration for Inquiry model"""
    list_display = [
        'title', 'file_number', 'status', 'group', 'session',
        'submitted_by', 'submitted_date', 'supporting_parties_count'
    ]
    list_filter = [
        'status', 'tags', 'group__party__district', 
        'session__council', 'submitted_date', 'is_active'
    ]
    search_fields = ['title', 'file_number', 'text', 'answer', 'group__name', 'submitted_by__username']
    readonly_fields = ['text', 'submitted_date', 'last_modified', 'created_at', 'updated_at']
    filter_horizontal = ['parties', 'interventions', 'tags']
    date_hierarchy = 'submitted_date'
    inlines = [InquiryTextVersionInline]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('title', 'file_number', 'text', 'answer', 'status'),
            'description': 'Text reflects the latest version; edit via the web UI.',
        }),
        ('Relationships', {
            'fields': ('session', 'group', 'parties', 'interventions')
        }),
        ('Metadata', {
            'fields': ('submitted_by', 'submitted_date', 'last_modified', 'is_active', 'session_rank'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def supporting_parties_count(self, obj):
        """Display count of supporting parties"""
        return obj.supporting_parties_count
    supporting_parties_count.short_description = 'Supporting Parties'


@admin.register(MotionStatusAnswerFile)
class MotionStatusAnswerFileAdmin(admin.ModelAdmin):
    """Admin configuration for MotionStatusAnswerFile model"""
    list_display = ['filename', 'status_entry', 'uploaded_at', 'download_link']
    list_filter = ['uploaded_at']
    search_fields = ['filename', 'status_entry__motion__title']
    readonly_fields = ['uploaded_at', 'download_link']
    date_hierarchy = 'uploaded_at'

    @admin.display(description='Download')
    def download_link(self, obj):
        if not obj or not obj.pk:
            return '—'
        url = build_attachment_download_url(obj)
        if not url:
            return '—'
        return format_html('<a href="{}">Download</a>', url)


@admin.register(InquiryStatusAnswerFile)
class InquiryStatusAnswerFileAdmin(admin.ModelAdmin):
    """Admin configuration for InquiryStatusAnswerFile model"""
    list_display = ['filename', 'status_entry', 'uploaded_at', 'download_link']
    list_filter = ['uploaded_at']
    search_fields = ['filename', 'status_entry__inquiry__title']
    readonly_fields = ['uploaded_at', 'download_link']
    date_hierarchy = 'uploaded_at'

    @admin.display(description='Download')
    def download_link(self, obj):
        if not obj or not obj.pk:
            return '—'
        url = build_attachment_download_url(obj)
        if not url:
            return '—'
        return format_html('<a href="{}">Download</a>', url)


@admin.register(InquiryAttachment)
class InquiryAttachmentAdmin(admin.ModelAdmin):
    """Admin configuration for InquiryAttachment model"""
    list_display = ['filename', 'inquiry', 'file_type', 'uploaded_by', 'uploaded_at', 'download_link']
    list_filter = ['file_type', 'uploaded_at', 'inquiry__status']
    search_fields = ['filename', 'inquiry__title', 'uploaded_by__username', 'description']
    readonly_fields = ['uploaded_at', 'download_link']
    date_hierarchy = 'uploaded_at'
    
    fieldsets = (
        ('Attachment Information', {
            'fields': ('inquiry', 'file', 'filename', 'file_type', 'description')
        }),
        ('Upload Information', {
            'fields': ('uploaded_by', 'uploaded_at', 'download_link'),
            'classes': ('collapse',)
        }),
    )

    @admin.display(description='Download')
    def download_link(self, obj):
        if not obj or not obj.pk:
            return '—'
        url = build_attachment_download_url(obj)
        if not url:
            return '—'
        return format_html('<a href="{}">Download</a>', url)
