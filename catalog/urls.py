from django.urls import path
from . import views

app_name = 'catalog'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('shop/', views.product_list_view, name='product_list'),
    path('category/<str:category_slug>/', views.product_list_view, name='category_detail'),
    path('product/<str:slug>/', views.product_detail_view, name='product_detail'),
]
