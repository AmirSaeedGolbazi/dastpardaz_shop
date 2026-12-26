from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .forms import AddressForm, LoginForm, OTPVerifyForm, PhoneRequestForm, ProfileForm, UserPasswordForm
from .models import Address, PhoneOTP, User, normalize_iran_phone
from .otp_service import create_and_send_otp


def _safe_next_url(request, raw_url):
    if raw_url and url_has_allowed_host_and_scheme(raw_url, allowed_hosts={request.get_host()}):
        return raw_url
    return None


def _post_login_redirect(user, next_url=None):
    if next_url:
        return redirect(next_url)
    if user.has_panel_access:
        return redirect('panel:dashboard')
    return redirect('accounts:dashboard')


def phone_auth_view(request):
    """ورود / ثبت‌نام با شماره موبایل و کد تأیید یا ورود مستقیم با موبایل و رمز عبور."""
    if request.user.is_authenticated:
        if request.user.has_panel_access:
            return redirect('panel:dashboard')
        return redirect('catalog:home')

    next_url = _safe_next_url(request, request.GET.get('next') or request.POST.get('next'))
    auth_mode = request.POST.get('auth_mode', 'otp') if request.method == 'POST' else None

    form = PhoneRequestForm(request.POST if auth_mode == 'otp' else None)
    password_form = LoginForm(request, data=request.POST if auth_mode == 'password' else None)

    if request.method == 'POST' and auth_mode == 'password':
        if password_form.is_valid():
            user = password_form.get_user()
            login(request, user)
            messages.success(request, 'خوش آمدید!')
            return _post_login_redirect(user, next_url)
    elif request.method == 'POST':
        if form.is_valid():
            phone = form.cleaned_data['phone']
            create_and_send_otp(phone)
            request.session['otp_phone'] = phone
            if next_url:
                request.session['otp_next'] = next_url
            else:
                request.session.pop('otp_next', None)
            messages.info(request, f'کد تأیید برای شماره {phone} ارسال شد (در حالت تست در ترمینال چاپ شده است).')
            return redirect('accounts:verify_otp')

    return render(request, 'accounts/login.html', {
        'form': form,
        'password_form': password_form,
        'next_url': next_url,
    })


def verify_otp_view(request):
    """بررسی کد ۶ رقمی پیامکی و ورود/ایجاد حساب با همان شماره موبایل."""
    phone = request.session.get('otp_phone')
    if not phone:
        messages.warning(request, 'ابتدا شماره موبایل خود را وارد کنید.')
        return redirect('accounts:login')

    form = OTPVerifyForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        code = form.cleaned_data['code']
        otp = PhoneOTP.objects.filter(phone=phone, is_used=False).order_by('-created_at').first()

        if not otp or otp.is_expired:
            messages.error(request, 'کد تأیید منقضی شده است. لطفاً دوباره کد دریافت کنید.')
        elif otp.attempts >= 5:
            otp.is_used = True
            otp.save(update_fields=['is_used'])
            messages.error(request, 'تعداد تلاش‌های اشتباه بیش از حد مجاز بود. لطفاً کد جدید دریافت کنید.')
        elif otp.code != code:
            otp.attempts += 1
            otp.save(update_fields=['attempts'])
            form.add_error('code', 'کد تأیید واردشده اشتباه است.')
        else:
            otp.is_used = True
            otp.save(update_fields=['is_used'])

            normalized = normalize_iran_phone(phone)
            user = User.objects.filter(phone=normalized).first() or User.objects.filter(username=normalized).first()
            is_new_user = False
            if not user:
                user = User(
                    username=normalized,
                    phone=normalized,
                    role=User.Role.BUYER,
                )
                user.set_unusable_password()
                user.save()
                is_new_user = True

            login(request, user)
            request.session.pop('otp_phone', None)
            next_url = _safe_next_url(request, request.session.pop('otp_next', None))

            if next_url:
                messages.success(request, 'با موفقیت وارد شدید.')
                return redirect(next_url)

            if user.has_panel_access:
                messages.success(request, 'خوش آمدید!')
                return redirect('panel:dashboard')

            if is_new_user:
                messages.success(
                    request,
                    'حساب شما با شماره موبایل ساخته شد! همین شماره برای اتصال به بات تلگرام هم استفاده می‌شود. '
                    'می‌توانید الان اطلاعاتتان را تکمیل کنید یا بعداً موقع پرداخت اولین سفارش.'
                )
            else:
                messages.success(request, 'خوش آمدید!')
            return redirect('accounts:dashboard')

    return render(request, 'accounts/verify_otp.html', {
        'form': form,
        'phone': phone,
    })


@require_POST
def resend_otp_view(request):
    phone = request.session.get('otp_phone')
    if not phone:
        return redirect('accounts:login')
    create_and_send_otp(phone)
    messages.info(request, f'کد تأیید جدید برای {phone} ارسال شد (در ترمینال چاپ شده است).')
    return redirect('accounts:verify_otp')


def password_login_view(request):
    """ورود مستقیم با شماره موبایل (یا نام کاربری) و رمز عبور."""
    if request.user.is_authenticated:
        if request.user.has_panel_access:
            return redirect('panel:dashboard')
        return redirect('catalog:home')
    next_url = _safe_next_url(request, request.GET.get('next') or request.POST.get('next'))
    form = LoginForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, 'خوش آمدید!')
        return _post_login_redirect(user, next_url)
    return render(request, 'accounts/password_login.html', {'form': form, 'next_url': next_url})


def signup_view(request):
    """هدایت ثبت‌نام به همان جریان ورود/ثبت‌نام یکپارچه با موبایل."""
    next_url = _safe_next_url(request, request.GET.get('next'))
    if next_url:
        return redirect(f"/accounts/login/?next={next_url}")
    return redirect('accounts:login')


def login_view(request):
    return phone_auth_view(request)


def logout_view(request):
    logout(request)
    messages.info(request, 'با موفقیت خارج شدید.')
    return redirect('catalog:home')


@login_required
def dashboard_view(request):
    if request.user.has_panel_access and not request.GET.get('buyer_view'):
        return redirect('panel:dashboard')
    orders = request.user.shop_orders.all()[:5]
    custom_orders = request.user.custom_orders.all()[:5]
    addresses = request.user.addresses.all()
    tg_account = getattr(request.user, 'telegram_account', None)
    return render(request, 'accounts/dashboard.html', {
        'recent_orders': orders,
        'recent_custom_orders': custom_orders,
        'addresses': addresses,
        'tg_account': tg_account,
        'profile_incomplete': not request.user.has_complete_checkout_profile or not addresses.exists(),
    })


@login_required
def profile_edit_view(request):
    next_url = _safe_next_url(request, request.GET.get('next') or request.POST.get('next'))
    form_type = request.POST.get('form_type', 'profile') if request.method == 'POST' else None

    form = ProfileForm(
        request.POST if form_type == 'profile' else None,
        request.FILES if form_type == 'profile' else None,
        instance=request.user,
    )
    password_form = UserPasswordForm(
        request.user,
        request.POST if form_type == 'password' else None,
    )

    if request.method == 'POST' and form_type == 'password':
        if password_form.is_valid():
            had_password = request.user.has_usable_password()
            password_form.save()
            update_session_auth_hash(request, request.user)
            messages.success(
                request,
                'رمز عبور شما با موفقیت تغییر یافت.' if had_password else 'رمز عبور شما ثبت شد! از این پس می‌توانید با شماره موبایل و رمز عبور هم وارد شوید.',
            )
            if next_url:
                return redirect(next_url)
            return redirect('accounts:profile_edit')
    elif request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, 'اطلاعات پروفایل به‌روزرسانی شد.')
            if next_url:
                return redirect(next_url)
            return redirect('accounts:dashboard')

    return render(request, 'accounts/profile_edit.html', {
        'form': form,
        'password_form': password_form,
        'has_usable_password': request.user.has_usable_password(),
        'next_url': next_url,
    })


@login_required
def address_list_view(request):
    addresses = request.user.addresses.all()
    initial = {
        'recipient_name': request.user.get_full_name() or '',
        'phone': request.user.phone or '',
    }
    form = AddressForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        addr = form.save(commit=False)
        addr.user = request.user
        addr.save()
        messages.success(request, f'آدرس «{addr.title}» با موفقیت ذخیره شد.')
        next_url = _safe_next_url(request, request.GET.get('next'))
        if next_url:
            return redirect(next_url)
        return redirect('accounts:address_list')
    return render(request, 'accounts/address_list.html', {
        'addresses': addresses,
        'form': form,
    })


@login_required
@require_POST
def address_set_default_view(request, pk):
    addr = get_object_or_404(Address, pk=pk, user=request.user)
    addr.is_default = True
    addr.save()
    messages.success(request, f'آدرس «{addr.title}» به عنوان آدرس پیش‌فرض تنظیم شد.')
    return redirect('accounts:address_list')


@login_required
@require_POST
def address_delete_view(request, pk):
    addr = get_object_or_404(Address, pk=pk, user=request.user)
    title = addr.title
    was_default = addr.is_default
    addr.delete()
    if was_default:
        first_remaining = request.user.addresses.first()
        if first_remaining:
            first_remaining.is_default = True
            first_remaining.save(update_fields=['is_default'])
    messages.info(request, f'آدرس «{title}» حذف شد.')
    return redirect('accounts:address_list')
