from django.contrib import admin
from .models import TelegramNotification, TelegramUser


@admin.register(TelegramUser)
class TelegramUserAdmin(admin.ModelAdmin):
    list_display = ('user', 'chat_id', 'phone_shared', 'is_active', 'connected_at')
    list_filter = ('is_active',)


@admin.register(TelegramNotification)
class TelegramNotificationAdmin(admin.ModelAdmin):
    list_display = ('chat_id', 'message_type', 'status', 'created_at', 'sent_at')
    list_filter = ('status', 'message_type')
