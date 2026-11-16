from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from .models import AttemptAnswer, QuizAttempt

# запас на задержку сети при автоотправке по истечении времени
GRACE_SECONDS = 10


def start_attempt(user, quiz):
    """Возвращает незавершённую попытку или создаёт новую."""
    active = QuizAttempt.objects.filter(
        user=user, quiz=quiz, finished_at__isnull=True
    ).first()

    if active:
        if not active.is_expired:
            return active
        # время старой попытки вышло: закрываем её и начинаем новую
        finalize_attempt(active)

    max_score = quiz.questions.aggregate(total=Sum('points'))['total'] or 0
    try:
        return QuizAttempt.objects.create(user=user, quiz=quiz, max_score=max_score)
    except IntegrityError:
        # одновременный двойной клик: берём уже созданную попытку
        return QuizAttempt.objects.get(user=user, quiz=quiz, finished_at__isnull=True)


@transaction.atomic
def finalize_attempt(attempt, selected=None):
    """
    Завершает попытку и считает баллы на сервере.
    selected: {id вопроса (строкой): id выбранного варианта (строкой)}
    """
    attempt = QuizAttempt.objects.select_for_update().get(pk=attempt.pk)
    if attempt.finished_at:  # повторная отправка не пересчитывает результат
        return attempt

    now = timezone.now()
    on_time = now <= attempt.deadline + timedelta(seconds=GRACE_SECONDS)
    selected = selected if on_time else {}  # после срока ответы не принимаются
    selected = selected or {}

    questions = list(attempt.quiz.questions.prefetch_related('options'))
    score = 0
    rows = []
    for question in questions:
        option = None
        raw = selected.get(str(question.id), '')
        if raw.isdigit():
            # вариант должен принадлежать именно этому вопросу
            option = next((o for o in question.options.all() if o.id == int(raw)), None)

        is_correct = bool(option and option.is_correct)
        if is_correct:
            score += question.points
        rows.append(AttemptAnswer(
            attempt=attempt, question=question,
            selected_option=option, is_correct=is_correct,
        ))

    AttemptAnswer.objects.bulk_create(rows)
    attempt.score = score
    attempt.max_score = sum(q.points for q in questions)
    attempt.finished_at = now
    attempt.save(update_fields=['score', 'max_score', 'finished_at'])
    return attempt