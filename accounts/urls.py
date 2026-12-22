from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.login_view, name='login'),
    path('login/password/', views.password_login_view, name='password_login'),
    path('verify/', views.verify_otp_view, name='verify_otp'),
    path('verify/resend/', views.resend_otp_view, name='resend_otp'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('profile/', views.profile_edit_view, name='profile_edit'),
    path('addresses/', views.address_list_view, name='address_list'),
    path('addresses/<int:pk>/default/', views.address_set_default_view, name='address_set_default'),
    path('addresses/<int:pk>/delete/', views.address_delete_view, name='address_delete'),
]
