import secrets
from django.utils import timezone
from .models import PhoneOTP, normalize_iran_phone


def generate_otp_code(length: int = 6) -> str:
    upper = 10 ** length
    return str(secrets.randbelow(upper - 10 ** (length - 1)) + 10 ** (length - 1))


def send_otp_sms(phone: str, code: str) -> None:
    """
    فعلاً پنل پیامکی متصل نیست؛ کد تأیید مستقیماً در ترمینال چاپ می‌شود.
    بعداً می‌توانید منطق ارسال با قاصدک/کاوه‌نگار را همین‌جا جایگزین کنید.
    """
    border = '=' * 52
    print(f"\n{border}", flush=True)
    print(f"  [OTP SMS - TEST MODE] دست پرداز شاپ", flush=True)
    print(f"  شماره موبایل: {phone}", flush=True)
    print(f"  کد تأیید دو مرحله‌ای: {code}", flush=True)
    print(f"  زمان: {timezone.localtime().strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    print(f"{border}\n", flush=True)


def create_and_send_otp(raw_phone: str) -> PhoneOTP:
    phone = normalize_iran_phone(raw_phone)
    # کدهای قبلی استفاده نشده این شماره را منقضی می‌کنیم
    PhoneOTP.objects.filter(phone=phone, is_used=False).update(is_used=True)
    code = generate_otp_code(6)
    otp = PhoneOTP.objects.create(
        phone=phone,
        code=code,
        expires_at=PhoneOTP.default_expiry(minutes=2),
    )
    send_otp_sms(phone, code)
    return otp
