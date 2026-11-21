from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class Category(models.Model):
    name = models.CharField('Название', max_length=100, unique=True)
    description = models.TextField('Описание', blank=True)

    class Meta:
        verbose_name = 'Категория'
        verbose_name_plural = 'Категории'
        ordering = ['name']

    def __str__(self):
        return self.name


class Quiz(models.Model):
    title = models.CharField('Название', max_length=200)
    description = models.TextField('Описание', blank=True)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT,
        related_name='quizzes', verbose_name='Категория',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='quizzes', verbose_name='Автор',
    )
    time_limit_minutes = models.PositiveSmallIntegerField(
        'Время на прохождение (мин)', default=10,
        validators=[MinValueValidator(1), MaxValueValidator(180)],
    )
    is_published = models.BooleanField('Опубликована', default=False)
    created_at = models.DateTimeField('Создана', auto_now_add=True)
    updated_at = models.DateTimeField('Изменена', auto_now=True)

    class Meta:
        verbose_name = 'Викторина'
        verbose_name_plural = 'Викторины'
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    @property
    def question_count(self):
        # если число уже посчитано в запросе (annotate), берём его
        if hasattr(self, '_question_count'):
            return self._question_count
        return self.questions.count()

    @question_count.setter
    def question_count(self, value):
        self._question_count = value


class Question(models.Model):
    quiz = models.ForeignKey(
        Quiz, on_delete=models.CASCADE,
        related_name='questions', verbose_name='Викторина',
    )
    text = models.TextField('Текст вопроса')
    order = models.PositiveSmallIntegerField('Порядок', default=1)
    points = models.PositiveSmallIntegerField('Баллы', default=1)

    class Meta:
        verbose_name = 'Вопрос'
        verbose_name_plural = 'Вопросы'
        ordering = ['order', 'id']

    def __str__(self):
        return self.text[:60]


class AnswerOption(models.Model):
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE,
        related_name='options', verbose_name='Вопрос',
    )
    text = models.CharField('Текст ответа', max_length=300)
    is_correct = models.BooleanField('Правильный', default=False)

    class Meta:
        verbose_name = 'Вариант ответа'
        verbose_name_plural = 'Варианты ответов'
        constraints = [
            # у одного вопроса не может быть двух правильных вариантов
            models.UniqueConstraint(
                fields=['question'],
                condition=Q(is_correct=True),
                name='one_correct_option_per_question',
            ),
        ]

    def __str__(self):
        return self.text