from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import QuestionForm, QuizForm
from .models import Question, Quiz


def staff_required(view):
    """Только для администраторов: гостя отправляет на вход, обычному пользователю — 403."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


@staff_required
def manage_list(request):
    quizzes = (
        Quiz.objects.select_related('category')
        .annotate(num_questions=Count('questions'))
        .order_by('-created_at')
    )
    return render(request, 'manage/list.html', {'quizzes': quizzes})


@staff_required
def quiz_create(request):
    form = QuizForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        quiz = form.save(commit=False)
        quiz.author = request.user
        quiz.save()
        messages.success(request, 'Викторина создана. Теперь добавьте вопросы.')
        return redirect('manage_quiz_edit', pk=quiz.pk)
    return render(request, 'manage/quiz_form.html', {'form': form, 'quiz': None})


@staff_required
def quiz_edit(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    form = QuizForm(request.POST or None, instance=quiz)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Изменения сохранены.')
        return redirect('manage_quiz_edit', pk=quiz.pk)
    questions = quiz.questions.prefetch_related('options')
    return render(request, 'manage/quiz_form.html', {
        'form': form,
        'quiz': quiz,
        'questions': questions,
    })


@staff_required
def quiz_delete(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if request.method == 'POST':
        title = quiz.title
        quiz.delete()
        messages.success(request, f'Викторина «{title}» удалена.')
        return redirect('manage_list')
    return render(request, 'manage/confirm_delete.html', {
        'title': 'Удаление викторины',
        'object_name': quiz.title,
        'note': 'Будут удалены все вопросы, варианты ответов и результаты прохождений.',
        'cancel_url': reverse('manage_quiz_edit', args=[quiz.pk]),
    })


@staff_required
def question_create(request, quiz_pk):
    quiz = get_object_or_404(Quiz, pk=quiz_pk)
    initial = {'order': quiz.questions.count() + 1}
    form = QuestionForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            question = form.save(commit=False)
            question.quiz = quiz
            question.save()
            form.save_options(question)
        messages.success(request, 'Вопрос добавлен.')
        return redirect('manage_quiz_edit', pk=quiz.pk)
    return render(request, 'manage/question_form.html', {
        'form': form, 'quiz': quiz, 'question': None,
    })


@staff_required
def question_edit(request, pk):
    question = get_object_or_404(Question.objects.select_related('quiz'), pk=pk)
    form = QuestionForm(request.POST or None, instance=question)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            question = form.save()
            form.save_options(question)
        messages.success(request, 'Вопрос сохранён.')
        return redirect('manage_quiz_edit', pk=question.quiz_id)
    return render(request, 'manage/question_form.html', {
        'form': form, 'quiz': question.quiz, 'question': question,
    })


@staff_required
def question_delete(request, pk):
    question = get_object_or_404(Question.objects.select_related('quiz'), pk=pk)
    quiz = question.quiz
    if request.method == 'POST':
        question.delete()
        messages.success(request, 'Вопрос удалён.')
        return redirect('manage_quiz_edit', pk=quiz.pk)
    return render(request, 'manage/confirm_delete.html', {
        'title': 'Удаление вопроса',
        'object_name': question.text[:100],
        'note': 'Будут удалены варианты ответа этого вопроса.',
        'cancel_url': reverse('manage_quiz_edit', args=[quiz.pk]),
    })