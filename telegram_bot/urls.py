from django.urls import path
from . import views

app_name = 'telegram_bot'

urlpatterns = [
    path('connect/', views.telegram_connect, name='connect'),
    path('my-orders/', views.telegram_buyer_orders, name='my_orders'),
    path('my-custom-orders/', views.telegram_buyer_custom_orders, name='my_custom_orders'),
]
