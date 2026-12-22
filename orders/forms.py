from django import forms
from catalog.models import Category
from .models import CustomOrder, Order


class CheckoutBuyerProfileForm(forms.Form):
    first_name = forms.CharField(
        label='نام',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'نام'}),
    )
    last_name = forms.CharField(
        label='نام خانوادگی',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'نام خانوادگی'}),
    )
    email = forms.EmailField(
        label='ایمیل',
        widget=forms.EmailInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': 'example@mail.com'}),
    )


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ('full_name', 'phone', 'city', 'postal_code', 'address', 'customer_note')
        labels = {
            'full_name': 'نام و نام خانوادگی گیرنده',
            'phone': 'شماره موبایل تماس',
            'city': 'شهر',
            'postal_code': 'کد پستی ۱۰ رقمی',
            'address': 'آدرس دقیق پستی',
            'customer_note': 'توضیحات سفارش (اختیاری)',
        }
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': '09123456789'}),
            'city': forms.TextInput(attrs={'class': 'form-input'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
            'address': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'customer_note': forms.Textarea(attrs={'class': 'form-input', 'rows': 2}),
        }


class OrderCancelForm(forms.Form):
    refund_sheba = forms.CharField(
        label='شماره شبا جهت بازگشت وجه (۲۴ رقم بدون IR)',
        max_length=24,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'dir': 'ltr',
            'inputmode': 'numeric',
            'placeholder': '120170000000123456789012',
            'maxlength': '24',
        }),
    )
    cancel_reason = forms.CharField(
        label='دلیل لغو سفارش (اختیاری)',
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'در صورت تمایل دلیل لغو را بنویسید'}),
    )

    def __init__(self, *args, require_sheba: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_sheba = require_sheba
        if require_sheba:
            self.fields['refund_sheba'].required = True

    def clean_refund_sheba(self):
        raw = (self.cleaned_data.get('refund_sheba') or '').strip().replace(' ', '').replace('-', '')
        if not raw:
            if self.require_sheba:
                raise forms.ValidationError('برای بازگشت وجه، وارد کردن شماره شبا ۲۴ رقمی (بدون IR) الزامی است.')
            return ''
        if raw.upper().startswith('IR'):
            raise forms.ValidationError('لطفاً شماره شبا را بدون IR وارد کنید (فقط ۲۴ رقم).')
        if not raw.isdigit() or len(raw) != 24:
            raise forms.ValidationError('شماره شبا باید دقیقاً ۲۴ رقم عددی (بدون IR) باشد.')
        return raw


class CustomOrderForm(forms.ModelForm):
    category = forms.ModelChoiceField(
        queryset=Category.objects.filter(is_active=True),
        required=False,
        label='دسته‌بندی (اختیاری — هوش مصنوعی نیز تشخیص می‌دهد)',
        empty_label='تشخیص خودکار با هوش مصنوعی',
        widget=forms.Select(attrs={'class': 'form-input'}),
    )

    class Meta:
        model = CustomOrder
        fields = ('title', 'category', 'reference_image', 'description', 'buyer_budget_max', 'desired_deadline')
        labels = {
            'title': 'عنوان سفارش اختصاصی',
            'reference_image': 'تصویر نمونه یا ایده',
            'description': 'توضیحات کامل (ابعاد، رنگ، متریال دلخواه)',
            'buyer_budget_max': 'حداکثر بودجه مدنظر (تومان — اختیاری)',
            'desired_deadline': 'زمان تحویل مدنظر (اختیاری)',
        }
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: کیف چرم دست‌دوز طرح سنتی'}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 4}),
            'buyer_budget_max': forms.NumberInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
            'desired_deadline': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثلاً ۲ هفته'}),
        }
