from django import forms
from accounts.models import User, WorkshopProfile, normalize_iran_phone
from catalog.models import Category, Product
from orders.models import CustomOrder, Order


class PanelCategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ('name', 'parent', 'icon_emoji', 'image', 'description', 'ai_hint', 'order', 'is_active')
        labels = {
            'name': 'نام دسته‌بندی',
            'parent': 'دسته والد (اختیاری)',
            'icon_emoji': 'ایموجی نمایشی',
            'image': 'تصویر دسته‌بندی',
            'description': 'توضیحات',
            'ai_hint': 'راهنمای تشخیص هوش مصنوعی',
            'order': 'ترتیب نمایش',
            'is_active': 'فعال',
        }
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input'}),
            'parent': forms.Select(attrs={'class': 'form-input'}),
            'icon_emoji': forms.TextInput(attrs={'class': 'form-input'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'ai_hint': forms.TextInput(attrs={'class': 'form-input'}),
            'order': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
        }


class PanelProductForm(forms.ModelForm):
    extra_categories = forms.ModelMultipleChoiceField(
        queryset=Category.objects.filter(is_active=True),
        required=False,
        label='دسته‌بندی‌های تکمیلی (اختیاری — برای نمایش در چند دسته)',
        widget=forms.CheckboxSelectMultiple(),
    )

    class Meta:
        model = Product
        fields = (
            'title', 'category', 'extra_categories', 'workshop', 'sku', 'short_description',
            'description', 'material', 'dimensions', 'preparation_days',
            'price', 'discount_price', 'stock', 'main_image',
            'is_featured', 'is_active',
        )
        labels = {
            'title': 'نام محصول',
            'category': 'دسته‌بندی اصلی',
            'workshop': 'کارگاه سازنده (فقط داخلی — خریدار نمی‌بیند)',
            'sku': 'کد محصول',
            'short_description': 'توضیح کوتاه',
            'description': 'توضیحات کامل',
            'material': 'جنس / متریال',
            'dimensions': 'ابعاد / سایز',
            'preparation_days': 'زمان آماده‌سازی (روز)',
            'price': 'قیمت (تومان)',
            'discount_price': 'قیمت با تخفیف (اختیاری)',
            'stock': 'موجودی انبار',
            'main_image': 'تصویر اصلی محصول',
            'is_featured': 'نمایش در محصولات ویژه',
            'is_active': 'فعال و قابل فروش',
        }
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثلاً: گلدان سفالی لعاب فیروزه‌ای دست‌ساز'}),
            'category': forms.Select(attrs={'class': 'form-input'}),
            'workshop': forms.Select(attrs={'class': 'form-input'}),
            'sku': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': 'مثلاً: DP-1001 (اختیاری)'}),
            'short_description': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'یک جمله جذاب برای معرفی کوتاه محصول', 'maxlength': '300'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 4, 'placeholder': 'داستان ساخت، کاربرد، نکات نگهداری و جزئیات کامل اثر...'}),
            'material': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثلاً: چوب گردو، سفال لعاب‌دار، چرم طبیعی'}),
            'dimensions': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثلاً: ۲۰ × ۱۲ سانتی‌متر'}),
            'preparation_days': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr', 'min': '0'}),
            'price': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr', 'min': '0', 'placeholder': 'مثلاً: 450000'}),
            'discount_price': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr', 'min': '0', 'placeholder': 'در صورت نداشتن تخفیف خالی بگذارید'}),
            'stock': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr', 'min': '0'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['workshop'].queryset = WorkshopProfile.objects.filter(is_active=True)
        # اگر کاربر صرفاً کارگاه باشد و ادمین نباشد، فیلد انتخاب کارگاه مخفی و به خود او متصل می‌شود
        if user and not user.is_admin_role and not user.can_manage_workshops:
            self.fields.pop('workshop', None)
            self.fields.pop('is_featured', None)

    def clean(self):
        cleaned = super().clean()
        price = cleaned.get('price')
        discount = cleaned.get('discount_price')
        if discount is not None and price is not None and discount >= price:
            self.add_error('discount_price', 'قیمت با تخفیف باید کمتر از قیمت اصلی محصول باشد.')
        return cleaned


class PanelOrderUpdateForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ('status', 'tracking_code', 'shipping_method', 'buyer_message', 'staff_note')
        labels = {
            'status': 'وضعیت سفارش',
            'tracking_code': 'کد رهگیری پستی',
            'shipping_method': 'روش ارسال',
            'buyer_message': 'پیام برای خریدار (در سایت و بات تلگرام نمایش داده می‌شود)',
            'staff_note': 'یادداشت داخلی تیم',
        }
        widgets = {
            'status': forms.Select(attrs={'class': 'form-input'}),
            'tracking_code': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': 'مثال: 12345678901234567890'}),
            'shipping_method': forms.TextInput(attrs={'class': 'form-input'}),
            'buyer_message': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'staff_note': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }


class PanelCustomOrderUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomOrder
        fields = (
            'status', 'quoted_price', 'estimated_days', 'admin_response',
            'tracking_code', 'assigned_workshop', 'internal_note',
        )
        labels = {
            'status': 'وضعیت سفارش اختصاصی',
            'quoted_price': 'قیمت نهایی اعلام‌شده به خریدار (تومان)',
            'estimated_days': 'زمان ساخت تخمینی (روز)',
            'admin_response': 'پاسخ سایت (دلیل رد یا جزئیات تأیید — برای خریدار و بات ارسال می‌شود)',
            'tracking_code': 'کد رهگیری پستی',
            'assigned_workshop': 'تخصیص کارگاه (داخلی — خریدار نمی‌بیند)',
            'internal_note': 'یادداشت داخلی',
        }
        widgets = {
            'status': forms.Select(attrs={'class': 'form-input'}),
            'quoted_price': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
            'estimated_days': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
            'admin_response': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'tracking_code': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
            'assigned_workshop': forms.Select(attrs={'class': 'form-input'}),
            'internal_note': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }


class PanelWorkshopCreateForm(forms.Form):
    workshop_name = forms.CharField(
        label='نام کارگاه (داخلی)',
        max_length=120,
        widget=forms.TextInput(attrs={'class': 'form-input'}),
    )
    specialty = forms.CharField(
        label='تخصص اصلی',
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-input'}),
    )
    city = forms.CharField(
        label='شهر',
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-input'}),
    )
    description = forms.CharField(
        label='توضیحات داخلی',
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
    )
    first_name = forms.CharField(
        label='نام مسئول کارگاه',
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-input'}),
    )
    last_name = forms.CharField(
        label='نام خانوادگی مسئول',
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-input'}),
    )
    phone = forms.CharField(
        label='شماره موبایل (برای ورود)',
        max_length=15,
        widget=forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': '09123456789'}),
    )
    password = forms.CharField(
        label='رمز عبور اولیه',
        min_length=6,
        widget=forms.PasswordInput(attrs={'class': 'form-input'}),
    )

    def clean_phone(self):
        phone = normalize_iran_phone(self.cleaned_data['phone'])
        if len(phone) != 11 or not phone.startswith('09'):
            raise forms.ValidationError('شماره موبایل معتبر وارد کنید.')
        if User.objects.filter(username=phone).exists() or User.objects.filter(phone=phone).exists():
            raise forms.ValidationError('این شماره موبایل قبلاً در سیستم ثبت شده است.')
        return phone


class PanelUserCreateForm(forms.ModelForm):
    password = forms.CharField(
        label='رمز عبور اولیه',
        min_length=6,
        widget=forms.PasswordInput(attrs={'class': 'form-input'}),
    )
    apply_defaults = forms.BooleanField(
        label='اعمال دسترسی‌های پیش‌فرض بر اساس نقش انتخابی',
        required=False,
        initial=True,
    )

    class Meta:
        model = User
        fields = (
            'username', 'first_name', 'last_name', 'phone', 'role',
            'can_manage_products', 'can_manage_categories',
            'can_manage_orders', 'can_manage_custom_orders',
            'can_manage_workshops', 'can_manage_users', 'is_active',
        )
        labels = {
            'username': 'نام کاربری',
            'first_name': 'نام',
            'last_name': 'نام خانوادگی',
            'phone': 'شماره موبایل',
            'role': 'نقش',
            'is_active': 'فعال',
        }
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
            'first_name': forms.TextInput(attrs={'class': 'form-input'}),
            'last_name': forms.TextInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
            'role': forms.Select(attrs={'class': 'form-input'}),
        }


    def clean_phone(self):
        phone = normalize_iran_phone(self.cleaned_data.get('phone', ''))
        if not phone:
            return ''
        if len(phone) != 11 or not phone.startswith('09'):
            raise forms.ValidationError('شماره موبایل معتبر وارد کنید (مثال: 09123456789).')
        if User.objects.filter(phone=phone).exists() or User.objects.filter(username=phone).exists():
            raise forms.ValidationError('این شماره موبایل قبلاً برای کاربر دیگری ثبت شده است.')
        return phone


class PanelUserPermissionForm(forms.ModelForm):
    class Meta:
        model = User
        fields = (
            'first_name', 'last_name', 'phone', 'role', 'is_active',
            'can_manage_products', 'can_manage_categories',
            'can_manage_orders', 'can_manage_custom_orders',
            'can_manage_workshops', 'can_manage_users',
        )
        labels = {
            'first_name': 'نام',
            'last_name': 'نام خانوادگی',
            'phone': 'شماره موبایل',
            'role': 'نقش کاربری',
            'is_active': 'حساب فعال است',
        }
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-input'}),
            'last_name': forms.TextInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': '09123456789'}),
            'role': forms.Select(attrs={'class': 'form-input'}),
        }

    def clean_phone(self):
        phone = normalize_iran_phone(self.cleaned_data.get('phone', ''))
        if not phone:
            return ''
        if len(phone) != 11 or not phone.startswith('09'):
            raise forms.ValidationError('شماره موبایل معتبر وارد کنید (مثال: 09123456789).')
        qs = User.objects.exclude(pk=self.instance.pk)
        if qs.filter(phone=phone).exists() or qs.filter(username=phone).exists():
            raise forms.ValidationError('این شماره موبایل قبلاً برای کاربر دیگری ثبت شده است.')
        return phone


class PanelTelegramProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'phone')
        labels = {
            'first_name': 'نام',
            'last_name': 'نام خانوادگی',
            'phone': 'شماره موبایل برای اتصال به بات تلگرام',
        }
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'نام'}),
            'last_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'نام خانوادگی'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': '09123456789'}),
        }

    def clean_phone(self):
        phone = normalize_iran_phone(self.cleaned_data.get('phone', ''))
        if len(phone) != 11 or not phone.startswith('09'):
            raise forms.ValidationError('شماره موبایل معتبر وارد کنید (مثال: 09123456789).')
        qs = User.objects.exclude(pk=self.instance.pk)
        if qs.filter(phone=phone).exists() or qs.filter(username=phone).exists():
            raise forms.ValidationError('این شماره موبایل قبلاً برای کاربر دیگری ثبت شده است.')
        return phone
