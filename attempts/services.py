from datetime import timedelta
import time

from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Sum
from django.utils import timezone

from .models import AttemptAnswer, QuizAttempt

GRACE_SECONDS = 10


class AttemptAlreadyFinished(Exception):
    """Попытка уже была завершена другим запросом."""


def start_attempt(user, quiz):
    active = QuizAttempt.objects.filter(
        user=user, quiz=quiz, finished_at__isnull=True
    ).first()
    if active:
        if not active.is_expired:
            return active
        try:
            finalize_attempt(active)
        except AttemptAlreadyFinished:
            pass
    max_score = quiz.questions.aggregate(total=Sum('points'))['total'] or 0
    try:
        return QuizAttempt.objects.create(user=user, quiz=quiz, max_score=max_score)
    except IntegrityError:
        # Если параллельный запрос уже создал активную попытку, возвращаем её.
        active = QuizAttempt.objects.filter(
            user=user, quiz=quiz, finished_at__isnull=True
        ).first()
        if active:
            return active
        raise


@transaction.atomic
def _finalize_attempt_once(attempt_id, selected):
    """Атомарно захватывает право завершить попытку и сохраняет результат.

    Условный UPDATE является точкой атомарного захвата: только один запрос
    сможет изменить незавершённую запись. Это работает и на SQLite, где
    select_for_update() не блокирует отдельные строки.
    """
    now = timezone.now()
    claimed = QuizAttempt.objects.filter(
        pk=attempt_id, finished_at__isnull=True
    ).update(finished_at=now)

    if claimed != 1:
        raise AttemptAlreadyFinished

    attempt = QuizAttempt.objects.select_related('quiz').get(pk=attempt_id)
    on_time = now <= attempt.deadline + timedelta(seconds=GRACE_SECONDS)
    answers = selected if on_time else {}

    questions = list(attempt.quiz.questions.prefetch_related('options'))
    score = 0
    rows = []

    for question in questions:
        option = None
        raw = answers.get(str(question.id), '')
        if str(raw).isdigit():
            option_id = int(raw)
            option = next(
                (item for item in question.options.all() if item.id == option_id),
                None,
            )

        is_correct = bool(option and option.is_correct)
        if is_correct:
            score += question.points
        rows.append(AttemptAnswer(
            attempt=attempt,
            question=question,
            selected_option=option,
            is_correct=is_correct,
        ))

    AttemptAnswer.objects.bulk_create(rows)
    attempt.score = score
    attempt.max_score = sum(question.points for question in questions)
    # finished_at уже установлен условным UPDATE в рамках этой транзакции.
    attempt.save(update_fields=['score', 'max_score'])
    return attempt


def finalize_attempt(attempt, selected=None):
    """Завершает попытку ровно один раз, повторный конкурентный запрос отклоняет.

    SQLite может кратковременно вернуть SQLITE_BUSY при одновременной записи.
    Повторяем всю транзакцию после её отката; затем запрос увидит уже
    установленный finished_at и получит AttemptAlreadyFinished.
    """
    selected = selected or {}
    for retry in range(8):
        try:
            return _finalize_attempt_once(attempt.pk, selected)
        except OperationalError as error:
            message = str(error).lower()
            is_lock_error = 'locked' in message or 'busy' in message
            if not is_lock_error or retry == 7:
                raise
            time.sleep(0.1 * (retry + 1))

    raise RuntimeError('Не удалось завершить попытку после повторных транзакций.')