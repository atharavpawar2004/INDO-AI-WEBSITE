from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
from django.contrib import admin

# ------------------------------
# MODELS
# ------------------------------

class OTPVerification(models.Model):
    email = models.EmailField()
    otp_code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    def is_expired(self):
        expiration_time = self.created_at + timedelta(minutes=5)
        return timezone.now() > expiration_time

    def __str__(self):
        return f"{self.email} - OTP"


class EmployeeProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    total_leaves = models.IntegerField(default=30)
    used_leaves = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    face_encoding = models.BinaryField(null=True, blank=True) 

    def remaining_leaves(self):
        return max(0, self.total_leaves - self.used_leaves)

    def can_apply_leave(self, days):
        return self.remaining_leaves() >= days

    def __str__(self):
        return self.user.username


class LeaveApplication(models.Model):
    LEAVE_TYPES = [
        ('Sick', 'Sick Leave'),
        ('Casual', 'Casual Leave'),
        ('Earned', 'Earned Leave'),
    ]
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Approved', 'Approved'),
        ('Rejected', 'Rejected'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    leave_type = models.CharField(max_length=20, choices=LEAVE_TYPES)
    reason = models.TextField()
    days = models.PositiveIntegerField()
    start_date = models.DateField()
    end_date = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    submitted_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_leaves')
    approved_at = models.DateTimeField(blank=True, null=True)
    comments = models.TextField(blank=True, null=True)

    def save(self, *args, **kwargs):
        if self.start_date and self.days:
            self.end_date = self.start_date + timedelta(days=self.days - 1)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} - {self.leave_type} - {self.status}"


# models.py
class Notice(models.Model):
    title = models.CharField(max_length=200)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    for_all = models.BooleanField(default=True)
    recipient = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)

    def __str__(self):
        return self.title

# ------------------------------
# ADMIN REGISTRATION
# ------------------------------

@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ['email', 'otp_code', 'created_at', 'is_used', 'is_expired_status']
    list_filter = ['is_used', 'created_at']
    search_fields = ['email']
    readonly_fields = ['created_at']

    def is_expired_status(self, obj):
        return obj.is_expired()
    is_expired_status.boolean = True
    is_expired_status.short_description = 'Is Expired'


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'total_leaves', 'used_leaves', 'remaining_leaves_display', 'created_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'user__email']
    readonly_fields = ['created_at']

    def remaining_leaves_display(self, obj):
        return obj.remaining_leaves()
    remaining_leaves_display.short_description = 'Remaining Leaves'

class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'total_leaves', 'used_leaves', 'remaining_leaves_display', 'created_at']
    search_fields = ['user__username']
    list_filter = ['created_at']
    readonly_fields = ['created_at']

class EmployeeProfileAdmin(admin.ModelAdmin):
    ...
    actions = ['reset_used_leaves', 'grant_extra_leaves']

    def reset_used_leaves(self, request, queryset):
        queryset.update(used_leaves=0)
        self.message_user(request, "Used leaves reset for selected employees.")

    def grant_extra_leaves(self, request, queryset):
        for profile in queryset:
            profile.total_leaves += 1
            profile.save()
        self.message_user(request, "Granted 1 extra leave to selected employees.")






@admin.register(LeaveApplication)
class LeaveApplicationAdmin(admin.ModelAdmin):
    list_display = ['user', 'leave_type', 'days', 'start_date', 'end_date', 'status', 'submitted_at']
    list_filter = ['status', 'leave_type', 'submitted_at', 'start_date']
    search_fields = ['user__username', 'user__email', 'reason']
    readonly_fields = ['submitted_at', 'end_date']

    fieldsets = (
        ('Application Details', {
            'fields': ('user', 'leave_type', 'reason', 'days', 'start_date', 'end_date')
        }),
        ('Status Information', {
            'fields': ('status', 'approved_by', 'approved_at', 'comments')
        }),
        ('Timestamps', {
            'fields': ('submitted_at',),
            'classes': ('collapse',)
        }),
    )

    def save_model(self, request, obj, form, change):
        if change and 'status' in form.changed_data:
            if obj.status in ['Approved', 'Rejected']:
                obj.approved_by = request.user
                obj.approved_at = timezone.now()
        super().save_model(request, obj, form, change)

    actions = ['approve_applications', 'reject_applications']

    def approve_applications(self, request, queryset):
        updated = 0
        for application in queryset.filter(status='Pending'):
            profile = application.user.employeeprofile
            if profile.can_apply_leave(application.days):
                application.status = 'Approved'
                application.approved_by = request.user
                application.approved_at = timezone.now()
                application.save()
                updated += 1
            else:
                self.message_user(request, f"Cannot approve {application.user.username}'s application - insufficient leave balance")
        self.message_user(request, f'{updated} applications approved successfully.')

    def reject_applications(self, request, queryset):
        updated = queryset.filter(status='Pending').update(
            status='Rejected',
            approved_by=request.user,
            approved_at=timezone.now()
        )
        self.message_user(request, f'{updated} applications rejected.')
    
    
# admin.py
@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ['title', 'for_all', 'recipient', 'created_at']
    search_fields = ['title', 'recipient__username']
    list_filter = ['created_at', 'for_all']
    fields = ['title', 'message', 'for_all', 'recipient']

    def save_model(self, request, obj, form, change):
        # If for_all is True, clear recipient
        if obj.for_all:
            obj.recipient = None
        super().save_model(request, obj, form, change)
