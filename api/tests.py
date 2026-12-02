import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from django.db import close_old_connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from rest_framework.test import APITestCase

from attempts.models import AttemptAnswer, QuizAttempt
from quizzes.models import AnswerOption, Category, Question, Quiz

User = get_user_model()


class ApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='student', password='pass12345')
        self.other = User.objects.create_user(username='other', password='pass12345')

        category = Category.objects.create(name='История')
        self.quiz = Quiz.objects.create(
            title='Тест', category=category, time_limit_minutes=5, is_published=True,
        )
        self.draft = Quiz.objects.create(
            title='Черновик', category=category, is_published=False,
        )
        # опубликованная викторина без вопросов
        self.empty_quiz = Quiz.objects.create(
            title='Пустая', category=category, time_limit_minutes=5, is_published=True,
        )

        # два вопроса, у каждого один правильный и один неправильный вариант
        self.correct = {}
        self.wrong = {}
        self.question_ids = []
        for i in range(1, 3):
            question = Question.objects.create(
                quiz=self.quiz, text=f'Вопрос {i}', order=i, points=1,
            )
            right = AnswerOption.objects.create(
                question=question, text='Верно', is_correct=True,
            )
            wrong = AnswerOption.objects.create(
                question=question, text='Неверно', is_correct=False,
            )
            self.correct[str(question.id)] = right.id
            self.wrong[str(question.id)] = wrong.id
            self.question_ids.append(question.id)

    def start_attempt(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(f'/api/quizzes/{self.quiz.id}/start/')
        self.assertEqual(response.status_code, 200)
        return response

    def submit(self, attempt_id, answers):
        return self.client.post(
            f'/api/attempts/{attempt_id}/submit/', {'answers': answers}, format='json',
        )

    # ------------------------------------------------------------------
    # Базовые тесты (1-8)
    # ------------------------------------------------------------------

    def test_quiz_list_shows_only_published_without_correct_answers(self):
        response = self.client.get('/api/quizzes/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        # опубликованы «Тест» и «Пустая», черновик не виден
        self.assertEqual(data['count'], 2)
        titles = [item['title'] for item in data['results']]
        self.assertIn('Тест', titles)
        self.assertNotIn('Черновик', titles)
        quiz_item = next(i for i in data['results'] if i['title'] == 'Тест')
        self.assertEqual(quiz_item['question_count'], 2)
        self.assertEqual(quiz_item['total_points'], 2)
        self.assertNotIn('is_correct', response.content.decode())

    def test_attempts_require_login(self):
        response = self.client.get('/api/attempts/')
        self.assertIn(response.status_code, (401, 403))

    def test_start_hides_correct_answers(self):
        response = self.start_attempt()
        data = response.json()
        self.assertIn('attempt_id', data)
        self.assertEqual(len(data['questions']), 2)
        self.assertNotIn('is_correct', response.content.decode())

    def test_cannot_start_unpublished_quiz(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(f'/api/quizzes/{self.draft.id}/start/')
        self.assertEqual(response.status_code, 404)

    def test_correct_answers_give_full_score(self):
        attempt_id = self.start_attempt().json()['attempt_id']
        response = self.submit(attempt_id, self.correct)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['score'], 2)
        self.assertEqual(data['max_score'], 2)
        self.assertEqual(data['percent'], 100)
        self.assertFalse(data['timed_out'])

    def test_late_answers_are_not_counted(self):
        attempt_id = self.start_attempt().json()['attempt_id']
        # сдвигаем срок на минуту в прошлое (больше запаса в 10 секунд)
        QuizAttempt.objects.filter(pk=attempt_id).update(
            deadline=timezone.now() - timedelta(seconds=60),
        )
        response = self.submit(attempt_id, self.correct)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['score'], 0)
        self.assertTrue(data['timed_out'])

    def test_user_cannot_submit_foreign_attempt(self):
        attempt_id = self.start_attempt().json()['attempt_id']
        self.client.force_authenticate(self.other)
        response = self.submit(attempt_id, self.correct)
        self.assertEqual(response.status_code, 404)

    def test_second_submit_is_rejected(self):
        attempt_id = self.start_attempt().json()['attempt_id']
        self.submit(attempt_id, self.correct)
        response = self.submit(attempt_id, self.correct)
        self.assertEqual(response.status_code, 409)

    # ------------------------------------------------------------------
    # Пункт 6: повторная / двойная отправка на завершение (тест 9, 10)
    # ------------------------------------------------------------------

    def test_double_submit_does_not_double_score(self):
        """Две отправки одной попытки подряд: баллы начисляются один раз."""
        attempt_id = self.start_attempt().json()['attempt_id']

        first = self.submit(attempt_id, self.correct)
        second = self.submit(attempt_id, self.correct)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)

        attempt = QuizAttempt.objects.get(pk=attempt_id)
        self.assertEqual(attempt.score, 2)
        self.assertEqual(attempt.max_score, 2)
        # ответов ровно по числу вопросов, дублей нет
        self.assertEqual(
            AttemptAnswer.objects.filter(attempt=attempt).count(), 2,
        )
        # у пользователя одна попытка по этой викторине
        self.assertEqual(
            QuizAttempt.objects.filter(user=self.user, quiz=self.quiz).count(), 1,
        )

    def test_repeated_start_returns_same_attempt(self):
        """Повторный старт не создаёт новую попытку и не сбрасывает срок."""
        first = self.start_attempt().json()
        second = self.start_attempt().json()
        self.assertEqual(first['attempt_id'], second['attempt_id'])
        self.assertEqual(first['deadline'], second['deadline'])
        self.assertEqual(
            QuizAttempt.objects.filter(user=self.user, quiz=self.quiz).count(), 1,
        )

    # ------------------------------------------------------------------
    # Пункт 7: правильные ответы недоступны до завершения (тест 11, 12)
    # ------------------------------------------------------------------

    def test_is_correct_hidden_in_all_endpoints_before_finish(self):
        """Ни один эндпоинт до завершения попытки не отдаёт is_correct."""
        start = self.start_attempt()
        attempt_id = start.json()['attempt_id']

        urls = [
            '/api/quizzes/',
            f'/api/quizzes/{self.quiz.id}/',
            '/api/attempts/',
            '/api/rating/',
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertNotEqual(response.status_code, 500, url)
            self.assertNotIn('is_correct', response.content.decode(), url)

        # ответ на старт тоже не содержит правильных вариантов
        self.assertNotIn('is_correct', start.content.decode())
        # и результат незавершённой попытки закрыт (409), данных нет
        response = self.client.get(f'/api/attempts/{attempt_id}/')
        self.assertNotIn('is_correct', response.content.decode())

    def test_unfinished_attempt_result_is_not_available(self):
        """Результат незавершённой попытки получить нельзя (код 409)."""
        attempt_id = self.start_attempt().json()['attempt_id']
        response = self.client.get(f'/api/attempts/{attempt_id}/')
        self.assertEqual(response.status_code, 409)

    # ------------------------------------------------------------------
    # Пункт 8: нет вопросов и неправильные входные данные (тесты 13-17)
    # ------------------------------------------------------------------

    def test_cannot_start_quiz_without_questions(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(f'/api/quizzes/{self.empty_quiz.id}/start/')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            QuizAttempt.objects.filter(user=self.user, quiz=self.empty_quiz).exists(),
        )

    def test_start_nonexistent_quiz_returns_404(self):
        self.client.force_authenticate(self.user)
        response = self.client.post('/api/quizzes/99999/start/')
        self.assertEqual(response.status_code, 404)

    def test_submit_with_invalid_format_returns_400(self):
        """Список вместо словаря и нечисловой id варианта дают 400, а не 500."""
        attempt_id = self.start_attempt().json()['attempt_id']

        response = self.submit(attempt_id, ['abc'])
        self.assertEqual(response.status_code, 400)

        question_id = str(self.question_ids[0])
        response = self.submit(attempt_id, {question_id: 'abc'})
        self.assertEqual(response.status_code, 400)

        # попытка осталась незавершённой, её можно ещё отправить правильно
        attempt = QuizAttempt.objects.get(pk=attempt_id)
        self.assertIsNone(attempt.finished_at)

    def test_submit_empty_answers_gives_zero(self):
        attempt_id = self.start_attempt().json()['attempt_id']
        response = self.submit(attempt_id, {})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['score'], 0)
        self.assertEqual(data['max_score'], 2)

    def test_option_from_another_question_is_not_counted(self):
        """Вариант от другого вопроса не засчитывается (и не вызывает 500)."""
        attempt_id = self.start_attempt().json()['attempt_id']
        q1, q2 = (str(q) for q in self.question_ids)
        # на вопрос 1 отправляем правильный вариант вопроса 2 и наоборот
        answers = {q1: self.correct[q2], q2: self.correct[q1]}
        response = self.submit(attempt_id, answers)
        self.assertIn(response.status_code, (200, 400))
        if response.status_code == 200:
            self.assertEqual(response.json()['score'], 0)

class ConcurrentSubmitTests(TransactionTestCase):
    """Проверка двух реально параллельных HTTP-запросов к одному завершению."""
    reset_sequences = True

    def setUp(self):
        self.user = User.objects.create_user(username='parallel', password='pass12345')
        category = Category.objects.create(name='Параллельная проверка')
        self.quiz = Quiz.objects.create(
            title='Конкурентная викторина', category=category,
            time_limit_minutes=5, is_published=True,
        )
        self.correct = {}
        for index in range(2):
            question = Question.objects.create(
                quiz=self.quiz, text=f'Вопрос {index + 1}', order=index + 1, points=1,
            )
            option = AnswerOption.objects.create(
                question=question, text='Правильный', is_correct=True,
            )
            AnswerOption.objects.create(
                question=question, text='Неправильный', is_correct=False,
            )
            self.correct[str(question.id)] = option.id

        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.post(f'/api/quizzes/{self.quiz.id}/start/')
        self.assertEqual(response.status_code, 200)
        self.attempt_id = response.json()['attempt_id']

    def test_two_simultaneous_submit_requests_finish_only_once(self):
        barrier = Barrier(2)
        user_id = self.user.pk
        attempt_id = self.attempt_id
        quiz_id = self.quiz.pk
        answers = self.correct

        def send_request():
            close_old_connections()
            try:
                user = User.objects.get(pk=user_id)
                client = APIClient()
                client.force_authenticate(user=user)
                barrier.wait(timeout=10)
                response = client.post(
                    f'/api/attempts/{attempt_id}/submit/',
                    {'answers': answers}, format='json',
                )
                return response.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            statuses = list(executor.map(lambda _: send_request(), range(2)))

        self.assertCountEqual(statuses, [200, 409])
        attempt = QuizAttempt.objects.get(pk=attempt_id)
        self.assertIsNotNone(attempt.finished_at)
        self.assertEqual(attempt.score, 2)
        self.assertEqual(attempt.max_score, 2)
        self.assertEqual(
            AttemptAnswer.objects.filter(attempt_id=attempt_id).count(), 2,
        )
        self.assertEqual(
            QuizAttempt.objects.filter(user_id=user_id, quiz_id=quiz_id).count(), 1,
        )
