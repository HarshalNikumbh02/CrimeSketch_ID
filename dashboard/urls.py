from django.urls import path
from dashboard import views

urlpatterns = [
    path('', views.landing_view, name='index'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
]
