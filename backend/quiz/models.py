import secrets
import uuid

from django.db import models
from cloudinary.models import CloudinaryField
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator


def generate_pin():
    return str(100000 + secrets.randbelow(900000))


class Quiz(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class Question(models.Model):
    quiz = models.ForeignKey(
        Quiz,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    text = models.TextField()
    image = CloudinaryField(
        "image",
        folder="quiz/questions",
        blank=True,
        null=True,
    )
    order = models.PositiveIntegerField(default=1)
    time_limit = models.PositiveIntegerField(
        default=20,
        validators=[MinValueValidator(5), MaxValueValidator(120)],
    )

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.text[:100]


class Choice(models.Model):
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="choices",
    )
    text = models.CharField(max_length=300)
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return self.text


class GameSession(models.Model):

    class Status(models.TextChoices):
        LOBBY = "lobby", "Lobby"
        QUESTION = "question", "Question"
        RESULTS = "results", "Results"
        FINISHED = "finished", "Finished"

    quiz = models.ForeignKey(Quiz, on_delete=models.PROTECT)
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
    )
    pin = models.CharField(max_length=6, unique=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.LOBBY,
    )
    current_question = models.ForeignKey(
        Question,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    question_started_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.quiz.title} - {self.pin}"


class Player(models.Model):
    game = models.ForeignKey(
        GameSession,
        on_delete=models.CASCADE,
        related_name="players",
    )
    nickname = models.CharField(max_length=40)
    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    score = models.PositiveIntegerField(default=0)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-score", "joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["game", "nickname"],
                name="unique_quiz_player_nickname",
            )
        ]

    def __str__(self):
        return self.nickname


class Answer(models.Model):
    player = models.ForeignKey(
        Player,
        on_delete=models.CASCADE,
        related_name="answers",
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.PROTECT,
    )
    choice = models.ForeignKey(
        Choice,
        on_delete=models.PROTECT,
    )
    is_correct = models.BooleanField(default=False)
    points = models.PositiveIntegerField(default=0)
    response_time = models.FloatField(default=0)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["player", "question"],
                name="unique_quiz_player_answer",
            )
        ]
