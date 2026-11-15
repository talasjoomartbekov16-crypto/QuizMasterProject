from django.contrib import admin

from .models import AnswerOption, Category, Question, Quiz


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    extra = 4


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'time_limit_minutes', 'is_published', 'created_at')
    list_filter = ('category', 'is_published')
    search_fields = ('title',)


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('text', 'quiz', 'order', 'points')
    list_filter = ('quiz',)
    inlines = [AnswerOptionInline]