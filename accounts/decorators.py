"""
CrimeSketch-ID - Auth Decorators
"""
from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages


def login_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.mongo_user:
            messages.warning(request, 'Please log in to continue.')
            return redirect('/login/')
        return view_func(request, *args, **kwargs)
    return wrapper


def admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = request.mongo_user
        if not user:
            messages.warning(request, 'Please log in to continue.')
            return redirect('/login/')
        if user.get('role') != 'admin':
            messages.error(request, 'Access denied. Admin privileges required.')
            return redirect('/dashboard/')
        return view_func(request, *args, **kwargs)
    return wrapper
