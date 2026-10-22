from django.urls import path
from search import views

urlpatterns = [
    path('sketch/', views.sketch_search_view, name='sketch_search'),
    path('compare/<str:search_id>/<str:face_doc_id>/<str:candidate_id>/', views.compare_view, name='compare'),
    path('live/', views.webcam_view, name='webcam_search'),
    path('api/analyze/sketch/', views.api_analyze_sketch, name='api_analyze_sketch'),
    path('api/analyze/webcam/', views.api_analyze_webcam, name='api_analyze_webcam'),
]
