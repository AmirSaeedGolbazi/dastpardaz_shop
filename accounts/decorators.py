from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def panel_access_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.has_panel_access:
            messages.error(request, 'شما دسترسی به پنل مدیریت را ندارید.')
            return redirect('catalog:home')
        return view_func(request, *args, **kwargs)
    return wrapper


def panel_permission_required(flag: str):
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.has_panel_access:
                messages.error(request, 'شما دسترسی به پنل مدیریت را ندارید.')
                return redirect('catalog:home')
            if not request.user.has_perm_flag(flag):
                messages.error(request, 'سطح دسترسی شما برای این بخش کافی نیست.')
                return redirect('panel:dashboard')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator
