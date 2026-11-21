from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from attempts.models import QuizAttempt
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

        # два вопроса, у каждого один правильный и один неправильный вариант
        self.correct = {}
        for i in range(1, 3):
            question = Question.objects.create(
                quiz=self.quiz, text=f'Вопрос {i}', order=i, points=1,
            )
            right = AnswerOption.objects.create(
                question=question, text='Верно', is_correct=True,
            )
            AnswerOption.objects.create(
                question=question, text='Неверно', is_correct=False,
            )
            self.correct[str(question.id)] = right.id

    def start_attempt(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(f'/api/quizzes/{self.quiz.id}/start/')
        self.assertEqual(response.status_code, 200)
        return response

    def submit(self, attempt_id, answers):
        return self.client.post(
            f'/api/attempts/{attempt_id}/submit/', {'answers': answers}, format='json',
        )

    def test_quiz_list_shows_only_published_without_correct_answers(self):
        response = self.client.get('/api/quizzes/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['count'], 1)
        self.assertEqual(data['results'][0]['question_count'], 2)
        self.assertEqual(data['results'][0]['total_points'], 2)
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