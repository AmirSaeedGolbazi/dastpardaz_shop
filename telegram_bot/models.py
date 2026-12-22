from django.conf import settings
from django.db import models


class TelegramUser(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='telegram_account',
        verbose_name='کاربر سایت',
    )
    chat_id = models.CharField(max_length=64, unique=True, verbose_name='Chat ID')
    telegram_username = models.CharField(max_length=100, blank=True, verbose_name='نام کاربری تلگرام')
    telegram_first_name = models.CharField(max_length=100, blank=True, verbose_name='نام در تلگرام')
    phone_shared = models.CharField(max_length=20, blank=True, verbose_name='شماره ارسال‌شده')
    is_active = models.BooleanField(default=True, verbose_name='فعال')
    connected_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ اتصال')

    class Meta:
        verbose_name = 'حساب تلگرام متصل'
        verbose_name_plural = 'حساب‌های تلگرام متصل'

    def __str__(self):
        return f"{self.user} — {self.chat_id}"


class TelegramNotification(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'در صف'
        SENT = 'sent', 'ارسال شده'
        FAILED = 'failed', 'ناموفق'

    telegram_user = models.ForeignKey(
        TelegramUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
        verbose_name='کاربر تلگرام',
    )
    chat_id = models.CharField(max_length=64, verbose_name='Chat ID')
    message_type = models.CharField(max_length=40, default='generic', verbose_name='نوع اعلان')
    text = models.TextField(blank=True, verbose_name='خلاصه پیام')
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING, verbose_name='وضعیت')
    error = models.TextField(blank=True, verbose_name='خطا')
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'اعلان تلگرام'
        verbose_name_plural = 'اعلان‌های تلگرام'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.message_type} → {self.chat_id} ({self.get_status_display()})"
