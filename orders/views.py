import uuid
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from accounts.forms import AddressForm
from accounts.models import Address
from catalog.models import Product, ProductVariant
from telegram_bot.services import (
    notify_staff_new_custom_order,
    notify_staff_new_order,
    notify_workshop_new_order,
    run_in_background,
)
from .ai_services import analyze_custom_order_image
from .cart import Cart
from .forms import CheckoutBuyerProfileForm, CustomOrderForm, OrderCancelForm
from .models import CustomOrder, Order, OrderItem, RefundStatus


def cart_detail_view(request):
    cart = Cart(request)
    return render(request, 'orders/cart.html', {'cart': cart})


@require_POST
def cart_add_view(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    variant_id = (request.POST.get('variant_id') or '').strip()
    variant = None

    if product.has_variants:
        if variant_id.isdigit():
            variant = product.variants.filter(id=int(variant_id), is_active=True).first()
        if not variant:
            variant = product.active_variants.first()
        if not variant or variant.stock <= 0:
            messages.error(request, 'متأسفانه این مدل/تنوع در حال حاضر ناموجود است.')
            return redirect(product.get_absolute_url())
    else:
        if product.stock <= 0:
            messages.error(request, 'متأسفانه این محصول ناموجود است.')
            return redirect(product.get_absolute_url())

    try:
        quantity = max(1, int(request.POST.get('quantity', 1)))
    except ValueError:
        quantity = 1
    override = request.POST.get('override') == '1'
    cart = Cart(request)
    cart.add(product=product, variant=variant, quantity=quantity, override_quantity=override)
    label = f'«{product.title} — {variant.display_name}»' if variant else f'«{product.title}»'
    messages.success(request, f'{label} به سبد خرید اضافه شد.')
    next_url = request.POST.get('next')
    if next_url:
        return redirect(next_url)
    return redirect('orders:cart')


@require_POST
def cart_remove_view(request, product_id):
    cart = Cart(request)
    cart_key = (request.POST.get('cart_key') or '').strip()
    variant_id = (request.POST.get('variant_id') or '').strip()
    if cart_key:
        cart.remove_by_key(cart_key)
    else:
        cart.remove(product_id, int(variant_id) if variant_id.isdigit() else None)
    messages.info(request, 'محصول از سبد خرید حذف شد.')
    return redirect('orders:cart')


@login_required
def checkout_view(request):
    cart = Cart(request)
    items = list(cart)
    if not items:
        messages.warning(request, 'سبد خرید شما خالی است.')
        return redirect('catalog:product_list')

    user = request.user
    addresses = list(user.addresses.all())
    default_address = next((a for a in addresses if a.is_default), addresses[0] if addresses else None)

    profile_form = CheckoutBuyerProfileForm(
        request.POST if request.method == 'POST' else None,
        prefix='profile',
        initial={
            'first_name': user.first_name or '',
            'last_name': user.last_name or '',
            'email': user.email or '',
        },
    )
    address_form = AddressForm(
        request.POST if request.method == 'POST' else None,
        prefix='new_addr',
        initial={
            'recipient_name': user.get_full_name() or '',
            'phone': user.phone or '',
        },
    )

    selected_mode = request.POST.get('address_mode') if request.method == 'POST' else (
        'existing' if addresses else 'new'
    )
    selected_address_id = request.POST.get('selected_address') if request.method == 'POST' else (
        str(default_address.id) if default_address else ''
    )
    customer_note = request.POST.get('customer_note', '').strip() if request.method == 'POST' else ''
    cart_total = sum(item['total_price'] for item in items)

    if request.method == 'POST':
        profile_valid = profile_form.is_valid()
        chosen_address = None
        addr_valid = False

        if selected_mode == 'existing' and addresses:
            chosen_address = next((a for a in addresses if str(a.id) == str(selected_address_id)), None)
            if chosen_address:
                addr_valid = True
            else:
                messages.error(request, 'لطفاً یکی از آدرس‌های ذخیره‌شده را انتخاب کنید یا آدرس جدید اضافه نمایید.')
        else:
            selected_mode = 'new'
            if address_form.is_valid():
                addr_valid = True

        if profile_valid and addr_valid:
            with transaction.atomic():
                # به‌روزرسانی اطلاعات پروفایل خریدار در صورت تغییر یا تکمیل
                user.first_name = profile_form.cleaned_data['first_name'].strip()
                user.last_name = profile_form.cleaned_data['last_name'].strip()
                user.email = profile_form.cleaned_data['email'].strip()
                user.save(update_fields=['first_name', 'last_name', 'email'])

                if selected_mode == 'new':
                    chosen_address = address_form.save(commit=False)
                    chosen_address.user = user
                    chosen_address.save()

                payment_ref = f"SIM-{uuid.uuid4().hex[:8].upper()}"
                order = Order.objects.create(
                    buyer=user,
                    full_name=chosen_address.recipient_name,
                    phone=chosen_address.phone,
                    email=user.email,
                    province=chosen_address.province,
                    city=chosen_address.city,
                    address=chosen_address.address,
                    postal_code=chosen_address.postal_code,
                    customer_note=customer_note,
                    total_amount=cart_total,
                    shipping_cost=0,
                    # شبیه‌سازی درگاه پرداخت تا زمان اتصال درگاه بانکی واقعی
                    is_paid=True,
                    paid_at=timezone.now(),
                    payment_ref=payment_ref,
                    status=Order.Status.PENDING,
                )

                for item in items:
                    product = Product.objects.select_for_update().get(pk=item['product'].pk)
                    variant = None
                    if item.get('variant'):
                        variant = ProductVariant.objects.select_for_update().get(pk=item['variant'].pk)
                        qty = min(item['quantity'], variant.stock)
                        if qty <= 0:
                            continue
                        unit_price = variant.final_price
                        variant_title = variant.display_name
                        variant.stock = max(0, variant.stock - qty)
                        variant.save(update_fields=['stock'])
                        product.sync_from_variants()
                    else:
                        qty = min(item['quantity'], product.stock)
                        if qty <= 0:
                            continue
                        unit_price = product.final_price
                        variant_title = ''
                        product.stock = max(0, product.stock - qty)
                        product.save(update_fields=['stock'])

                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        variant=variant,
                        variant_title=variant_title,
                        workshop=product.workshop,  # داخلی — خریدار نمی‌بیند
                        product_title=product.title,
                        unit_price=unit_price,
                        quantity=qty,
                    )

                cart.clear()
                transaction.on_commit(lambda oid=order.pk: run_in_background(
                    lambda: (
                        notify_staff_new_order(Order.objects.prefetch_related('items').get(pk=oid)),
                        notify_workshop_new_order(Order.objects.prefetch_related('items__workshop__user').get(pk=oid)),
                    )
                ))

            return redirect('orders:payment_success', order_code=order.order_code)

    return render(request, 'orders/checkout.html', {
        'profile_form': profile_form,
        'address_form': address_form,
        'addresses': addresses,
        'selected_mode': selected_mode,
        'selected_address_id': selected_address_id,
        'customer_note': customer_note,
        'profile_incomplete': not user.has_complete_checkout_profile,
        'cart_items': items,
        'cart_total': cart_total,
    })


@login_required
def payment_success_view(request, order_code):
    order = get_object_or_404(
        Order.objects.prefetch_related('items__product'),
        order_code=order_code,
        buyer=request.user,
    )
    return render(request, 'orders/payment_success.html', {'order': order})


@login_required
def order_list_view(request):
    orders = request.user.shop_orders.prefetch_related('items').all()
    return render(request, 'orders/order_list.html', {'orders': orders})


@login_required
def order_detail_view(request, order_code):
    order = get_object_or_404(
        Order.objects.prefetch_related('items__product'),
        order_code=order_code,
        buyer=request.user,
    )
    return render(request, 'orders/order_detail.html', {'order': order})


@login_required
def order_cancel_view(request, order_code):
    order = get_object_or_404(
        Order.objects.prefetch_related('items__product'),
        order_code=order_code,
        buyer=request.user,
    )
    if order.status == Order.Status.CANCELLED:
        return redirect('orders:order_cancelled', order_code=order.order_code)
    if not order.can_buyer_cancel:
        messages.error(request, 'این سفارش ارسال یا تحویل شده است و دیگر امکان لغو آن وجود ندارد.')
        return redirect('orders:order_detail', order_code=order.order_code)

    form = OrderCancelForm(request.POST or None, require_sheba=order.is_paid)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order.pk)
            if not order.can_buyer_cancel:
                messages.error(request, 'امکان لغو این سفارش وجود ندارد.')
                return redirect('orders:order_detail', order_code=order.order_code)
            order.status = Order.Status.CANCELLED
            order.cancelled_at = timezone.now()
            order.cancel_reason = form.cleaned_data.get('cancel_reason', '').strip()
            if order.is_paid:
                order.refund_sheba = form.cleaned_data['refund_sheba']
                order.refund_status = RefundStatus.PENDING
            order.save(update_fields=['status', 'cancelled_at', 'cancel_reason', 'refund_sheba', 'refund_status'])

            # بازگرداندن موجودی محصولات و تنوع‌ها
            for item in order.items.select_related('product', 'variant').all():
                if item.variant_id:
                    variant = ProductVariant.objects.select_for_update().get(pk=item.variant_id)
                    variant.stock += item.quantity
                    variant.save(update_fields=['stock'])
                    if item.product_id:
                        item.product.sync_from_variants()
                elif item.product_id:
                    product = Product.objects.select_for_update().get(pk=item.product_id)
                    product.stock += item.quantity
                    product.save(update_fields=['stock'])

        return redirect('orders:order_cancelled', order_code=order.order_code)

    return render(request, 'orders/order_cancel.html', {
        'form': form,
        'order_type': 'shop',
        'order_code': order.order_code,
        'order_title': f'سفارش {order.order_code}',
        'refund_amount': order.grand_total if order.is_paid else 0,
        'back_url': 'orders:order_detail',
    })


@login_required
def order_cancelled_view(request, order_code):
    order = get_object_or_404(Order, order_code=order_code, buyer=request.user)
    if order.status != Order.Status.CANCELLED:
        return redirect('orders:order_detail', order_code=order.order_code)
    return render(request, 'orders/order_cancelled.html', {
        'order_type': 'shop',
        'order_code': order.order_code,
        'order_title': f'سفارش {order.order_code}',
        'cancelled_at': order.cancelled_at,
        'cancel_reason': order.cancel_reason,
        'refund_amount': order.grand_total if order.is_paid else 0,
        'refund_sheba_display': order.refund_sheba_display,
        'refund_status_display': order.get_refund_status_display(),
        'detail_url_name': 'orders:order_detail',
    })


@login_required
def custom_order_create_view(request):
    form = CustomOrderForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        custom_order = form.save(commit=False)
        custom_order.buyer = request.user
        if custom_order.reference_image:
            detected_cat, ai_notes = analyze_custom_order_image(custom_order.reference_image)
            if detected_cat:
                custom_order.ai_detected_category = detected_cat
                if not custom_order.category:
                    custom_order.category = detected_cat
            if ai_notes:
                custom_order.ai_notes = ai_notes
        custom_order.save()
        transaction.on_commit(lambda cid=custom_order.pk: run_in_background(
            lambda: notify_staff_new_custom_order(CustomOrder.objects.select_related('buyer').get(pk=cid))
        ))
        messages.success(
            request,
            f'سفارش اختصاصی شما با کد {custom_order.request_code} ثبت شد. پس از بررسی قیمت و زمان ساخت اعلام می‌شود.',
        )
        return redirect('orders:custom_order_detail', request_code=custom_order.request_code)
    return render(request, 'orders/custom_order_create.html', {'form': form})


@login_required
def custom_order_list_view(request):
    custom_orders = request.user.custom_orders.select_related('category', 'ai_detected_category').all()
    return render(request, 'orders/custom_order_list.html', {'custom_orders': custom_orders})


@login_required
def custom_order_detail_view(request, request_code):
    # خریدار نام کارگاه تخصیص‌یافته را نمی‌بیند!
    custom_order = get_object_or_404(
        CustomOrder.objects.select_related('category', 'ai_detected_category'),
        request_code=request_code,
        buyer=request.user,
    )
    return render(request, 'orders/custom_order_detail.html', {'custom_order': custom_order})


@login_required
@require_POST
def custom_order_pay_deposit_view(request, request_code):
    custom_order = get_object_or_404(CustomOrder, request_code=request_code, buyer=request.user)
    if not custom_order.can_pay_deposit:
        messages.warning(request, 'در حال حاضر امکان پرداخت بیعانه برای این سفارش وجود ندارد.')
        return redirect('orders:custom_order_detail', request_code=custom_order.request_code)

    custom_order.deposit_paid = True
    custom_order.deposit_paid_at = timezone.now()
    custom_order.deposit_payment_ref = f"DEP-{uuid.uuid4().hex[:8].upper()}"
    custom_order.save(update_fields=['deposit_paid', 'deposit_paid_at', 'deposit_payment_ref'])
    messages.success(
        request,
        f'پرداخت بیعانه ۳۳٪ ({custom_order.deposit_amount:,} تومان) با کد پیگیری {custom_order.deposit_payment_ref} تأیید شد.',
    )
    return redirect('orders:custom_order_detail', request_code=custom_order.request_code)


@login_required
@require_POST
def custom_order_pay_final_view(request, request_code):
    custom_order = get_object_or_404(CustomOrder, request_code=request_code, buyer=request.user)
    if not custom_order.can_pay_final:
        messages.warning(request, 'در حال حاضر امکان تسویه باقی‌مانده ۶۷٪ برای این سفارش وجود ندارد.')
        return redirect('orders:custom_order_detail', request_code=custom_order.request_code)

    custom_order.final_paid = True
    custom_order.final_paid_at = timezone.now()
    custom_order.final_payment_ref = f"FIN-{uuid.uuid4().hex[:8].upper()}"
    custom_order.save(update_fields=['final_paid', 'final_paid_at', 'final_payment_ref'])
    messages.success(
        request,
        f'تسویه باقی‌مانده ۶۷٪ ({custom_order.final_amount:,} تومان) با کد پیگیری {custom_order.final_payment_ref} تأیید شد.',
    )
    return redirect('orders:custom_order_detail', request_code=custom_order.request_code)


@login_required
def custom_order_cancel_view(request, request_code):
    custom_order = get_object_or_404(CustomOrder, request_code=request_code, buyer=request.user)
    if custom_order.status == CustomOrder.Status.CANCELLED:
        return redirect('orders:custom_order_cancelled', request_code=custom_order.request_code)
    if not custom_order.can_buyer_cancel:
        messages.error(request, 'پس از شروع ساخت سفارش اختصاصی، امکان لغو آن وجود ندارد.')
        return redirect('orders:custom_order_detail', request_code=custom_order.request_code)

    refund_amount = custom_order.paid_amount_total
    form = OrderCancelForm(request.POST or None, require_sheba=(refund_amount > 0))
    if request.method == 'POST' and form.is_valid():
        custom_order.status = CustomOrder.Status.CANCELLED
        custom_order.cancelled_at = timezone.now()
        custom_order.cancel_reason = form.cleaned_data.get('cancel_reason', '').strip()
        if refund_amount > 0:
            custom_order.refund_sheba = form.cleaned_data['refund_sheba']
            custom_order.refund_status = RefundStatus.PENDING
        custom_order.save(update_fields=['status', 'cancelled_at', 'cancel_reason', 'refund_sheba', 'refund_status'])
        return redirect('orders:custom_order_cancelled', request_code=custom_order.request_code)

    return render(request, 'orders/order_cancel.html', {
        'form': form,
        'order_type': 'custom',
        'order_code': custom_order.request_code,
        'order_title': f'سفارش اختصاصی {custom_order.title} ({custom_order.request_code})',
        'refund_amount': refund_amount,
        'back_url': 'orders:custom_order_detail',
    })


@login_required
def custom_order_cancelled_view(request, request_code):
    custom_order = get_object_or_404(CustomOrder, request_code=request_code, buyer=request.user)
    if custom_order.status != CustomOrder.Status.CANCELLED:
        return redirect('orders:custom_order_detail', request_code=custom_order.request_code)
    return render(request, 'orders/order_cancelled.html', {
        'order_type': 'custom',
        'order_code': custom_order.request_code,
        'order_title': f'سفارش اختصاصی {custom_order.title} ({custom_order.request_code})',
        'cancelled_at': custom_order.cancelled_at,
        'cancel_reason': custom_order.cancel_reason,
        'refund_amount': custom_order.paid_amount_total,
        'refund_sheba_display': custom_order.refund_sheba_display,
        'refund_status_display': custom_order.get_refund_status_display(),
        'detail_url_name': 'orders:custom_order_detail',
    })
