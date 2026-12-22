from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render
from .models import Category, Product


def home_view(request):
    categories = Category.objects.filter(is_active=True, parent__isnull=True).annotate(
        product_count=Count('products', filter=Q(products__is_active=True))
    )[:8]
    featured_products = Product.objects.filter(is_active=True, is_featured=True).select_related('category')[:8]
    latest_products = Product.objects.filter(is_active=True).select_related('category')[:8]
    return render(request, 'home.html', {
        'categories': categories,
        'featured_products': featured_products,
        'latest_products': latest_products,
    })


def product_list_view(request, category_slug=None):
    categories = Category.objects.filter(is_active=True).annotate(
        product_count=Count('products', filter=Q(products__is_active=True))
    )
    products = Product.objects.filter(is_active=True).select_related('category')

    selected_category = None
    if category_slug:
        selected_category = get_object_or_404(Category, slug=category_slug, is_active=True)
        child_ids = list(selected_category.children.values_list('id', flat=True))
        products = products.filter(category_id__in=[selected_category.id] + child_ids)

    query = request.GET.get('q', '').strip()
    if query:
        products = products.filter(
            Q(title__icontains=query)
            | Q(short_description__icontains=query)
            | Q(description__icontains=query)
            | Q(material__icontains=query)
            | Q(category__name__icontains=query)
        )

    in_stock = request.GET.get('in_stock')
    if in_stock == '1':
        products = products.filter(stock__gt=0)

    sort = request.GET.get('sort', 'newest')
    if sort == 'price_asc':
        products = products.order_by('price')
    elif sort == 'price_desc':
        products = products.order_by('-price')
    else:
        products = products.order_by('-created_at')

    paginator = Paginator(products, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'catalog/product_list.html', {
        'categories': categories,
        'selected_category': selected_category,
        'page_obj': page_obj,
        'query': query,
        'sort': sort,
        'in_stock': in_stock,
    })


def product_detail_view(request, slug):
    # نکته امنیتی/کسب‌وکاری: اطلاعات کارگاه به هیچ عنوان به قالب ارسال نمی‌شود.
    product = get_object_or_404(
        Product.objects.select_related('category').prefetch_related('gallery'),
        slug=slug,
        is_active=True,
    )
    related_products = Product.objects.filter(
        is_active=True,
        category=product.category,
    ).exclude(pk=product.pk)[:4]
    return render(request, 'catalog/product_detail.html', {
        'product': product,
        'related_products': related_products,
    })
