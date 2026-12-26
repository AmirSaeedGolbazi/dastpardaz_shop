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


def _get_staff_telegram_chat_ids(permission_flag: str | None = None):
    """دریافت chat_id های مدیران کل و کارکنان دارای مجوز مشخص."""
    from accounts.models import User

    qs = TelegramUser.objects.filter(is_active=True, user__is_active=True).select_related('user')
    chat_ids = []
    seen = set()
    for tg in qs:
        u = tg.user
        allowed = u.is_superuser or u.role == User.Role.ADMIN
        if permission_flag and not allowed:
            allowed = bool(getattr(u, permission_flag, False))
        if allowed and tg.chat_id not in seen:
            seen.add(tg.chat_id)
            chat_ids.append(tg.chat_id)
    return chat_ids


def notify_staff_new_order(order):
    """اطلاع‌رسانی سفارش جدید فروشگاهی به ادمین کل و مدیران سفارش با دکمه تایید سریع."""
    chat_ids = _get_staff_telegram_chat_ids('can_manage_orders')
    if not chat_ids:
        return 0

    code = html.escape(order.order_code)
    buyer_name = html.escape(order.full_name)
    phone = html.escape(order.phone)
    location = html.escape(f"{order.province + '، ' if order.province else ''}{order.city}")
    items_lines = []
    for item in order.items.all():
        v_txt = f" ({html.escape(item.variant_title)})" if item.variant_title else ""
        items_lines.append(f"• {html.escape(item.product_title)}{v_txt} × {item.quantity}")

    text = (
        f"🛒 <b>سفارش جدید ثبت و پرداخت شد!</b>\n\n"
        f"🔖 کد سفارش: <code>{code}</code>\n"
        f"👤 خریدار: {buyer_name} (<code>{phone}</code>)\n"
        f"📍 شهر: {location}\n"
        f"💰 مبلغ: <b>{int(order.grand_total):,} تومان</b>\n"
        f"📌 وضعیت فعلی: <b>{html.escape(order.get_status_display())}</b>\n\n"
        f"<b>اقلام:</b>\n" + "\n".join(items_lines[:8])
    )

    buttons = [[{'text': '✅ تایید سفارش', 'callback_data': f'confirm_order:{order.order_code}'}]]
    site_url = (getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    if site_url.startswith(('http://', 'https://')):
        buttons.append([{'text': '🔎 بررسی در پنل مدیریت', 'url': f'{site_url}/panel/orders/{order.pk}/'}])
    reply_markup = {'inline_keyboard': buttons}

    sent = 0
    for cid in chat_ids:
        if send_telegram_message(cid, text, reply_markup=reply_markup, notification_type='staff_new_order'):
            sent += 1
    return sent


def notify_staff_new_custom_order(custom_order):
    """اطلاع‌رسانی ثبت سفارش اختصاصی جدید به ادمین کل و مدیران سفارش‌های اختصاصی."""
    chat_ids = _get_staff_telegram_chat_ids('can_manage_custom_orders')
    if not chat_ids:
        return 0

    text = (
        f"✨ <b>درخواست سفارش اختصاصی جدید!</b>\n\n"
        f"🔖 کد درخواست: <code>{html.escape(custom_order.request_code)}</code>\n"
        f"📌 عنوان: <b>{html.escape(custom_order.title)}</b>\n"
        f"👤 خریدار: {html.escape(custom_order.buyer.get_full_name() or custom_order.buyer.phone)}\n"
    )
    if custom_order.buyer_budget_max:
        text += f"💰 سقف بودجه: {int(custom_order.buyer_budget_max):,} تومان\n"
    if custom_order.desired_deadline:
        text += f"⏱ زمان مدنظر: {html.escape(custom_order.desired_deadline)}\n"

    site_url = (getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    reply_markup = None
    if site_url.startswith(('http://', 'https://')):
        reply_markup = {
            'inline_keyboard': [[{'text': '🔎 بررسی و قیمت‌گذاری در پنل', 'url': f'{site_url}/panel/custom-orders/{custom_order.pk}/'}]]
        }

    sent = 0
    for cid in chat_ids:
        if send_telegram_message(cid, text, reply_markup=reply_markup, notification_type='staff_new_custom_order'):
            sent += 1
    return sent


def notify_workshop_new_order(order):
    """اطلاع‌رسانی سفارش محصولات هر کارگاه به مدیر همان کارگاه (فقط اقلام خودش)."""
    grouped = {}
    for item in order.items.select_related('workshop__user').all():
        if not item.workshop_id or not item.workshop or not item.workshop.is_active:
            continue
        grouped.setdefault(item.workshop, []).append(item)

    site_url = (getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    sent = 0
    for workshop, ws_items in grouped.items():
        chat_id = get_user_telegram_chat_id(workshop.user)
        if not chat_id:
            continue
        lines = []
        for it in ws_items:
            v_txt = f" — <i>{html.escape(it.variant_title)}</i>" if it.variant_title else ""
            lines.append(f"• <b>{html.escape(it.product_title)}</b>{v_txt} × {it.quantity}")

        text = (
            f"🏭 <b>سفارش جدید برای کارگاه «{html.escape(workshop.name)}»</b>\n\n"
            f"🔖 کد سفارش: <code>{html.escape(order.order_code)}</code>\n"
            f"📌 وضعیت: {html.escape(order.get_status_display())}\n\n"
            f"<b>محصولات کارگاه شما:</b>\n" + "\n".join(lines)
        )
        reply_markup = None
        if site_url.startswith(('http://', 'https://')):
            reply_markup = {
                'inline_keyboard': [[{'text': '🏭 ورود به پنل کارگاه', 'url': f'{site_url}/panel/'}]]
            }
        if send_telegram_message(chat_id, text, reply_markup=reply_markup, notification_type='workshop_new_order'):
            sent += 1
    return sent


def notify_workshop_assigned_custom_order(custom_order):
    """اطلاع‌رسانی تخصیص سفارش اختصاصی به مدیر کارگاه مربوطه."""
    workshop = custom_order.assigned_workshop
    if not workshop or not workshop.is_active:
        return False
    chat_id = get_user_telegram_chat_id(workshop.user)
    if not chat_id:
        return False

    text = (
        f"✨ <b>سفارش اختصاصی به کارگاه «{html.escape(workshop.name)}» محول شد</b>\n\n"
        f"🔖 کد: <code>{html.escape(custom_order.request_code)}</code>\n"
        f"📌 عنوان: <b>{html.escape(custom_order.title)}</b>\n"
        f"📝 توضیحات: {html.escape((custom_order.description or '')[:350])}\n"
    )
    if custom_order.estimated_days:
        text += f"⏱ مهلت تخمینی: {custom_order.estimated_days} روز\n"

    return send_telegram_message(chat_id, text, notification_type='workshop_custom_order')
