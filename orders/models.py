import uuid
from django.conf import settings
from django.db import models


def generate_order_code(prefix='DP'):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


class RefundStatus(models.TextChoices):
    NONE = 'none', 'ندارد'
    PENDING = 'pending', 'در صف بازگشت وجه'
    REFUNDED = 'refunded', 'بازگشت داده شده'


class Order(models.Model):
    class Status(models.TextChoices):
        AWAITING_PAYMENT = 'awaiting_payment', 'در انتظار پرداخت'
        PENDING = 'pending', 'منتظر تایید'
        CONFIRMED = 'confirmed', 'تایید شده'
        PREPARING = 'preparing', 'در حال آماده‌سازی'
        SHIPPED = 'shipped', 'ارسال شده'
        DELIVERED = 'delivered', 'تحویل داده شده'
        CANCELLED = 'cancelled', 'لغو شده'

    order_code = models.CharField(max_length=20, unique=True, editable=False, verbose_name='کد سفارش')
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shop_orders',
        verbose_name='خریدار',
    )
    full_name = models.CharField(max_length=120, verbose_name='نام گیرنده')
    phone = models.CharField(max_length=15, verbose_name='شماره تماس')
    email = models.EmailField(blank=True, verbose_name='ایمیل')
    province = models.CharField(max_length=80, blank=True, verbose_name='استان')
    city = models.CharField(max_length=80, verbose_name='شهر')
    address = models.TextField(verbose_name='آدرس کامل')
    postal_code = models.CharField(max_length=20, verbose_name='کد پستی')
    customer_note = models.TextField(blank=True, verbose_name='یادداشت خریدار')

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name='وضعیت سفارش',
    )
    is_paid = models.BooleanField(default=False, verbose_name='پرداخت شده')
    paid_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان پرداخت')
    payment_ref = models.CharField(max_length=60, blank=True, verbose_name='کد پیگیری پرداخت')

    tracking_code = models.CharField(max_length=60, blank=True, verbose_name='کد رهگیری پستی')
    shipping_method = models.CharField(max_length=60, default='پست پیشتاز', verbose_name='روش ارسال')
    staff_note = models.TextField(blank=True, verbose_name='توضیحات داخلی تیم')
    buyer_message = models.TextField(blank=True, verbose_name='پیام به خریدار')

    cancelled_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان لغو')
    cancel_reason = models.TextField(blank=True, verbose_name='دلیل لغو')
    refund_sheba = models.CharField(max_length=24, blank=True, verbose_name='شماره شبا بازگشت وجه (بدون IR)')
    refund_status = models.CharField(
        max_length=20,
        choices=RefundStatus.choices,
        default=RefundStatus.NONE,
        verbose_name='وضعیت بازگشت وجه',
    )

    total_amount = models.PositiveBigIntegerField(default=0, verbose_name='مبلغ کل (تومان)')
    shipping_cost = models.PositiveBigIntegerField(default=0, verbose_name='هزینه ارسال (تومان)')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ثبت')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='آخرین تغییر')

    class Meta:
        verbose_name = 'سفارش فروشگاه'
        verbose_name_plural = 'سفارش‌های فروشگاه'
        ordering = ['-created_at']

    def __str__(self):
        return f"سفارش {self.order_code}"

    def save(self, *args, **kwargs):
        if not self.order_code:
            code = generate_order_code('DP')
            while Order.objects.filter(order_code=code).exists():
                code = generate_order_code('DP')
            self.order_code = code
        super().save(*args, **kwargs)

    @property
    def grand_total(self) -> int:
        return int(self.total_amount) + int(self.shipping_cost)

    @property
    def can_buyer_cancel(self) -> bool:
        return self.status in {
            self.Status.AWAITING_PAYMENT,
            self.Status.PENDING,
            self.Status.CONFIRMED,
            self.Status.PREPARING,
        }

    @property
    def refund_sheba_display(self) -> str:
        return f"IR{self.refund_sheba}" if self.refund_sheba else ''


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', verbose_name='سفارش')
    product = models.ForeignKey(
        'catalog.Product',
        on_delete=models.SET_NULL,
        null=True,
        related_name='order_items',
        verbose_name='محصول',
    )
    variant = models.ForeignKey(
        'catalog.ProductVariant',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_items',
        verbose_name='تنوع (رنگ/سایز/ویژگی)',
    )
    variant_title = models.CharField(max_length=220, blank=True, verbose_name='مشخصات تنوع در زمان خرید')
    # فقط داخلی — در سمت خریدار هرگز نمایش داده نمی‌شود
    workshop = models.ForeignKey(
        'accounts.WorkshopProfile',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_items',
        verbose_name='کارگاه مجری (داخلی)',
    )
    product_title = models.CharField(max_length=180, verbose_name='نام محصول در زمان خرید')
    unit_price = models.PositiveBigIntegerField(verbose_name='قیمت واحد (تومان)')
    quantity = models.PositiveIntegerField(default=1, verbose_name='تعداد')

    class Meta:
        verbose_name = 'آیتم سفارش'
        verbose_name_plural = 'آیتم‌های سفارش'

    def __str__(self):
        return f"{self.product_title} × {self.quantity}"

    @property
    def line_total(self) -> int:
        return int(self.unit_price) * int(self.quantity)


class CustomOrder(models.Model):
    """سفارش اختصاصی با تحلیل هوش مصنوعی — تخصیص کارگاه کاملاً داخلی است."""
    class Status(models.TextChoices):
        PENDING = 'pending', 'منتظر تایید'
        APPROVED = 'approved', 'تایید شده (در انتظار بیعانه ۳۳٪)'
        REJECTED = 'rejected', 'رد شده'
        IN_PROGRESS = 'in_progress', 'شروع ساخت / در حال ساخت'
        READY_TO_SHIP = 'ready_to_ship', 'آماده ارسال (در انتظار تسویه ۶۷٪)'
        SHIPPED = 'shipped', 'ارسال شده'
        DELIVERED = 'delivered', 'تحویل داده شده'
        CANCELLED = 'cancelled', 'لغو شده'

    request_code = models.CharField(max_length=20, unique=True, editable=False, verbose_name='کد درخواست')
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='custom_orders',
        verbose_name='خریدار',
    )
    title = models.CharField(max_length=180, verbose_name='عنوان سفارش')
    description = models.TextField(verbose_name='توضیحات دلخواه شما')
    reference_image = models.ImageField(
        upload_to='custom_orders/',
        null=True,
        blank=True,
        verbose_name='تصویر نمونه',
    )
    category = models.ForeignKey(
        'catalog.Category',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='custom_orders',
        verbose_name='دسته‌بندی',
    )
    ai_detected_category = models.ForeignKey(
        'catalog.Category',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ai_detected_custom_orders',
        verbose_name='دسته تشخیص داده‌شده توسط هوش مصنوعی',
    )
    ai_notes = models.TextField(blank=True, verbose_name='تحلیل هوش مصنوعی')

    buyer_budget_max = models.PositiveBigIntegerField(null=True, blank=True, verbose_name='حداکثر بودجه پیشنهادی (تومان)')
    desired_deadline = models.CharField(max_length=80, blank=True, verbose_name='زمان تحویل مدنظر')

    # پاسخ سایت (قابل نمایش برای خریدار)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name='وضعیت',
    )
    quoted_price = models.PositiveBigIntegerField(null=True, blank=True, verbose_name='قیمت نهایی اعلام‌شده (تومان)')
    estimated_days = models.PositiveIntegerField(null=True, blank=True, verbose_name='زمان ساخت تخمینی (روز)')
    admin_response = models.TextField(blank=True, verbose_name='پاسخ سایت / دلیل رد یا جزئیات تأیید')
    tracking_code = models.CharField(max_length=60, blank=True, verbose_name='کد رهگیری پستی')

    # پرداخت دو مرحله‌ای: ۳۳٪ بیعانه بعد از تایید + ۶۷٪ باقی‌مانده بعد از ساخت و قبل از ارسال
    deposit_paid = models.BooleanField(default=False, verbose_name='بیعانه ۳۳٪ پرداخت شده')
    deposit_paid_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان پرداخت بیعانه')
    deposit_payment_ref = models.CharField(max_length=60, blank=True, verbose_name='کد پیگیری بیعانه')

    final_paid = models.BooleanField(default=False, verbose_name='باقی‌مانده ۶۷٪ پرداخت شده')
    final_paid_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان تسویه ۶۷٪')
    final_payment_ref = models.CharField(max_length=60, blank=True, verbose_name='کد پیگیری تسویه ۶۷٪')

    # لغو و بازگشت وجه
    cancelled_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان لغو')
    cancel_reason = models.TextField(blank=True, verbose_name='دلیل لغو')
    refund_sheba = models.CharField(max_length=24, blank=True, verbose_name='شماره شبا بازگشت وجه (بدون IR)')
    refund_status = models.CharField(
        max_length=20,
        choices=RefundStatus.choices,
        default=RefundStatus.NONE,
        verbose_name='وضعیت بازگشت وجه',
    )

    # داخلی — خریدار هرگز این فیلد را نمی‌بیند
    assigned_workshop = models.ForeignKey(
        'accounts.WorkshopProfile',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='custom_orders',
        verbose_name='کارگاه مجری (داخلی)',
    )
    internal_note = models.TextField(blank=True, verbose_name='یادداشت داخلی')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ثبت')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='آخرین تغییر')

    class Meta:
        verbose_name = 'سفارش اختصاصی'
        verbose_name_plural = 'سفارش‌های اختصاصی'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.request_code} — {self.title}"

    def save(self, *args, **kwargs):
        if not self.request_code:
            code = generate_order_code('CU')
            while CustomOrder.objects.filter(request_code=code).exists():
                code = generate_order_code('CU')
            self.request_code = code
        super().save(*args, **kwargs)

    @property
    def deposit_amount(self) -> int:
        if not self.quoted_price:
            return 0
        return int(round(int(self.quoted_price) * 33 / 100))

    @property
    def final_amount(self) -> int:
        if not self.quoted_price:
            return 0
        return max(0, int(self.quoted_price) - self.deposit_amount)

    @property
    def paid_amount_total(self) -> int:
        total = 0
        if self.deposit_paid:
            total += self.deposit_amount
        if self.final_paid:
            total += self.final_amount
        return total

    @property
    def can_pay_deposit(self) -> bool:
        return bool(
            self.quoted_price
            and self.status == self.Status.APPROVED
            and not self.deposit_paid
        )

    @property
    def can_pay_final(self) -> bool:
        return bool(
            self.quoted_price
            and self.deposit_paid
            and not self.final_paid
            and self.status in {self.Status.IN_PROGRESS, self.Status.READY_TO_SHIP}
        )

    @property
    def can_buyer_cancel(self) -> bool:
        # پس از شروع ساخت (in_progress) دیگر امکان لغو توسط مشتری وجود ندارد
        return self.status in {self.Status.PENDING, self.Status.APPROVED}

    @property
    def refund_sheba_display(self) -> str:
        return f"IR{self.refund_sheba}" if self.refund_sheba else ''
