from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [
    path('cart/', views.cart_detail_view, name='cart'),
    path('cart/add/<int:product_id>/', views.cart_add_view, name='cart_add'),
    path('cart/remove/<int:product_id>/', views.cart_remove_view, name='cart_remove'),
    path('checkout/', views.checkout_view, name='checkout'),
    path('payment-success/<str:order_code>/', views.payment_success_view, name='payment_success'),
    path('my-orders/', views.order_list_view, name='order_list'),
    path('my-orders/<str:order_code>/', views.order_detail_view, name='order_detail'),
    path('my-orders/<str:order_code>/cancel/', views.order_cancel_view, name='order_cancel'),
    path('my-orders/<str:order_code>/cancelled/', views.order_cancelled_view, name='order_cancelled'),
    path('custom/new/', views.custom_order_create_view, name='custom_order_create'),
    path('custom/', views.custom_order_list_view, name='custom_order_list'),
    path('custom/<str:request_code>/', views.custom_order_detail_view, name='custom_order_detail'),
    path('custom/<str:request_code>/pay-deposit/', views.custom_order_pay_deposit_view, name='custom_order_pay_deposit'),
    path('custom/<str:request_code>/pay-final/', views.custom_order_pay_final_view, name='custom_order_pay_final'),
    path('custom/<str:request_code>/cancel/', views.custom_order_cancel_view, name='custom_order_cancel'),
    path('custom/<str:request_code>/cancelled/', views.custom_order_cancelled_view, name='custom_order_cancelled'),
]
