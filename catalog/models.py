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
        verbose_name='دسته‌بندی',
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
