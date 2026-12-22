import html
import logging
import threading
import requests
from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone
from .models import TelegramNotification, TelegramUser

logger = logging.getLogger(__name__)


def get_user_telegram_chat_id(user):
    account = getattr(user, 'telegram_account', None)
    if account and getattr(account, 'is_active', True):
        return account.chat_id
    return None


def run_in_background(func, *args, **kwargs):
    def _runner():
        close_old_connections()
        try:
            func(*args, **kwargs)
        except Exception as exc:
            logger.exception('Telegram background task failed: %s', exc)
        finally:
            close_old_connections()

    thread = threading.Thread(target=_runner, daemon=True)
    thread.start()
    return thread


def send_telegram_message(chat_id, text, reply_markup=None, notification_type='generic'):
    bot_token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '') or ''
    if not bot_token:
        logger.warning('TELEGRAM_BOT_TOKEN not configured; skipping notification (%s).', notification_type)
        return False

    chat_id_str = str(chat_id)
    tg_user = TelegramUser.objects.filter(chat_id=chat_id_str, is_active=True).first()
    notif = TelegramNotification.objects.create(
        telegram_user=tg_user,
        chat_id=chat_id_str,
        message_type=notification_type,
        text=(text or '')[:500],
    )

    payload = {
        'chat_id': chat_id_str,
        'text': text,
        'parse_mode': 'HTML',
    }
    if reply_markup:
        payload['reply_markup'] = reply_markup

    try:
        response = requests.post(
            f'https://api.telegram.org/bot{bot_token}/sendMessage',
            json=payload,
            timeout=10,
        )
        data = response.json()
        if response.ok and data.get('ok'):
            notif.status = TelegramNotification.Status.SENT
            notif.sent_at = timezone.now()
            notif.save(update_fields=['status', 'sent_at'])
            return True

        notif.status = TelegramNotification.Status.FAILED
        notif.error = str(data)[:1000]
        notif.save(update_fields=['status', 'error'])
        return False
    except requests.RequestException as exc:
        notif.status = TelegramNotification.Status.FAILED
        notif.error = str(exc)[:1000]
        notif.save(update_fields=['status', 'error'])
        return False


def notify_buyer_order_status(order):
    """اطلاع‌رسانی تغییر وضعیت سفارش فروشگاهی به خریدار — بدون نمایش نام کارگاه."""
    chat_id = get_user_telegram_chat_id(order.buyer)
    if not chat_id:
        return False

    status_label = html.escape(order.get_status_display())
    code = html.escape(order.order_code)
    text = f"📦 <b>به‌روزرسانی سفارش {code}</b>\n\nوضعیت جدید: <b>{status_label}</b>\n"
    text += f"💰 مبلغ کل: {int(order.grand_total):,} تومان\n"

    if order.status == 'shipped' and order.tracking_code:
        text += f"\n🚚 سفارش شما به پست تحویل داده شد!\n🔖 کد رهگیری پستی: <code>{html.escape(order.tracking_code)}</code>\n"
    elif order.tracking_code:
        text += f"🔖 کد رهگیری پستی: <code>{html.escape(order.tracking_code)}</code>\n"

    if order.buyer_message:
        text += f"\n💬 پیام دست پرداز شاپ:\n{html.escape(order.buyer_message)}\n"

    site_url = (getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    reply_markup = None
    if site_url.startswith(('http://', 'https://')):
        reply_markup = {
            'inline_keyboard': [[{'text': '🔎 مشاهده سفارش در سایت', 'url': f'{site_url}/orders/my-orders/{order.order_code}/'}]]
        }

    return send_telegram_message(chat_id, text, reply_markup=reply_markup, notification_type='order_status')


def notify_buyer_custom_order_status(custom_order):
    """اطلاع‌رسانی تأیید/رد/قیمت سفارش اختصاصی به خریدار — بدون نام کارگاه."""
    chat_id = get_user_telegram_chat_id(custom_order.buyer)
    if not chat_id:
        return False

    code = html.escape(custom_order.request_code)
    title = html.escape(custom_order.title)
    status_label = html.escape(custom_order.get_status_display())

    icon = '✨'
    if custom_order.status == 'approved':
        icon = '✅'
    elif custom_order.status == 'rejected':
        icon = '❌'
    elif custom_order.status == 'shipped':
        icon = '🚚'

    text = f"{icon} <b>سفارش اختصاصی {code}</b>\n📌 {title}\nوضعیت: <b>{status_label}</b>\n"

    if custom_order.quoted_price:
        text += f"💰 قیمت اعلام‌شده: <b>{int(custom_order.quoted_price):,} تومان</b>\n"
    if custom_order.estimated_days:
        text += f"⏱ زمان ساخت تخمینی: {custom_order.estimated_days} روز\n"
    if custom_order.tracking_code:
        text += f"🔖 کد رهگیری پستی: <code>{html.escape(custom_order.tracking_code)}</code>\n"
    if custom_order.admin_response:
        text += f"\n💬 پیام دست پرداز شاپ:\n{html.escape(custom_order.admin_response)}\n"

    site_url = (getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    reply_markup = None
    if site_url.startswith(('http://', 'https://')):
        reply_markup = {
            'inline_keyboard': [[{'text': '🔎 مشاهده جزئیات در سایت', 'url': f'{site_url}/orders/custom/{custom_order.request_code}/'}]]
        }

    return send_telegram_message(chat_id, text, reply_markup=reply_markup, notification_type='custom_order_status')
