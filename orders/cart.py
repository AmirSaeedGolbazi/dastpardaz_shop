from django.conf import settings
from catalog.models import Product, ProductVariant


class Cart:
    """سبد خرید مبتنی بر سشن با پشتیبانی از تنوع (رنگ، سایز و ویژگی‌های دلخواه) — بدون نمایش نام کارگاه."""
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(settings.CART_SESSION_ID)
        if not cart:
            cart = self.session[settings.CART_SESSION_ID] = {}
        self.cart = cart

    @staticmethod
    def make_key(product_id, variant_id=None) -> str:
        return f"{product_id}:{variant_id or 0}"

    def add(self, product: Product, variant: ProductVariant | None = None, quantity: int = 1, override_quantity: bool = False):
        key = self.make_key(product.id, variant.id if variant else None)
        max_stock = variant.stock if variant else product.stock

        if key not in self.cart:
            self.cart[key] = {
                'product_id': product.id,
                'variant_id': variant.id if variant else None,
                'quantity': 0,
            }
        if override_quantity:
            self.cart[key]['quantity'] = max(0, int(quantity))
        else:
            self.cart[key]['quantity'] += max(1, int(quantity))

        if self.cart[key]['quantity'] > max_stock:
            self.cart[key]['quantity'] = max(0, max_stock)
        if self.cart[key]['quantity'] <= 0:
            self.cart.pop(key, None)
        self.save()

    def remove(self, product_id, variant_id=None):
        key = self.make_key(product_id, variant_id)
        legacy_key = str(product_id)
        removed = False
        if key in self.cart:
            del self.cart[key]
            removed = True
        elif not variant_id and legacy_key in self.cart:
            del self.cart[legacy_key]
            removed = True
        if removed:
            self.save()

    def remove_by_key(self, cart_key: str):
        if cart_key in self.cart:
            del self.cart[cart_key]
            self.save()

    def save(self):
        self.session.modified = True

    def clear(self):
        self.session[settings.CART_SESSION_ID] = {}
        self.save()

    def __iter__(self):
        product_ids = set()
        variant_ids = set()
        for key, item_data in self.cart.items():
            pid = item_data.get('product_id')
            if not pid and ':' in key:
                pid = key.split(':', 1)[0]
            elif not pid and key.isdigit():
                pid = int(key)
            if pid:
                product_ids.add(int(pid))
            vid = item_data.get('variant_id')
            if vid:
                variant_ids.add(int(vid))

        products = Product.objects.filter(id__in=product_ids, is_active=True).select_related('category')
        products_map = {p.id: p for p in products}
        variants = ProductVariant.objects.filter(id__in=variant_ids, is_active=True).select_related('color', 'size')
        variants_map = {v.id: v for v in variants}

        for key, item_data in list(self.cart.items()):
            pid = item_data.get('product_id')
            if not pid:
                pid = int(key.split(':', 1)[0]) if ':' in key else (int(key) if key.isdigit() else None)
            product = products_map.get(int(pid)) if pid else None
            if not product:
                continue

            vid = item_data.get('variant_id')
            variant = variants_map.get(int(vid)) if vid else None
            # اگر محصول دارای تنوع فعال است ولی تنوع انتخاب‌شده دیگر فعال نیست، از سبد عبور کن
            if vid and not variant:
                continue

            max_stock = variant.stock if variant else product.stock
            qty = min(int(item_data.get('quantity', 0)), max(max_stock, 0))
            if qty <= 0:
                continue
            unit_price = variant.final_price if variant else product.final_price
            yield {
                'key': key,
                'product': product,
                'variant': variant,
                'variant_title': variant.display_name if variant else '',
                'max_stock': max_stock,
                'quantity': qty,
                'unit_price': unit_price,
                'total_price': unit_price * qty,
            }

    def __len__(self):
        return sum(int(item.get('quantity', 0)) for item in self.cart.values())

    def get_total_price(self) -> int:
        return sum(item['total_price'] for item in self)
