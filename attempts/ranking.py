from django.contrib.auth import get_user_model

from .models import QuizAttempt


def build_leaderboard():
    """
    Рейтинг игроков: сумма лучших результатов по каждой викторине.
    Возвращает список словарей, отсортированный по очкам (по убыванию).
    """
    rows = QuizAttempt.objects.filter(
        finished_at__isnull=False,
        quiz__is_published=True,
    ).values_list('user_id', 'quiz_id', 'score')

    # лучший результат пользователя в каждой викторине
    best = {}
    for user_id, quiz_id, score in rows:
        key = (user_id, quiz_id)
        if score > best.get(key, -1):
            best[key] = score

    points = {}
    quizzes = {}
    for (user_id, _quiz_id), score in best.items():
        points[user_id] = points.get(user_id, 0) + score
        quizzes[user_id] = quizzes.get(user_id, 0) + 1

    User = get_user_model()
    names = dict(User.objects.filter(id__in=points).values_list('id', 'username'))

    entries = [
        {
            'user_id': user_id,
            'username': names.get(user_id, '—'),
            'points': total,
            'quizzes': quizzes[user_id],
        }
        for user_id, total in points.items()
    ]
    entries.sort(key=lambda e: (-e['points'], e['username'].lower()))

    # одинаковые очки дают одинаковое место: 1, 2, 2, 4
    place, previous = 0, None
    for index, entry in enumerate(entries, start=1):
        if entry['points'] != previous:
            place, previous = index, entry['points']
        entry['place'] = place

    return entries