from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


def generate_unique_slug(instance, value, slug_field='slug'):
    base_slug = slugify(value, allow_unicode=True) or 'item'
    slug = base_slug
    ModelClass = instance.__class__
    counter = 1
    qs = ModelClass.objects.filter(**{slug_field: slug})
    if instance.pk:
        qs = qs.exclude(pk=instance.pk)
    while qs.exists():
        slug = f"{base_slug}-{counter}"
        counter += 1
        qs = ModelClass.objects.filter(**{slug_field: slug})
        if instance.pk:
            qs = qs.exclude(pk=instance.pk)
    return slug


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name='نام دسته‌بندی')
    slug = models.SlugField(max_length=120, unique=True, allow_unicode=True, blank=True, verbose_name='اسلاگ')
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='children',
        verbose_name='دسته والد',
    )
    icon_emoji = models.CharField(max_length=16, default='🎨', blank=True, verbose_name='آیکون (ایموجی)')
    image = models.ImageField(upload_to='categories/', null=True, blank=True, verbose_name='تصویر دسته')
    description = models.TextField(blank=True, verbose_name='توضیحات')
    ai_hint = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='راهنمای تشخیص هوش مصنوعی',
        help_text='کلمات کلیدی برای تشخیص بهتر عکس در سفارش اختصاصی',
    )
    is_active = models.BooleanField(default=True, verbose_name='فعال')
    order = models.PositiveIntegerField(default=0, verbose_name='ترتیب نمایش')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'دسته‌بندی'
        verbose_name_plural = 'دسته‌بندی‌ها'
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name or 'category')
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('catalog:category_detail', args=[self.slug])


class Product(models.Model):
    """محصولات فروشگاه — فیلد workshop فقط داخلی است و هرگز در سمت خریدار نمایش داده نمی‌شود."""
    workshop = models.ForeignKey(
        'accounts.WorkshopProfile',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='products',
        verbose_name='کارگاه سازنده (داخلی)',
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='products',
        verbose_name='دسته‌بندی اصلی',
    )
    extra_categories = models.ManyToManyField(
        Category,
        blank=True,
        related_name='extra_products',
        verbose_name='دسته‌بندی‌های تکمیلی',
    )
    title = models.CharField(max_length=180, verbose_name='نام محصول')
    slug = models.SlugField(max_length=200, unique=True, allow_unicode=True, blank=True, verbose_name='اسلاگ')
    sku = models.CharField(max_length=50, blank=True, verbose_name='کد محصول')
    short_description = models.CharField(max_length=300, blank=True, verbose_name='توضیح کوتاه')
    description = models.TextField(blank=True, verbose_name='توضیحات کامل')
    material = models.CharField(max_length=150, blank=True, verbose_name='متریال / جنس')
    dimensions = models.CharField(max_length=120, blank=True, verbose_name='ابعاد / اندازه')
    preparation_days = models.PositiveIntegerField(default=3, verbose_name='زمان آماده‌سازی (روز)')

    price = models.PositiveBigIntegerField(
        validators=[MinValueValidator(0)],
        verbose_name='قیمت (تومان)',
    )
    discount_price = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        verbose_name='قیمت با تخفیف (تومان)',
    )
    stock = models.PositiveIntegerField(default=1, verbose_name='موجودی انبار')
    main_image = models.ImageField(upload_to='products/', null=True, blank=True, verbose_name='تصویر اصلی')

    is_featured = models.BooleanField(default=False, verbose_name='محصول ویژه')
    is_active = models.BooleanField(default=True, verbose_name='فعال و قابل نمایش')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ایجاد')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='آخرین ویرایش')

    class Meta:
        verbose_name = 'محصول'
        verbose_name_plural = 'محصولات'
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(self, self.title or 'product')
        super().save(*args, **kwargs)

    @property
    def final_price(self) -> int:
        if self.discount_price and 0 < self.discount_price < self.price:
            return int(self.discount_price)
        return int(self.price)

    @property
    def has_discount(self) -> bool:
        return bool(self.discount_price and 0 < self.discount_price < self.price)

    @property
    def discount_percent(self) -> int:
        if not self.has_discount or self.price == 0:
            return 0
        return int(round(((self.price - self.discount_price) / self.price) * 100))

    @property
    def is_in_stock(self) -> bool:
        return self.stock > 0

    def get_absolute_url(self):
        return reverse('catalog:product_detail', args=[self.slug])

    @property
    def active_variants(self):
        return self.variants.filter(is_active=True).select_related('color', 'size').order_by('-is_default', 'order', 'id')

    @property
    def has_variants(self) -> bool:
        return self.variants.filter(is_active=True).exists()

    def sync_from_variants(self):
        """همگام‌سازی قیمت پایه و مجموع موجودی محصول از روی تنوع‌های فعال."""
        active = list(self.variants.filter(is_active=True))
        if not active:
            return
        cheapest = min(active, key=lambda v: v.final_price)
        self.price = cheapest.price
        self.discount_price = cheapest.discount_price if cheapest.has_discount else None
        self.stock = sum(max(0, int(v.stock)) for v in active)
        self.save(update_fields=['price', 'discount_price', 'stock'])


class Color(models.Model):
    """رنگ‌بندی محصولات برای تعریف تنوع‌ها."""
    name = models.CharField(max_length=60, unique=True, verbose_name='نام رنگ')
    hex_code = models.CharField(max_length=7, default='#4f46e5', verbose_name='کد رنگ (Hex)')
    order = models.PositiveIntegerField(default=0, verbose_name='ترتیب نمایش')
    is_active = models.BooleanField(default=True, verbose_name='فعال')

    class Meta:
        verbose_name = 'رنگ'
        verbose_name_plural = 'رنگ‌ها'
        ordering = ['order', 'name']

    def __str__(self):
        return self.name


class Size(models.Model):
    """سایز یا ابعاد استاندارد محصولات برای تعریف تنوع‌ها."""
    name = models.CharField(max_length=80, unique=True, verbose_name='نام سایز / ابعاد')
    order = models.PositiveIntegerField(default=0, verbose_name='ترتیب نمایش')
    is_active = models.BooleanField(default=True, verbose_name='فعال')

    class Meta:
        verbose_name = 'سایز'
        verbose_name_plural = 'سایزها'
        ordering = ['order', 'name']

    def __str__(self):
        return self.name


class ProductVariant(models.Model):
    """تنوع محصول (رنگ، سایز و هر ویژگی دلخواه دیگر) با قیمت و موجودی مجزا."""
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='variants',
        verbose_name='محصول',
    )
    color = models.ForeignKey(
        Color,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='variants',
        verbose_name='رنگ',
    )
    size = models.ForeignKey(
        Size,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='variants',
        verbose_name='سایز / ابعاد',
    )
    label = models.CharField(
        max_length=160,
        blank=True,
        verbose_name='عنوان / ویژگی دلخواه (جنس، طرح، نوع دوخت و ...)',
    )
    sku = models.CharField(max_length=60, blank=True, verbose_name='کد تنوع (SKU)')
    price = models.PositiveBigIntegerField(
        validators=[MinValueValidator(0)],
        verbose_name='قیمت (تومان)',
    )
    discount_price = models.PositiveBigIntegerField(
        null=True,
        blank=True,
        verbose_name='قیمت با تخفیف (تومان)',
    )
    stock = models.PositiveIntegerField(default=0, verbose_name='موجودی این تنوع')
    is_default = models.BooleanField(default=False, verbose_name='پیش‌فرض')
    is_active = models.BooleanField(default=True, verbose_name='فعال')
    order = models.PositiveIntegerField(default=0, verbose_name='ترتیب')

    class Meta:
        verbose_name = 'تنوع محصول'
        verbose_name_plural = 'تنوع‌های محصول'
        ordering = ['-is_default', 'order', 'id']

    def __str__(self):
        return f"{self.product.title} — {self.display_name}"

    @property
    def display_name(self) -> str:
        parts = []
        if self.color:
            parts.append(self.color.name)
        if self.size:
            parts.append(self.size.name)
        if self.label:
            parts.append(self.label.strip())
        return ' / '.join(parts) if parts else 'مدل استاندارد'

    @property
    def final_price(self) -> int:
        if self.discount_price and 0 < self.discount_price < self.price:
            return int(self.discount_price)
        return int(self.price)

    @property
    def has_discount(self) -> bool:
        return bool(self.discount_price and 0 < self.discount_price < self.price)

    @property
    def discount_percent(self) -> int:
        if not self.has_discount or self.price == 0:
            return 0
        return int(round(((self.price - self.discount_price) / self.price) * 100))

    @property
    def is_in_stock(self) -> bool:
        return self.stock > 0


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='gallery',
        verbose_name='محصول',
    )
    image = models.ImageField(upload_to='products/gallery/', verbose_name='تصویر')
    alt_text = models.CharField(max_length=150, blank=True, verbose_name='متن جایگزین')
    order = models.PositiveIntegerField(default=0, verbose_name='ترتیب')

    class Meta:
        verbose_name = 'تصویر گالری'
        verbose_name_plural = 'تصاویر گالری'
        ordering = ['order', 'id']

    def __str__(self):
        return f"تصویر {self.product.title}"
