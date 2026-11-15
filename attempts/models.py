from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from quizzes.models import AnswerOption, Question, Quiz


class QuizAttempt(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='attempts', verbose_name='Пользователь',
    )
    quiz = models.ForeignKey(
        Quiz, on_delete=models.CASCADE,
        related_name='attempts', verbose_name='Викторина',
    )
    started_at = models.DateTimeField('Начало', auto_now_add=True)
    deadline = models.DateTimeField('Крайний срок', editable=False)
    finished_at = models.DateTimeField('Завершено', null=True, blank=True)
    score = models.PositiveIntegerField('Набрано баллов', default=0)
    max_score = models.PositiveIntegerField('Максимум баллов', default=0)

    class Meta:
        verbose_name = 'Попытка'
        verbose_name_plural = 'Попытки'
        ordering = ['-started_at']
        constraints = [
            # у пользователя не может быть двух незавершённых попыток одной викторины
            models.UniqueConstraint(
                fields=['user', 'quiz'],
                condition=Q(finished_at__isnull=True),
                name='one_active_attempt_per_user_quiz',
            ),
        ]

    def __str__(self):
        return f'{self.user} — {self.quiz}'

    def save(self, *args, **kwargs):
        # срок считается на сервере в момент старта и потом не меняется
        if not self.deadline:
            minutes = self.quiz.time_limit_minutes
            self.deadline = timezone.now() + timedelta(minutes=minutes)
        super().save(*args, **kwargs)

    @property
    def is_finished(self):
        return self.finished_at is not None

    @property
    def is_expired(self):
        return timezone.now() > self.deadline

    @property
    def percent(self):
        if self.max_score == 0:
            return 0
        return round(self.score * 100 / self.max_score)


class AttemptAnswer(models.Model):
    attempt = models.ForeignKey(
        QuizAttempt, on_delete=models.CASCADE,
        related_name='answers', verbose_name='Попытка',
    )
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE,
        related_name='attempt_answers', verbose_name='Вопрос',
    )
    selected_option = models.ForeignKey(
        AnswerOption, on_delete=models.SET_NULL,
        null=True, blank=True, verbose_name='Выбранный вариант',
    )
    is_correct = models.BooleanField('Верно', default=False)

    class Meta:
        verbose_name = 'Ответ в попытке'
        verbose_name_plural = 'Ответы в попытках'
        constraints = [
            # на один вопрос в попытке можно ответить только один раз
            models.UniqueConstraint(
                fields=['attempt', 'question'],
                name='one_answer_per_question_in_attempt',
            ),
        ]

    def __str__(self):
        return f'{self.attempt} / {self.question}'