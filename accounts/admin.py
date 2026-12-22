from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import Address, PhoneOTP, User, WorkshopProfile


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ('username', 'phone', 'first_name', 'last_name', 'role', 'is_active')
    list_filter = ('role', 'is_active', 'can_manage_orders', 'can_manage_products')
    fieldsets = BaseUserAdmin.fieldsets + (
        ('نقش و اطلاعات فروشگاه', {
            'fields': (
                'role', 'phone', 'address', 'postal_code', 'avatar',
                'can_manage_products', 'can_manage_categories',
                'can_manage_orders', 'can_manage_custom_orders',
                'can_manage_workshops', 'can_manage_users',
            )
        }),
    )


@admin.register(WorkshopProfile)
class WorkshopProfileAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'specialty', 'city', 'is_active')
    list_filter = ('is_active', 'city')


@admin.register(PhoneOTP)
class PhoneOTPAdmin(admin.ModelAdmin):
    list_display = ('phone', 'code', 'is_used', 'attempts', 'created_at', 'expires_at')
    list_filter = ('is_used',)
    search_fields = ('phone', 'code')


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'recipient_name', 'city', 'phone', 'is_default', 'created_at')
    list_filter = ('is_default', 'city')
    search_fields = ('title', 'recipient_name', 'phone', 'city', 'address')
