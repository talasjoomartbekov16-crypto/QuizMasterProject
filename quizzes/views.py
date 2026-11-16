from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from attempts.models import QuizAttempt

from .models import Category, Quiz


def published_quizzes():
    return (
        Quiz.objects.filter(is_published=True)
        .select_related('category')
        .annotate(num_questions=Count('questions'))
    )


def home(request):
    context = {
        'quizzes': published_quizzes().order_by('-created_at')[:6],
        'quiz_count': Quiz.objects.filter(is_published=True).count(),
        'user_count': User.objects.count(),
        'attempt_count': QuizAttempt.objects.filter(finished_at__isnull=False).count(),
    }
    return render(request, 'home.html', context)


def quiz_list(request):
    quizzes = published_quizzes()

    query = request.GET.get('q', '').strip()
    category_id = request.GET.get('category', '')

    if query:
        # SQLite сравнивает без учёта регистра только латиницу,
        # поэтому для кириллицы проверяем несколько вариантов написания
        variants = {query, query.lower(), query.upper(), query.capitalize()}
        condition = Q()
        for text in variants:
            condition |= Q(title__icontains=text) | Q(description__icontains=text)
        quizzes = quizzes.filter(condition)

    if category_id.isdigit():
        quizzes = quizzes.filter(category_id=int(category_id))

    page = Paginator(quizzes.order_by('-created_at'), 9).get_page(request.GET.get('page'))

    params = request.GET.copy()
    params.pop('page', None)

    context = {
        'page': page,
        'categories': Category.objects.all(),
        'query': query,
        'category_id': category_id,
        'querystring': params.urlencode(),
    }
    return render(request, 'quizzes/list.html', context)


def quiz_detail(request, pk):
    quiz = get_object_or_404(published_quizzes(), pk=pk)
    total_points = quiz.questions.aggregate(total=Sum('points'))['total'] or 0

    active_attempt = None
    if request.user.is_authenticated:
        active_attempt = QuizAttempt.objects.filter(
            user=request.user, quiz=quiz,
            finished_at__isnull=True, deadline__gt=timezone.now(),
        ).first()

    return render(request, 'quizzes/detail.html', {
        'quiz': quiz,
        'total_points': total_points,
        'active_attempt': active_attempt,
    })