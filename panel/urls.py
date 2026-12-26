from django.urls import path
from . import views

app_name = 'panel'

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),

    path('products/', views.product_list_view, name='product_list'),
    path('products/new/', views.product_create_view, name='product_create'),
    path('products/<int:pk>/edit/', views.product_edit_view, name='product_edit'),

    path('categories/', views.category_list_view, name='category_list'),
    path('categories/new/', views.category_create_view, name='category_create'),
    path('categories/<int:pk>/edit/', views.category_edit_view, name='category_edit'),

    path('orders/', views.order_list_view, name='order_list'),
    path('orders/<int:pk>/', views.order_detail_view, name='order_detail'),

    path('custom-orders/', views.custom_order_list_view, name='custom_order_list'),
    path('custom-orders/<int:pk>/', views.custom_order_detail_view, name='custom_order_detail'),

    path('workshops/', views.workshop_list_view, name='workshop_list'),
    path('workshops/new/', views.workshop_create_view, name='workshop_create'),

    path('users/', views.user_list_view, name='user_list'),
    path('users/new/', views.user_create_view, name='user_create'),
    path('users/<int:pk>/edit/', views.user_edit_view, name='user_edit'),

    path('telegram/', views.telegram_settings_view, name='telegram_settings'),
]
