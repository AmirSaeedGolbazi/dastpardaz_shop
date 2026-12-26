import hmac
import json
import logging
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from accounts.models import User, WorkshopProfile, normalize_iran_phone
from catalog.models import Product
from orders.models import CustomOrder, Order, OrderItem
from .models import TelegramUser
from .services import notify_buyer_order_status, run_in_background

logger = logging.getLogger(__name__)


def _verify_secret(data: dict) -> bool:
    expected_secret = getattr(settings, 'TELEGRAM_BOT_WEBHOOK_SECRET', '') or ''
    secret = data.get('secret')
    if not expected_secret or not isinstance(secret, str):
        return False
    return hmac.compare_digest(secret, expected_secret)


def _get_connected_user(data: dict):
    chat_id_str = str(data.get('chat_id') or '').strip()
    if not chat_id_str:
        return None
    tg_user = TelegramUser.objects.filter(chat_id=chat_id_str, is_active=True).select_related('user').first()
    if not tg_user or not tg_user.user.is_active:
        return None
    return tg_user


def _build_permissions_payload(user: User) -> dict:
    workshop = getattr(user, 'workshop_profile', None)
    return {
        'role': user.role,
        'role_display': user.get_role_display(),
        'is_admin': user.is_admin_role,
        'has_panel_access': user.has_panel_access,
        'can_manage_orders': user.has_perm_flag('can_manage_orders'),
        'can_manage_custom_orders': user.has_perm_flag('can_manage_custom_orders'),
        'can_manage_products': user.has_perm_flag('can_manage_products'),
        'is_workshop': bool(workshop and workshop.is_active),
        'workshop_name': workshop.name if (workshop and workshop.is_active) else '',
    }


@csrf_exempt
@require_POST
def telegram_connect(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        logger.warning('Telegram connect: invalid or unconfigured secret')
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    raw_phone = data.get('phone_number')
    chat_id = data.get('chat_id')
    if not raw_phone or not chat_id:
        return JsonResponse({'ok': False, 'error': 'phone_number and chat_id required'}, status=400)

    phone = normalize_iran_phone(str(raw_phone))
    if len(phone) != 11 or not phone.startswith('09'):
        return JsonResponse({'ok': False, 'error': 'Invalid phone number'}, status=400)

    user = User.objects.filter(phone=phone).first() or User.objects.filter(username=phone).first()
    if not user:
        return JsonResponse({'ok': False, 'error': 'User not found'}, status=404)

    chat_id_str = str(chat_id).strip()
    existing = TelegramUser.objects.filter(chat_id=chat_id_str).exclude(user=user).first()
    if existing:
        return JsonResponse({'ok': False, 'error': 'Chat already linked'}, status=409)

    TelegramUser.objects.filter(user=user, is_active=True).exclude(chat_id=chat_id_str).update(is_active=False)
    tg_user, created = TelegramUser.objects.update_or_create(
        chat_id=chat_id_str,
        defaults={
            'user': user,
            'telegram_username': str(data.get('username') or '')[:100],
            'telegram_first_name': str(data.get('first_name') or '')[:100],
            'phone_shared': phone,
            'is_active': True,
        },
    )
    return JsonResponse({
        'ok': True,
        'user_id': user.id,
        'full_name': user.get_full_name() or user.phone,
        'created': created,
        'permissions': _build_permissions_payload(user),
    })


@csrf_exempt
@require_POST
def telegram_me(request):
    """دریافت نقش و دسترسی‌های فعلی کاربر متصل به تلگرام."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    user = tg_user.user
    return JsonResponse({
        'ok': True,
        'full_name': user.get_full_name() or user.phone or user.username,
        'permissions': _build_permissions_payload(user),
    })


@csrf_exempt
@require_POST
def telegram_buyer_orders(request):
    """دریافت وضعیت سفارش‌های فروشگاهی خریدار — بدون هیچ اطلاعاتی از کارگاه‌ها."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    orders = Order.objects.filter(buyer=tg_user.user).order_by('-created_at')[:10]
    payload = [
        {
            'order_code': o.order_code,
            'status': o.status,
            'status_display': o.get_status_display(),
            'total_amount': int(o.grand_total),
            'tracking_code': o.tracking_code or '',
            'buyer_message': o.buyer_message or '',
            'created_at': o.created_at.strftime('%Y-%m-%d %H:%M'),
        }
        for o in orders
    ]
    return JsonResponse({'ok': True, 'orders': payload})


@csrf_exempt
@require_POST
def telegram_buyer_custom_orders(request):
    """دریافت وضعیت سفارش‌های اختصاصی خریدار (تأیید/رد/قیمت) — بدون اطلاعات کارگاه."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    custom_orders = CustomOrder.objects.filter(buyer=tg_user.user).order_by('-created_at')[:10]
    payload = [
        {
            'request_code': co.request_code,
            'title': co.title,
            'status': co.status,
            'status_display': co.get_status_display(),
            'quoted_price': int(co.quoted_price) if co.quoted_price else None,
            'estimated_days': co.estimated_days,
            'tracking_code': co.tracking_code or '',
            'admin_response': co.admin_response or '',
            'created_at': co.created_at.strftime('%Y-%m-%d %H:%M'),
        }
        for co in custom_orders
    ]
    return JsonResponse({'ok': True, 'custom_orders': payload})


# ==================== اندپوینت‌های ادمین، فروش و کارگاه در تلگرام ====================

@csrf_exempt
@require_POST
def telegram_staff_pending_orders(request):
    """لیست سفارش‌های فروشگاهی منتظر تایید برای مدیران کل و کارمندان فروش."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    if not tg_user.user.has_perm_flag('can_manage_orders'):
        return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)

    orders = Order.objects.filter(status=Order.Status.PENDING).prefetch_related('items').order_by('-created_at')[:10]
    payload = []
    for o in orders:
        items_list = [
            {
                'title': it.product_title,
                'variant_title': it.variant_title or '',
                'quantity': it.quantity,
            }
            for it in o.items.all()
        ]
        payload.append({
            'id': o.id,
            'order_code': o.order_code,
            'full_name': o.full_name,
            'phone': o.phone,
            'city': f"{o.province + '، ' if o.province else ''}{o.city}",
            'total_amount': int(o.grand_total),
            'is_paid': o.is_paid,
            'status': o.status,
            'status_display': o.get_status_display(),
            'items': items_list,
            'created_at': o.created_at.strftime('%Y-%m-%d %H:%M'),
        })
    return JsonResponse({'ok': True, 'orders': payload})


@csrf_exempt
@require_POST
def telegram_staff_order_action(request):
    """تایید سریع سفارش فروشگاهی از داخل بات تلگرام توسط ادمین یا مسئول سفارش."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    if not tg_user.user.has_perm_flag('can_manage_orders'):
        return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)

    order_code = str(data.get('order_code') or '').strip()
    action = str(data.get('action') or '').strip()
    if not order_code or action not in {'confirm'}:
        return JsonResponse({'ok': False, 'error': 'Invalid order_code or action'}, status=400)

    order = Order.objects.select_related('buyer').filter(order_code=order_code).first()
    if not order:
        return JsonResponse({'ok': False, 'error': 'Order not found'}, status=404)

    if order.status != Order.Status.PENDING:
        return JsonResponse({
            'ok': True,
            'already_updated': True,
            'order_code': order.order_code,
            'status': order.status,
            'status_display': order.get_status_display(),
        })

    with transaction.atomic():
        order.status = Order.Status.CONFIRMED
        order.save(update_fields=['status'])
        transaction.on_commit(lambda oid=order.pk: run_in_background(
            lambda: notify_buyer_order_status(Order.objects.select_related('buyer').get(pk=oid))
        ))

    return JsonResponse({
        'ok': True,
        'already_updated': False,
        'order_code': order.order_code,
        'status': order.status,
        'status_display': order.get_status_display(),
    })


@csrf_exempt
@require_POST
def telegram_staff_pending_custom_orders(request):
    """لیست سفارش‌های اختصاصی منتظر بررسی برای مدیران کل و کارمندان فروش."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    if not tg_user.user.has_perm_flag('can_manage_custom_orders'):
        return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)

    custom_orders = (
        CustomOrder.objects.filter(status=CustomOrder.Status.PENDING)
        .select_related('buyer', 'category', 'ai_detected_category')
        .order_by('-created_at')[:10]
    )
    payload = [
        {
            'id': co.id,
            'request_code': co.request_code,
            'title': co.title,
            'buyer_name': co.buyer.get_full_name() or co.buyer.phone,
            'budget_max': int(co.buyer_budget_max) if co.buyer_budget_max else None,
            'deadline': co.desired_deadline or '',
            'status_display': co.get_status_display(),
            'created_at': co.created_at.strftime('%Y-%m-%d %H:%M'),
        }
        for co in custom_orders
    ]
    return JsonResponse({'ok': True, 'custom_orders': payload})


@csrf_exempt
@require_POST
def telegram_workshop_orders(request):
    """لیست سفارش‌های مربوط به محصولات یک کارگاه (فقط اقلام همان کارگاه)."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    workshop = getattr(tg_user.user, 'workshop_profile', None)
    if not workshop or not workshop.is_active:
        return JsonResponse({'ok': False, 'error': 'Not a workshop account'}, status=403)

    items = (
        OrderItem.objects.filter(workshop=workshop)
        .exclude(order__status__in=[Order.Status.CANCELLED, Order.Status.AWAITING_PAYMENT])
        .select_related('order')
        .order_by('-order__created_at')[:15]
    )

    orders_grouped = {}
    for it in items:
        o = it.order
        bucket = orders_grouped.setdefault(o.order_code, {
            'order_code': o.order_code,
            'status': o.status,
            'status_display': o.get_status_display(),
            'created_at': o.created_at.strftime('%Y-%m-%d %H:%M'),
            'items': [],
        })
        bucket['items'].append({
            'title': it.product_title,
            'variant_title': it.variant_title or '',
            'quantity': it.quantity,
        })

    custom_orders = (
        CustomOrder.objects.filter(assigned_workshop=workshop)
        .exclude(status__in=[CustomOrder.Status.REJECTED, CustomOrder.Status.CANCELLED])
        .order_by('-created_at')[:10]
    )
    custom_payload = [
        {
            'request_code': co.request_code,
            'title': co.title,
            'status_display': co.get_status_display(),
            'estimated_days': co.estimated_days,
        }
        for co in custom_orders
    ]

    return JsonResponse({
        'ok': True,
        'workshop_name': workshop.name,
        'shop_orders': list(orders_grouped.values()),
        'custom_orders': custom_payload,
    })


@csrf_exempt
@require_POST
def telegram_admin_stats(request):
    """آمار کلی فروشگاه در تلگرام مخصوص ادمین کل."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON'}, status=400)

    if not _verify_secret(data):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)

    tg_user = _get_connected_user(data)
    if not tg_user:
        return JsonResponse({'ok': False, 'error': 'Not connected'}, status=404)

    if not tg_user.user.is_admin_role:
        return JsonResponse({'ok': False, 'error': 'Forbidden'}, status=403)

    paid_sum = (
        Order.objects.filter(is_paid=True)
        .exclude(status=Order.Status.CANCELLED)
        .aggregate(total=Sum('total_amount'))['total']
        or 0
    )
    return JsonResponse({
        'ok': True,
        'stats': {
            'users_count': User.objects.count(),
            'products_count': Product.objects.filter(is_active=True).count(),
            'workshops_count': WorkshopProfile.objects.filter(is_active=True).count(),
            'orders_pending': Order.objects.filter(status=Order.Status.PENDING).count(),
            'orders_confirmed': Order.objects.filter(status__in=[Order.Status.CONFIRMED, Order.Status.PREPARING]).count(),
            'custom_pending': CustomOrder.objects.filter(status=CustomOrder.Status.PENDING).count(),
            'paid_revenue': int(paid_sum),
        },
    })
