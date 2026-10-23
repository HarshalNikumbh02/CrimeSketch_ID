from django.urls import path
from evaluation import views

urlpatterns = [
    path('', views.evaluation_view, name='evaluation'),
    path('run/', views.run_evaluation, name='run_evaluation'),
    path('apply-threshold/', views.apply_threshold, name='apply_threshold'),
]
