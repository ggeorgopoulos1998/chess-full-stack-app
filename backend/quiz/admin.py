from django.contrib import admin
from .models import Quiz, Question, Choice, GameSession, Player, Answer

class ChoiceInline(admin.TabularInline):
    model = Choice
    extra = 4

class QuestionInline(admin.TabularInline):
    model = Question
    extra = 0

@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ("title", "created_at")
    search_fields = ("title",)
    inlines = [QuestionInline]

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "quiz", "order", "time_limit")
    list_filter = ("quiz",)
    inlines = [ChoiceInline]

@admin.register(GameSession)
class GameSessionAdmin(admin.ModelAdmin):
    list_display = ("pin", "quiz", "host", "status")

@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ("nickname", "game", "score")

@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    list_display = ("player", "question", "is_correct", "points")
