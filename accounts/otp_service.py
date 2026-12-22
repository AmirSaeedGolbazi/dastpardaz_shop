import logging
import secrets
from django.utils import timezone
from .models import PhoneOTP, normalize_iran_phone

logger = logging.getLogger(__name__)


def generate_otp_code(length: int = 6) -> str:
    upper = 10 ** length
    return str(secrets.randbelow(upper - 10 ** (length - 1)) + 10 ** (length - 1))


def send_otp_sms(phone: str, code: str) -> None:
    """
    Currently no SMS panel is connected; log OTP safely in ASCII so servers
    with ASCII stdout/stderr encoding (e.g., cPanel/LiteSpeed) never crash.
    """
    timestamp = timezone.localtime().strftime('%Y-%m-%d %H:%M:%S')
    message = (
        f"\n{'=' * 52}\n"
        f"  [OTP SMS - TEST MODE] DastPardaz Shop\n"
        f"  Phone: {phone}\n"
        f"  Code:  {code}\n"
        f"  Time:  {timestamp}\n"
        f"{'=' * 52}\n"
    )
    logger.warning("OTP TEST MODE | phone=%s code=%s time=%s", phone, code, timestamp)
    try:
        print(message, flush=True)
    except Exception:
        pass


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
