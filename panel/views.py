from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from accounts.decorators import panel_access_required, panel_permission_required
from accounts.models import User, WorkshopProfile
from catalog.models import Category, Product, ProductImage
from orders.models import CustomOrder, Order
from telegram_bot.services import (
    notify_buyer_custom_order_status,
    notify_buyer_order_status,
    run_in_background,
)
from .forms import (
    PanelCategoryForm,
    PanelCustomOrderUpdateForm,
    PanelOrderUpdateForm,
    PanelProductForm,
    PanelUserCreateForm,
    PanelUserPermissionForm,
    PanelWorkshopCreateForm,
)


def _get_user_workshop(user):
    return getattr(user, 'workshop_profile', None)


@panel_access_required
def dashboard_view(request):
    user = request.user
    workshop = _get_user_workshop(user)

    if user.is_admin_role or user.can_manage_workshops:
        products_qs = Product.objects.all()
    elif workshop:
        products_qs = Product.objects.filter(workshop=workshop)
    else:
        products_qs = Product.objects.none()

    stats = {
        'products_count': products_qs.count(),
        'categories_count': Category.objects.count(),
        'orders_pending': Order.objects.filter(status='pending').count() if user.has_perm_flag('can_manage_orders') else None,
        'orders_total': Order.objects.count() if user.has_perm_flag('can_manage_orders') else None,
        'custom_pending': CustomOrder.objects.filter(status='pending').count() if user.has_perm_flag('can_manage_custom_orders') else None,
        'workshops_count': WorkshopProfile.objects.count() if user.has_perm_flag('can_manage_workshops') else None,
        'users_count': User.objects.count() if user.has_perm_flag('can_manage_users') else None,
    }
    recent_orders = Order.objects.all()[:6] if user.has_perm_flag('can_manage_orders') else []
    recent_custom = CustomOrder.objects.all()[:6] if user.has_perm_flag('can_manage_custom_orders') else []
    return render(request, 'panel/dashboard.html', {
        'stats': stats,
        'recent_orders': recent_orders,
        'recent_custom': recent_custom,
        'workshop': workshop,
    })


# ==================== محصولات ====================
@panel_permission_required('can_manage_products')
def product_list_view(request):
    user = request.user
    workshop = _get_user_workshop(user)
    if user.is_admin_role or user.can_manage_workshops:
        products = Product.objects.select_related('category', 'workshop').all()
    elif workshop:
        products = Product.objects.filter(workshop=workshop).select_related('category', 'workshop')
    else:
        products = Product.objects.none()
    return render(request, 'panel/product_list.html', {'products': products})


def _save_product_gallery(request, product):
    """مدیریت آپلود چندتایی گالری، حذف تصاویر انتخاب‌شده و تغییر تصویر اصلی."""
    # حذف تصاویر گالری انتخاب‌شده
    delete_ids = [int(i) for i in request.POST.getlist('delete_gallery_ids') if str(i).isdigit()]
    if delete_ids:
        product.gallery.filter(pk__in=delete_ids).delete()

    # حذف تصویر اصلی در صورت تیک خوردن (فقط اگر تصویر جایگزین یا جدیدی هست یا کاربر خواست)
    if request.POST.get('remove_main_image') == '1' and not request.FILES.get('main_image'):
        product.main_image = None
        product.save(update_fields=['main_image'])

    # تبدیل یکی از تصاویر گالری فعلی به تصویر اصلی
    set_main_id = request.POST.get('set_main_gallery_id', '').strip()
    if set_main_id.isdigit():
        chosen = product.gallery.filter(pk=int(set_main_id)).first()
        if chosen and chosen.image:
            old_main = product.main_image
            product.main_image = chosen.image
            product.save(update_fields=['main_image'])
            if old_main:
                chosen.image = old_main
                chosen.save(update_fields=['image'])
            else:
                chosen.delete()

    # آپلود تصاویر جدید گالری
    new_gallery_files = request.FILES.getlist('gallery_images')
    main_from_gallery_idx = request.POST.get('main_gallery_index', '').strip()
    next_order = product.gallery.count()
    for idx, img_file in enumerate(new_gallery_files):
        use_as_main = (
            not product.main_image
            and not request.FILES.get('main_image')
            and (
                (main_from_gallery_idx.isdigit() and int(main_from_gallery_idx) == idx)
                or (not main_from_gallery_idx and idx == 0)
            )
        )
        if use_as_main:
            product.main_image = img_file
            product.save(update_fields=['main_image'])
        else:
            ProductImage.objects.create(
                product=product,
                image=img_file,
                alt_text=product.title,
                order=next_order + idx,
            )


@panel_permission_required('can_manage_products')
def product_create_view(request):
    user = request.user
    form = PanelProductForm(request.POST or None, request.FILES or None, user=user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            product = form.save(commit=False)
            if not user.is_admin_role and not user.can_manage_workshops:
                product.workshop = _get_user_workshop(user)
            product.save()
            _save_product_gallery(request, product)
        messages.success(request, f'محصول «{product.title}» با موفقیت ثبت شد.')
        return redirect('panel:product_list')
    return render(request, 'panel/product_form.html', {
        'form': form,
        'product': None,
        'is_edit': False,
        'can_pick_workshop': user.is_admin_role or user.can_manage_workshops,
        'gallery_items': [],
    })


@panel_permission_required('can_manage_products')
def product_edit_view(request, pk):
    user = request.user
    qs = Product.objects.prefetch_related('gallery').all()
    if not user.is_admin_role and not user.can_manage_workshops:
        qs = qs.filter(workshop=_get_user_workshop(user))
    product = get_object_or_404(qs, pk=pk)
    form = PanelProductForm(request.POST or None, request.FILES or None, instance=product, user=user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            updated = form.save(commit=False)
            if not user.is_admin_role and not user.can_manage_workshops:
                updated.workshop = _get_user_workshop(user)
            updated.save()
            _save_product_gallery(request, updated)
        messages.success(request, f'محصول «{updated.title}» به‌روزرسانی شد.')
        return redirect('panel:product_list')
    return render(request, 'panel/product_form.html', {
        'form': form,
        'product': product,
        'is_edit': True,
        'can_pick_workshop': user.is_admin_role or user.can_manage_workshops,
        'gallery_items': list(product.gallery.all()),
    })


# ==================== دسته‌بندی‌ها ====================
@panel_permission_required('can_manage_categories')
def category_list_view(request):
    categories = Category.objects.select_related('parent').annotate(product_count=Count('products'))
    return render(request, 'panel/category_list.html', {'categories': categories})


@panel_permission_required('can_manage_categories')
def category_create_view(request):
    form = PanelCategoryForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        cat = form.save()
        messages.success(request, f'دسته‌بندی «{cat.name}» اضافه شد.')
        return redirect('panel:category_list')
    return render(request, 'panel/category_form.html', {'form': form, 'is_edit': False})


@panel_permission_required('can_manage_categories')
def category_edit_view(request, pk):
    cat = get_object_or_404(Category, pk=pk)
    form = PanelCategoryForm(request.POST or None, request.FILES or None, instance=cat)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'دسته‌بندی «{cat.name}» ویرایش شد.')
        return redirect('panel:category_list')
    return render(request, 'panel/category_form.html', {'form': form, 'category': cat, 'is_edit': True})


# ==================== سفارش‌های فروشگاه ====================
@panel_permission_required('can_manage_orders')
def order_list_view(request):
    status_filter = request.GET.get('status', '')
    orders = Order.objects.select_related('buyer').prefetch_related('items').all()
    if status_filter:
        orders = orders.filter(status=status_filter)
    return render(request, 'panel/order_list.html', {
        'orders': orders,
        'status_filter': status_filter,
        'status_choices': Order.Status.choices,
    })


@panel_permission_required('can_manage_orders')
def order_detail_view(request, pk):
    order = get_object_or_404(Order.objects.select_related('buyer').prefetch_related('items__workshop'), pk=pk)
    old_status = order.status
    old_tracking = order.tracking_code
    old_msg = order.buyer_message
    form = PanelOrderUpdateForm(request.POST or None, instance=order)
    if request.method == 'POST' and form.is_valid():
        updated_order = form.save()
        notify = (
            request.POST.get('send_telegram') == '1'
            or updated_order.status != old_status
            or updated_order.tracking_code != old_tracking
            or updated_order.buyer_message != old_msg
        )
        if notify:
            transaction.on_commit(lambda oid=updated_order.pk: run_in_background(
                lambda: notify_buyer_order_status(Order.objects.select_related('buyer').get(pk=oid))
            ))
        messages.success(request, 'وضعیت سفارش ذخیره شد و در صورت اتصال خریدار به بات تلگرام، پیام اطلاع‌رسانی ارسال می‌شود.')
        return redirect('panel:order_detail', pk=order.pk)
    return render(request, 'panel/order_detail.html', {'order': order, 'form': form})


# ==================== سفارش‌های اختصاصی ====================
@panel_permission_required('can_manage_custom_orders')
def custom_order_list_view(request):
    status_filter = request.GET.get('status', '')
    custom_orders = CustomOrder.objects.select_related(
        'buyer', 'category', 'ai_detected_category', 'assigned_workshop'
    ).all()
    if status_filter:
        custom_orders = custom_orders.filter(status=status_filter)
    return render(request, 'panel/custom_order_list.html', {
        'custom_orders': custom_orders,
        'status_filter': status_filter,
        'status_choices': CustomOrder.Status.choices,
    })


@panel_permission_required('can_manage_custom_orders')
def custom_order_detail_view(request, pk):
    custom_order = get_object_or_404(
        CustomOrder.objects.select_related('buyer', 'category', 'ai_detected_category', 'assigned_workshop'),
        pk=pk,
    )
    old_status = custom_order.status
    old_price = custom_order.quoted_price
    old_resp = custom_order.admin_response
    form = PanelCustomOrderUpdateForm(request.POST or None, instance=custom_order)
    if request.method == 'POST' and form.is_valid():
        updated = form.save()
        if (
            request.POST.get('send_telegram') == '1'
            or updated.status != old_status
            or updated.quoted_price != old_price
            or updated.admin_response != old_resp
        ):
            transaction.on_commit(lambda cid=updated.pk: run_in_background(
                lambda: notify_buyer_custom_order_status(CustomOrder.objects.select_related('buyer').get(pk=cid))
            ))
        messages.success(request, 'تغییرات سفارش اختصاصی ذخیره شد و نتیجه به خریدار اطلاع‌رسانی می‌شود.')
        return redirect('panel:custom_order_detail', pk=custom_order.pk)
    return render(request, 'panel/custom_order_detail.html', {'custom_order': custom_order, 'form': form})


# ==================== کارگاه‌ها (فقط ادمین/مجاز) ====================
@panel_permission_required('can_manage_workshops')
def workshop_list_view(request):
    workshops = WorkshopProfile.objects.select_related('user').annotate(product_count=Count('products'))
    return render(request, 'panel/workshop_list.html', {'workshops': workshops})


@panel_permission_required('can_manage_workshops')
def workshop_create_view(request):
    form = PanelWorkshopCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            phone = form.cleaned_data['phone']
            user = User(
                username=phone,
                phone=phone,
                first_name=form.cleaned_data['first_name'],
                last_name=form.cleaned_data['last_name'],
                role=User.Role.WORKSHOP,
            )
            user.apply_role_defaults()
            user.set_password(form.cleaned_data['password'])
            user.save()

            WorkshopProfile.objects.create(
                user=user,
                name=form.cleaned_data['workshop_name'],
                specialty=form.cleaned_data['specialty'],
                city=form.cleaned_data['city'],
                description=form.cleaned_data['description'],
            )
        messages.success(request, f'کارگاه «{form.cleaned_data["workshop_name"]}» ایجاد شد و دسترسی پنل آن فعال است.')
        return redirect('panel:workshop_list')
    return render(request, 'panel/workshop_form.html', {'form': form})


# ==================== کاربران و سطوح دسترسی ====================
@panel_permission_required('can_manage_users')
def user_list_view(request):
    users = User.objects.all().order_by('-created_at')
    return render(request, 'panel/user_list.html', {'users': users})


@panel_permission_required('can_manage_users')
def user_create_view(request):
    form = PanelUserCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save(commit=False)
        if form.cleaned_data.get('apply_defaults'):
            user.apply_role_defaults()
        user.set_password(form.cleaned_data['password'])
        user.save()
        messages.success(request, f'کاربر «{user.username}» ایجاد شد.')
        return redirect('panel:user_list')
    return render(request, 'panel/user_form.html', {'form': form, 'is_edit': False})


@panel_permission_required('can_manage_users')
def user_edit_view(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    form = PanelUserPermissionForm(request.POST or None, instance=target_user)
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        if request.POST.get('apply_role_defaults') == '1':
            updated.apply_role_defaults()
        updated.save()
        messages.success(request, f'دسترسی‌های «{updated.username}» به‌روزرسانی شد.')
        return redirect('panel:user_list')
    return render(request, 'panel/user_form.html', {'form': form, 'target_user': target_user, 'is_edit': True})
