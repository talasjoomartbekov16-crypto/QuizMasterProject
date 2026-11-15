from django.contrib.auth.models import User
from django.db.models import Count
from django.shortcuts import render

from attempts.models import QuizAttempt

from .models import Quiz


def home(request):
    published = Quiz.objects.filter(is_published=True)
    popular = (
        published.select_related('category')
        .annotate(num_questions=Count('questions'))
        .order_by('-created_at')[:6]
    )
    context = {
        'quizzes': popular,
        'quiz_count': published.count(),
        'user_count': User.objects.count(),
        'attempt_count': QuizAttempt.objects.count(),
    }
    return render(request, 'home.html', context)