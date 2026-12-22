from django.contrib import admin
from .forms import GroupForm
from .models import Group, GroupMember, MembershipPeriod


class MembershipPeriodInline(admin.TabularInline):
    model = MembershipPeriod
    extra = 1
    fields = ['role', 'start_date', 'end_date']


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    form = GroupForm
    list_display = ['name', 'party', 'district', 'member_count', 'is_active', 'created_at']
    list_filter = ['is_active', 'party', 'party__district', 'created_at']
    search_fields = ['name', 'party__name']
    readonly_fields = ['created_at', 'updated_at', 'member_count']
    ordering = ['name']
    fieldsets = (
        ('Basic Information', {'fields': ('name', 'party', 'is_active')}),
        ('Dates', {'fields': ('created_at', 'updated_at'), 'classes': ('collapse',)}),
    )

    def district(self, obj):
        return obj.party.district.name if obj.party and obj.party.district else '-'
    district.short_description = 'District'

    def member_count(self, obj):
        return obj.member_count
    member_count.short_description = 'Members'

@admin.register(GroupMember)
class GroupMemberAdmin(admin.ModelAdmin):
    list_display = ['user', 'group', 'get_roles_display', 'joined_date', 'is_active', 'created_at']
    list_filter = ['is_active', 'roles', 'group', 'group__party', 'joined_date', 'created_at']
    search_fields = ['user__username', 'user__email', 'user__first_name', 'user__last_name', 'group__name']
    readonly_fields = ['created_at', 'updated_at']
    ordering = ['-joined_date']
    inlines = [MembershipPeriodInline]
    fieldsets = (
        ('Membership', {'fields': ('user', 'group', 'roles', 'is_active')}),
        ('Dates', {'fields': ('joined_date', 'created_at', 'updated_at'), 'classes': ('collapse',)}),
        ('Notes', {'fields': ('notes',), 'classes': ('collapse',)}),
    )

    def get_roles_display(self, obj):
        return obj.get_roles_display()
    get_roles_display.short_description = 'Roles'



