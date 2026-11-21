from rest_framework import serializers

from attempts.models import QuizAttempt
from quizzes.models import AnswerOption, Question, Quiz


class QuizSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source='category.name', read_only=True)
    question_count = serializers.IntegerField(read_only=True)
    total_points = serializers.IntegerField(read_only=True)

    class Meta:
        model = Quiz
        fields = (
            'id', 'title', 'description', 'category',
            'time_limit_minutes', 'question_count', 'total_points', 'created_at',
        )


class OptionSerializer(serializers.ModelSerializer):
    # поля перечислены явно: is_correct сюда никогда не попадает
    class Meta:
        model = AnswerOption
        fields = ('id', 'text')


class QuestionSerializer(serializers.ModelSerializer):
    options = OptionSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = ('id', 'text', 'points', 'options')


class AttemptSerializer(serializers.ModelSerializer):
    quiz = serializers.CharField(source='quiz.title', read_only=True)
    quiz_id = serializers.IntegerField(read_only=True)
    percent = serializers.ReadOnlyField()

    class Meta:
        model = QuizAttempt
        fields = ('id', 'quiz_id', 'quiz', 'score', 'max_score', 'percent', 'finished_at')


class SubmitSerializer(serializers.Serializer):
    """Ответы в формате {"id вопроса": id выбранного варианта}."""
    answers = serializers.DictField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
    )

    def validate_answers(self, value):
        for key in value:
            if not key.isdigit():
                raise serializers.ValidationError(f'Некорректный id вопроса: {key}')
        return value