from django.urls import path

from . import views

urlpatterns = [
    path('quizzes/', views.QuizListView.as_view(), name='api_quiz_list'),
    path('quizzes/<int:pk>/', views.QuizDetailView.as_view(), name='api_quiz_detail'),
    path('quizzes/<int:pk>/start/', views.QuizStartView.as_view(), name='api_quiz_start'),
    path('attempts/', views.AttemptListView.as_view(), name='api_attempt_list'),
    path('attempts/<int:pk>/', views.AttemptDetailView.as_view(), name='api_attempt_detail'),
    path('attempts/<int:pk>/submit/', views.AttemptSubmitView.as_view(), name='api_attempt_submit'),
    path('rating/', views.RatingView.as_view(), name='api_rating'),
]