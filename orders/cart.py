from django.conf import settings
from catalog.models import Product


class Cart:
    """سبد خرید مبتنی بر سشن — بدون نمایش نام کارگاه."""
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(settings.CART_SESSION_ID)
        if not cart:
            cart = self.session[settings.CART_SESSION_ID] = {}
        self.cart = cart

    def add(self, product: Product, quantity: int = 1, override_quantity: bool = False):
        product_id = str(product.id)
        if product_id not in self.cart:
            self.cart[product_id] = {'quantity': 0}
        if override_quantity:
            self.cart[product_id]['quantity'] = max(0, int(quantity))
        else:
            self.cart[product_id]['quantity'] += max(1, int(quantity))
        if self.cart[product_id]['quantity'] > product.stock:
            self.cart[product_id]['quantity'] = max(0, product.stock)
        if self.cart[product_id]['quantity'] <= 0:
            self.cart.pop(product_id, None)
        self.save()

    def remove(self, product_id):
        pid = str(product_id)
        if pid in self.cart:
            del self.cart[pid]
            self.save()

    def save(self):
        self.session.modified = True

    def clear(self):
        self.session[settings.CART_SESSION_ID] = {}
        self.save()

    def __iter__(self):
        product_ids = list(self.cart.keys())
        products = Product.objects.filter(id__in=product_ids, is_active=True).select_related('category')
        products_map = {str(p.id): p for p in products}
        for pid, item_data in list(self.cart.items()):
            product = products_map.get(pid)
            if not product:
                continue
            qty = min(int(item_data.get('quantity', 0)), max(product.stock, 0))
            if qty <= 0:
                continue
            yield {
                'product': product,
                'quantity': qty,
                'unit_price': product.final_price,
                'total_price': product.final_price * qty,
            }

    def __len__(self):
        return sum(int(item.get('quantity', 0)) for item in self.cart.values())

    def get_total_price(self) -> int:
        return sum(item['total_price'] for item in self)
