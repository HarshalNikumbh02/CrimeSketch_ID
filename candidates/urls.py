from django.urls import path
from candidates import views

urlpatterns = [
    path('', views.candidate_list, name='candidate_list'),
    path('add/', views.candidate_add, name='candidate_add'),
    path('<str:candidate_id>/', views.candidate_detail, name='candidate_detail'),
    path('<str:candidate_id>/edit/', views.candidate_edit, name='candidate_edit'),
    path('<str:candidate_id>/delete/', views.candidate_delete, name='candidate_delete'),
    path('<str:candidate_id>/regenerate/', views.regenerate_embedding, name='regenerate_embedding'),
]
