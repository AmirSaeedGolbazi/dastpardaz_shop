from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .iran_locations import IRAN_PROVINCES_CITIES, PROVINCE_CHOICES, get_city_choices
from .models import Address, User, normalize_iran_phone


class PhoneRequestForm(forms.Form):
    phone = forms.CharField(
        label='شماره موبایل',
        max_length=15,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': '09123456789',
            'dir': 'ltr',
            'inputmode': 'tel',
            'autocomplete': 'tel',
            'autofocus': True,
        }),
    )

    def clean_phone(self):
        phone = normalize_iran_phone(self.cleaned_data.get('phone', ''))
        if len(phone) != 11 or not phone.startswith('09'):
            raise forms.ValidationError('شماره موبایل معتبر وارد کنید (مثال: 09123456789).')
        return phone


class OTPVerifyForm(forms.Form):
    code = forms.CharField(
        label='کد تأیید ۶ رقمی',
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'مثلاً 123456',
            'dir': 'ltr',
            'inputmode': 'numeric',
            'autocomplete': 'one-time-code',
            'autofocus': True,
            'style': 'text-align:center;letter-spacing:0.35em;font-size:1.25rem;font-weight:700;',
        }),
    )

    def clean_code(self):
        code = ''.join(c for c in (self.cleaned_data.get('code', '')) if c.isdigit())
        if len(code) != 6:
            raise forms.ValidationError('کد تأیید باید دقیقاً ۶ رقم باشد.')
        return code


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label='شماره موبایل یا نام کاربری',
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '09123456789 یا username', 'dir': 'ltr'}),
    )
    password = forms.CharField(
        label='رمز عبور',
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'placeholder': 'رمز عبور'}),
    )


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'address', 'postal_code', 'avatar')
        labels = {
            'first_name': 'نام',
            'last_name': 'نام خانوادگی',
            'email': 'ایمیل',
            'address': 'آدرس پستی پیش‌فرض (اختیاری)',
            'postal_code': 'کد پستی (اختیاری)',
            'avatar': 'تصویر پروفایل',
        }
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'نام'}),
            'last_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'نام خانوادگی'}),
            'email': forms.EmailInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': 'example@mail.com'}),
            'address': forms.Textarea(attrs={'class': 'form-input', 'rows': 3}),
            'postal_code': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr'}),
        }


class AddressForm(forms.ModelForm):
    province = forms.ChoiceField(
        label='استان',
        choices=PROVINCE_CHOICES,
        widget=forms.Select(attrs={
            'class': 'form-input',
            'data-province-select': 'true',
        }),
    )
    city = forms.ChoiceField(
        label='شهر',
        choices=[('', 'ابتدا استان را انتخاب کنید')],
        widget=forms.Select(attrs={
            'class': 'form-input',
            'data-city-select': 'true',
        }),
    )

    class Meta:
        model = Address
        fields = ('title', 'recipient_name', 'phone', 'province', 'city', 'postal_code', 'address', 'is_default')
        labels = {
            'title': 'عنوان آدرس',
            'recipient_name': 'نام و نام خانوادگی گیرنده',
            'phone': 'شماره تماس گیرنده',
            'province': 'استان',
            'city': 'شهر',
            'postal_code': 'کد پستی ۱۰ رقمی',
            'address': 'آدرس دقیق پستی',
            'is_default': 'تنظیم به عنوان آدرس پیش‌فرض',
        }
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثلاً خانه یا محل کار'}),
            'recipient_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'نام گیرنده'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': '09123456789'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-input', 'dir': 'ltr', 'placeholder': '1234567890'}),
            'address': forms.Textarea(attrs={'class': 'form-input', 'rows': 3, 'placeholder': 'خیابان، کوچه، پلاک، واحد'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        province = None
        if self.is_bound:
            province = self.data.get(self.add_prefix('province'))
        elif self.instance and self.instance.pk:
            province = self.instance.province
        elif self.initial:
            province = self.initial.get('province')

        self.fields['city'].choices = get_city_choices(province)
        selected_city = ''
        if self.is_bound:
            selected_city = self.data.get(self.add_prefix('city'), '')
        elif self.instance and self.instance.pk:
            selected_city = self.instance.city
        elif self.initial:
            selected_city = self.initial.get('city', '')
        self.fields['city'].widget.attrs['data-selected-city'] = selected_city or ''

    def clean(self):
        cleaned = super().clean()
        province = cleaned.get('province')
        city = cleaned.get('city')
        if province and province not in IRAN_PROVINCES_CITIES:
            self.add_error('province', 'لطفاً یک استان معتبر انتخاب کنید.')
        if province and city and city not in IRAN_PROVINCES_CITIES.get(province, []):
            self.add_error('city', 'لطفاً یکی از شهرهای استان انتخاب‌شده را برگزینید.')
        return cleaned

    def clean_phone(self):
        phone = normalize_iran_phone(self.cleaned_data.get('phone', ''))
        if len(phone) != 11 or not phone.startswith('09'):
            raise forms.ValidationError('شماره موبایل معتبر وارد کنید (مثال: 09123456789).')
        return phone
