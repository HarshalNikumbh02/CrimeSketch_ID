from django.urls import path
from search import views

urlpatterns = [
    path('sketch/analyze/', views.api_analyze_sketch, name='api_sketch_analyze'),
    path('webcam/analyze/', views.api_analyze_webcam, name='api_webcam_analyze'),
    path('webcam/stream/', views.api_stream_frame, name='api_webcam_stream'),
    path('candidates/', views.api_candidates, name='api_candidates'),
    path('search/<str:search_id>/', views.api_search_detail, name='api_search_detail'),
]
