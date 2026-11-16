from django import forms
from django.core.exceptions import ValidationError

from .models import AnswerOption, Question, Quiz

OPTION_SLOTS = 6


class QuizForm(forms.ModelForm):
    class Meta:
        model = Quiz
        fields = ('title', 'description', 'category', 'time_limit_minutes', 'is_published')
        widgets = {'description': forms.Textarea(attrs={'rows': 4})}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('is_published'):
            has_questions = self.instance.pk and self.instance.questions.exists()
            if not has_questions:
                raise ValidationError(
                    'Нельзя опубликовать викторину без вопросов. '
                    'Сначала сохраните её как черновик и добавьте вопросы.'
                )
        return cleaned


class QuestionForm(forms.ModelForm):
    correct = forms.ChoiceField(
        label='Правильный ответ',
        choices=[(str(i), str(i)) for i in range(1, OPTION_SLOTS + 1)],
        error_messages={
            'required': 'Отметьте правильный вариант.',
            'invalid_choice': 'Отметьте правильный вариант.',
        },
    )

    class Meta:
        model = Question
        fields = ('text', 'order', 'points')
        widgets = {'text': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing = list(self.instance.options.order_by('id')) if self.instance.pk else []
        for i in range(1, OPTION_SLOTS + 1):
            option = self.existing[i - 1] if i <= len(self.existing) else None
            self.fields[f'option_{i}'] = forms.CharField(
                label=f'Вариант {i}',
                max_length=300,
                required=False,
                initial=option.text if option else '',
                widget=forms.TextInput(attrs={'placeholder': f'Вариант ответа {i}'}),
            )
            if option and option.is_correct:
                self.fields['correct'].initial = str(i)

    @property
    def main_fields(self):
        return [self['text'], self['order'], self['points']]

    @property
    def option_rows(self):
        current = self['correct'].value()
        return [
            {
                'index': i,
                'field': self[f'option_{i}'],
                'checked': str(current) == str(i),
            }
            for i in range(1, OPTION_SLOTS + 1)
        ]

    def clean(self):
        cleaned = super().clean()
        texts = {}
        for i in range(1, OPTION_SLOTS + 1):
            text = (cleaned.get(f'option_{i}') or '').strip()
            if text:
                texts[i] = text

        if len(texts) < 2:
            raise ValidationError('Заполните минимум два варианта ответа.')

        correct = cleaned.get('correct')
        if correct and int(correct) not in texts:
            raise ValidationError('Правильным нельзя отметить пустой вариант.')

        if len({t.lower() for t in texts.values()}) != len(texts):
            raise ValidationError('Варианты ответа не должны повторяться.')

        cleaned['option_texts'] = texts
        return cleaned

    def save_options(self, question):
        """Сохраняет варианты ответа вопроса. Вызывается после сохранения вопроса."""
        texts = self.cleaned_data['option_texts']
        correct_slot = int(self.cleaned_data['correct'])

        # сначала снимаем отметку у всех, иначе сработает ограничение «один правильный»
        question.options.update(is_correct=False)

        correct_option = None
        for slot in range(1, OPTION_SLOTS + 1):
            text = texts.get(slot)
            option = self.existing[slot - 1] if slot <= len(self.existing) else None

            if text:
                if option:
                    option.text = text
                    option.is_correct = False
                    option.save()
                else:
                    option = AnswerOption.objects.create(question=question, text=text)
                if slot == correct_slot:
                    correct_option = option
            elif option:
                option.delete()

        correct_option.is_correct = True
        correct_option.save()