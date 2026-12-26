from django.urls import path
from . import views

app_name = 'telegram_bot'

urlpatterns = [
    path('connect/', views.telegram_connect, name='connect'),
    path('me/', views.telegram_me, name='me'),
    path('my-orders/', views.telegram_buyer_orders, name='my_orders'),
    path('my-custom-orders/', views.telegram_buyer_custom_orders, name='my_custom_orders'),
    path('staff/pending-orders/', views.telegram_staff_pending_orders, name='staff_pending_orders'),
    path('staff/order-action/', views.telegram_staff_order_action, name='staff_order_action'),
    path('staff/pending-custom/', views.telegram_staff_pending_custom_orders, name='staff_pending_custom'),
    path('workshop/orders/', views.telegram_workshop_orders, name='workshop_orders'),
    path('admin/stats/', views.telegram_admin_stats, name='admin_stats'),
]
