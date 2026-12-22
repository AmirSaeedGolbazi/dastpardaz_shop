from django.contrib import admin
from .models import CustomOrder, Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_code', 'buyer', 'status', 'is_paid', 'refund_status', 'tracking_code', 'total_amount', 'created_at')
    list_filter = ('status', 'is_paid', 'refund_status')
    search_fields = ('order_code', 'tracking_code', 'payment_ref', 'refund_sheba', 'phone')
    inlines = [OrderItemInline]


@admin.register(CustomOrder)
class CustomOrderAdmin(admin.ModelAdmin):
    list_display = ('request_code', 'title', 'buyer', 'status', 'quoted_price', 'deposit_paid', 'final_paid', 'refund_status', 'created_at')
    list_filter = ('status', 'deposit_paid', 'final_paid', 'refund_status')
    search_fields = ('request_code', 'title', 'refund_sheba')
