from django.db.models import Count, IntegerField, Prefetch, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from attempts.models import QuizAttempt
from attempts.ranking import build_leaderboard
from attempts.services import AttemptAlreadyFinished, finalize_attempt, start_attempt
from quizzes.models import AnswerOption, Quiz

from .serializers import (
    AttemptSerializer, QuestionSerializer, QuizSerializer, SubmitSerializer,
)


def published_quizzes():
    return (
        Quiz.objects.filter(is_published=True)
        .select_related('category')
        .annotate(
            question_count=Count('questions'),
            total_points=Coalesce(Sum('questions__points'), Value(0), output_field=IntegerField()),
        )
    )


class QuizListView(generics.ListAPIView):
    """Список опубликованных викторин. Параметры: ?q=текст, ?category=id"""
    serializer_class = QuizSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        quizzes = published_quizzes()
        query = self.request.query_params.get('q', '').strip()
        category = self.request.query_params.get('category', '')

        if query:
            # SQLite различает регистр кириллицы, поэтому пробуем несколько написаний
            condition = Q()
            for text in {query, query.lower(), query.upper(), query.capitalize()}:
                condition |= Q(title__icontains=text) | Q(description__icontains=text)
            quizzes = quizzes.filter(condition)

        if category.isdigit():
            quizzes = quizzes.filter(category_id=int(category))

        return quizzes.order_by('-created_at')


class QuizDetailView(generics.RetrieveAPIView):
    """Информация о викторине (без вопросов и без ответов)."""
    serializer_class = QuizSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return published_quizzes()


class QuizStartView(APIView):
    """Начать попытку: сервер запоминает срок и отдаёт вопросы без правильных ответов."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        quiz = get_object_or_404(Quiz, pk=pk, is_published=True)
        if not quiz.questions.exists():
            return Response(
                {'detail': 'В этой викторине пока нет вопросов.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        attempt = start_attempt(request.user, quiz)
        options = Prefetch(
            'options', queryset=AnswerOption.objects.only('id', 'text', 'question_id')
        )
        questions = quiz.questions.prefetch_related(options)
        seconds_left = max(int((attempt.deadline - timezone.now()).total_seconds()), 0)

        return Response({
            'attempt_id': attempt.id,
            'quiz': quiz.title,
            'deadline': attempt.deadline,
            'seconds_left': seconds_left,
            'questions': QuestionSerializer(questions, many=True).data,
        })


def build_result(attempt):
    """Результат завершённой попытки. Правильные ответы раскрываются только здесь."""
    answers = (
        attempt.answers
        .select_related('question')
        .prefetch_related('question__options')
        .order_by('question__order', 'question__id')
    )
    review = []
    for a in answers:
        correct = next((o for o in a.question.options.all() if o.is_correct), None)
        review.append({
            'question_id': a.question_id,
            'question': a.question.text,
            'selected_option_id': a.selected_option_id,
            'correct_option_id': correct.id if correct else None,
            'is_correct': a.is_correct,
        })
    return {
        'attempt_id': attempt.id,
        'quiz': attempt.quiz.title,
        'score': attempt.score,
        'max_score': attempt.max_score,
        'percent': attempt.percent,
        'timed_out': attempt.finished_at > attempt.deadline,
        'review': review,
    }


class AttemptSubmitView(APIView):
    """Отправить ответы. Время и баллы проверяет сервер."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        attempt = get_object_or_404(
            QuizAttempt.objects.select_related('quiz'), pk=pk, user=request.user
        )
        if attempt.finished_at:
            return Response(
                {'detail': 'Попытка уже завершена.'},
                status=status.HTTP_409_CONFLICT,
            )

        serializer = SubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        selected = {k: str(v) for k, v in serializer.validated_data['answers'].items()}

        try:
            attempt = finalize_attempt(attempt, selected)
        except AttemptAlreadyFinished:
            # параллельный запрос успел завершить попытку раньше
            return Response(
                {'detail': 'Попытка уже завершена.'},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(build_result(attempt))


class AttemptListView(generics.ListAPIView):
    """Мои завершённые попытки."""
    serializer_class = AttemptSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            QuizAttempt.objects
            .filter(user=self.request.user, finished_at__isnull=False)
            .select_related('quiz')
            .order_by('-finished_at')
        )


class AttemptDetailView(APIView):
    """Результат моей завершённой попытки."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        attempt = get_object_or_404(
            QuizAttempt.objects.select_related('quiz'), pk=pk, user=request.user
        )
        if not attempt.finished_at:
            return Response(
                {'detail': 'Попытка ещё не завершена.'},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(build_result(attempt))


class RatingView(APIView):
    """Таблица лидеров (топ-50) и место текущего пользователя."""
    permission_classes = [AllowAny]

    def get(self, request):
        entries = build_leaderboard()
        fields = ('place', 'username', 'points', 'quizzes')
        top = [{key: e[key] for key in fields} for e in entries[:50]]

        me = None
        if request.user.is_authenticated:
            mine = next((e for e in entries if e['user_id'] == request.user.id), None)
            if mine:
                me = {key: mine[key] for key in fields}

        return Response({'players': len(entries), 'top': top, 'me': me})