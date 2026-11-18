from django.urls import path

from . import views, views_rating

urlpatterns = [
    path('quizzes/<int:quiz_pk>/start/', views.start, name='quiz_start'),
    path('attempts/', views.history, name='attempt_history'),
    path('attempts/<int:pk>/', views.take, name='attempt_take'),
    path('attempts/<int:pk>/submit/', views.submit, name='attempt_submit'),
    path('attempts/<int:pk>/result/', views.result, name='attempt_result'),
    path('rating/', views_rating.rating, name='rating'),
]