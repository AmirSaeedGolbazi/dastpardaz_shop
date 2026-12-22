from datetime import timedelta
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


def normalize_iran_phone(phone: str) -> str:
    digits = ''.join(c for c in (phone or '') if c.isdigit())
    if digits.startswith('0098') and len(digits) == 14:
        return '0' + digits[4:]
    if digits.startswith('98') and len(digits) == 12:
        return '0' + digits[2:]
    if digits.startswith('9') and len(digits) == 10:
        return '0' + digits
    return digits


class User(AbstractUser):
    class Role(models.TextChoices):
        BUYER = 'buyer', 'خریدار'
        WORKSHOP = 'workshop', 'کارگاه'
        SALES = 'sales', 'کارمند فروش'
        ADMIN = 'admin', 'ادمین کل'

    role = models.CharField(
        max_length=15,
        choices=Role.choices,
        default=Role.BUYER,
        verbose_name='نقش',
    )
    phone = models.CharField(max_length=15, blank=True, db_index=True, verbose_name='شماره موبایل')
    address = models.TextField(blank=True, verbose_name='آدرس پیش‌فرض')
    postal_code = models.CharField(max_length=20, blank=True, verbose_name='کد پستی')
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True, verbose_name='تصویر پروفایل')

    # مجوزهای سطحی و جزئی (ادمین می‌تواند هر سطحی را به هر کاربر بدهد)
    can_manage_products = models.BooleanField(default=False, verbose_name='مدیریت محصولات')
    can_manage_categories = models.BooleanField(default=False, verbose_name='مدیریت دسته‌بندی‌ها')
    can_manage_orders = models.BooleanField(default=False, verbose_name='مدیریت سفارش‌های فروشگاه')
    can_manage_custom_orders = models.BooleanField(default=False, verbose_name='مدیریت سفارش‌های اختصاصی')
    can_manage_workshops = models.BooleanField(default=False, verbose_name='مدیریت کارگاه‌ها')
    can_manage_users = models.BooleanField(default=False, verbose_name='مدیریت کاربران و دسترسی‌ها')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ عضویت')

    class Meta:
        verbose_name = 'کاربر'
        verbose_name_plural = 'کاربران'

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"

    def save(self, *args, **kwargs):
        if self.phone:
            self.phone = normalize_iran_phone(self.phone)
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self) -> bool:
        return self.is_superuser or self.role == self.Role.ADMIN

    @property
    def is_sales_role(self) -> bool:
        return self.role == self.Role.SALES

    @property
    def is_workshop_role(self) -> bool:
        return self.role == self.Role.WORKSHOP

    @property
    def is_buyer_role(self) -> bool:
        return self.role == self.Role.BUYER

    @property
    def has_complete_checkout_profile(self) -> bool:
        return bool(
            (self.first_name or '').strip()
            and (self.last_name or '').strip()
            and (self.email or '').strip()
        )

    @property
    def has_panel_access(self) -> bool:
        return (
            self.is_admin_role
            or self.is_sales_role
            or self.is_workshop_role
            or self.can_manage_products
            or self.can_manage_categories
            or self.can_manage_orders
            or self.can_manage_custom_orders
            or self.can_manage_workshops
            or self.can_manage_users
        )

    def has_perm_flag(self, flag: str) -> bool:
        if self.is_admin_role:
            return True
        return bool(getattr(self, flag, False))

    def apply_role_defaults(self):
        """تنظیم دسترسی‌های پیش‌فرض بر اساس نقش انتخاب‌شده."""
        if self.role == self.Role.ADMIN:
            self.can_manage_products = True
            self.can_manage_categories = True
            self.can_manage_orders = True
            self.can_manage_custom_orders = True
            self.can_manage_workshops = True
            self.can_manage_users = True
        elif self.role == self.Role.SALES:
            self.can_manage_products = False
            self.can_manage_categories = False
            self.can_manage_orders = True
            self.can_manage_custom_orders = True
            self.can_manage_workshops = False
            self.can_manage_users = False
        elif self.role == self.Role.WORKSHOP:
            self.can_manage_products = True
            self.can_manage_categories = True
            self.can_manage_orders = False
            self.can_manage_custom_orders = False
            self.can_manage_workshops = False
            self.can_manage_users = False
        else:
            self.can_manage_products = False
            self.can_manage_categories = False
            self.can_manage_orders = False
            self.can_manage_custom_orders = False
            self.can_manage_workshops = False
            self.can_manage_users = False


class WorkshopProfile(models.Model):
    """پروفایل داخلی کارگاه — نام و مشخصات آن هرگز در سمت خریدار نمایش داده نمی‌شود."""
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='workshop_profile',
        verbose_name='کاربر کارگاه',
    )
    name = models.CharField(max_length=120, verbose_name='نام کارگاه (داخلی)')
    specialty = models.CharField(max_length=200, blank=True, verbose_name='تخصص اصلی')
    city = models.CharField(max_length=80, blank=True, verbose_name='شهر')
    description = models.TextField(blank=True, verbose_name='توضیحات داخلی')
    is_active = models.BooleanField(default=True, verbose_name='فعال')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ثبت')

    class Meta:
        verbose_name = 'کارگاه'
        verbose_name_plural = 'کارگاه‌ها'
        ordering = ['name']

    def __str__(self):
        return self.name


class PhoneOTP(models.Model):
    """کد تأیید یک‌بارمصرف پیامکی برای ورود و ثبت‌نام با شماره موبایل."""
    phone = models.CharField(max_length=15, db_index=True, verbose_name='شماره موبایل')
    code = models.CharField(max_length=6, verbose_name='کد تأیید')
    attempts = models.PositiveSmallIntegerField(default=0, verbose_name='تعداد تلاش')
    is_used = models.BooleanField(default=False, verbose_name='استفاده شده')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان ایجاد')
    expires_at = models.DateTimeField(verbose_name='زمان انقضا')

    class Meta:
        verbose_name = 'کد تأیید پیامکی'
        verbose_name_plural = 'کدهای تأیید پیامکی'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.phone} — {self.code}"

    @property
    def is_expired(self) -> bool:
        return timezone.now() > self.expires_at

    @classmethod
    def default_expiry(cls, minutes: int = 2):
        return timezone.now() + timedelta(minutes=minutes)


class Address(models.Model):
    """آدرس‌های ذخیره‌شده خریدار برای انتخاب در هر سفارش."""
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='addresses',
        verbose_name='کاربر',
    )
    title = models.CharField(max_length=60, default='آدرس من', verbose_name='عنوان آدرس (مثلاً خانه، محل کار)')
    recipient_name = models.CharField(max_length=120, verbose_name='نام گیرنده')
    phone = models.CharField(max_length=15, verbose_name='شماره تماس گیرنده')
    province = models.CharField(max_length=80, blank=True, verbose_name='استان')
    city = models.CharField(max_length=80, verbose_name='شهر')
    postal_code = models.CharField(max_length=20, verbose_name='کد پستی ۱۰ رقمی')
    address = models.TextField(verbose_name='آدرس کامل')
    is_default = models.BooleanField(default=False, verbose_name='آدرس پیش‌فرض')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ثبت')

    class Meta:
        verbose_name = 'آدرس'
        verbose_name_plural = 'آدرس‌ها'
        ordering = ['-is_default', '-created_at']

    def __str__(self):
        return f"{self.title} — {self.city}"

    def save(self, *args, **kwargs):
        if self.phone:
            self.phone = normalize_iran_phone(self.phone)
        if self.is_default and self.user_id:
            Address.objects.filter(user_id=self.user_id, is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)
        # اگر کاربر هیچ آدرس پیش‌فرضی ندارد، همین آدرس پیش‌فرض شود
        if self.user_id and not Address.objects.filter(user_id=self.user_id, is_default=True).exists():
            Address.objects.filter(pk=self.pk).update(is_default=True)
            self.is_default = True
