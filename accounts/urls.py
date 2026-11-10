from django.urls import path
from accounts import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('settings/', views.settings_view, name='settings'),
    path('users/', views.users_view, name='users'),
    path('users/create/', views.user_create, name='user_create'),
    path('users/<str:user_id>/toggle/', views.user_toggle, name='user_toggle'),
    path('users/<str:user_id>/password/', views.user_password, name='user_password'),
    path('users/<str:user_id>/delete/', views.user_delete, name='user_delete'),
    path('workspace/switch/', views.workspace_switch, name='workspace_switch'),
    path('help/', views.help_view, name='help'),
    path('about/', views.about_view, name='about'),
]
