from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from quizzes.models import AnswerOption, Quiz

from .models import QuizAttempt
from .services import AttemptAlreadyFinished, finalize_attempt, start_attempt


@login_required
@require_POST
def start(request, quiz_pk):
    quiz = get_object_or_404(Quiz, pk=quiz_pk, is_published=True)
    if not quiz.questions.exists():
        messages.error(request, 'В этой викторине пока нет вопросов.')
        return redirect('quiz_detail', pk=quiz.pk)
    attempt = start_attempt(request.user, quiz)
    return redirect('attempt_take', pk=attempt.pk)


@login_required
def take(request, pk):
    attempt = get_object_or_404(
        QuizAttempt.objects.select_related('quiz'), pk=pk, user=request.user
    )
    if attempt.finished_at:
        return redirect('attempt_result', pk=attempt.pk)

    if attempt.is_expired:
        try:
            finalize_attempt(attempt)
        except AttemptAlreadyFinished:
            pass
        messages.error(request, 'Время вышло, попытка завершена.')
        return redirect('attempt_result', pk=attempt.pk)

    # у вариантов загружаются только id и текст: правильные ответы в шаблон не попадают
    options = Prefetch(
        'options', queryset=AnswerOption.objects.only('id', 'text', 'question_id')
    )
    questions = attempt.quiz.questions.prefetch_related(options)
    seconds_left = int((attempt.deadline - timezone.now()).total_seconds())

    return render(request, 'attempts/take.html', {
        'attempt': attempt,
        'questions': questions,
        'total': len(questions),
        'seconds_left': max(seconds_left, 0),
    })


@login_required
@require_POST
def submit(request, pk):
    attempt = get_object_or_404(QuizAttempt, pk=pk, user=request.user)
    selected = {
        key[2:]: value for key, value in request.POST.items() if key.startswith('q_')
    }
    try:
        finalize_attempt(attempt, selected)
    except AttemptAlreadyFinished:
        pass  # попытка уже завершена другим запросом: показываем её результат
    return redirect('attempt_result', pk=attempt.pk)


@login_required
def result(request, pk):
    attempt = get_object_or_404(QuizAttempt.objects.select_related('quiz'), pk=pk)
    is_owner = attempt.user_id == request.user.id

    # чужие результаты видит только администратор
    if not is_owner and not request.user.is_staff:
        raise Http404
    if not attempt.finished_at:
        if is_owner:
            return redirect('attempt_take', pk=attempt.pk)
        raise Http404

    answers = (
        attempt.answers
        .select_related('question', 'selected_option')
        .prefetch_related('question__options')
        .order_by('question__order', 'question__id')
    )
    rows = []
    for a in answers:
        correct = next((o for o in a.question.options.all() if o.is_correct), None)
        rows.append({
            'question': a.question,
            'selected': a.selected_option,
            'correct': correct,
            'is_correct': a.is_correct,
        })

    correct_count = sum(1 for r in rows if r['is_correct'])
    unanswered = sum(1 for r in rows if r['selected'] is None)

    return render(request, 'attempts/result.html', {
        'attempt': attempt,
        'rows': rows,
        'total': len(rows),
        'correct_count': correct_count,
        'unanswered': unanswered,
        'wrong_count': len(rows) - correct_count - unanswered,
        'timed_out': attempt.finished_at > attempt.deadline,
        'is_owner': is_owner,
    })


@login_required
def history(request):
    attempts = (
        QuizAttempt.objects
        .filter(user=request.user, finished_at__isnull=False)
        .select_related('quiz')
        .order_by('-finished_at')
    )
    return render(request, 'attempts/history.html', {'attempts': attempts})