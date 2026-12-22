from django.conf import settings
from catalog.models import Category
from .cart import Cart


def shop_context(request):
    cart_count = 0
    try:
        cart_count = len(Cart(request))
    except Exception:
        cart_count = 0
    try:
        nav_categories = Category.objects.filter(is_active=True, parent__isnull=True)[:6]
    except Exception:
        nav_categories = []
    return {
        'cart_count': cart_count,
        'nav_categories': nav_categories,
        'telegram_bot_username': getattr(settings, 'TELEGRAM_BOT_USERNAME', ''),
        'telegram_bot_url': getattr(settings, 'TELEGRAM_BOT_URL', ''),
    }
