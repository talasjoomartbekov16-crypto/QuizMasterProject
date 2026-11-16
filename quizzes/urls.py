from django.urls import path

from . import views, views_manage

urlpatterns = [
    path('quizzes/', views.quiz_list, name='quiz_list'),
    path('quizzes/<int:pk>/', views.quiz_detail, name='quiz_detail'),

    # управление (только для администраторов)
    path('manage/', views_manage.manage_list, name='manage_list'),
    path('manage/quizzes/new/', views_manage.quiz_create, name='manage_quiz_create'),
    path('manage/quizzes/<int:pk>/', views_manage.quiz_edit, name='manage_quiz_edit'),
    path('manage/quizzes/<int:pk>/delete/', views_manage.quiz_delete, name='manage_quiz_delete'),
    path('manage/quizzes/<int:quiz_pk>/questions/new/', views_manage.question_create, name='manage_question_create'),
    path('manage/questions/<int:pk>/', views_manage.question_edit, name='manage_question_edit'),
    path('manage/questions/<int:pk>/delete/', views_manage.question_delete, name='manage_question_delete'),
]