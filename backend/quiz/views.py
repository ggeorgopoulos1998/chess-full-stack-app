import math

from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction, IntegrityError
from django.http import JsonResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST, require_GET

from .models import (
    Quiz, Question, Choice, GameSession,
    Player, Answer, generate_pin,
)

def error(message):
    return JsonResponse({"error": message}, status=400)

def home(request):
    return join(request)

@staff_member_required
@require_POST
def create_game(request, quiz_id):
    quiz = get_object_or_404(Quiz, pk=quiz_id)

    questions = list(quiz.questions.all())

    if not questions:
        return error("Το quiz δεν έχει ερωτήσεις.")

    for q in questions:
        if q.choices.count() != 4 or q.choices.filter(is_correct=True).count() != 1:
            return error("Κάθε ερώτηση χρειάζεται 4 επιλογές και 1 σωστή.")

    for _ in range(20):
        try:
            with transaction.atomic():
                game = GameSession.objects.create(
                    quiz=quiz,
                    host=request.user,
                    pin=generate_pin(),
                )
            return redirect("quiz:host", pin=game.pin)
        except IntegrityError:
            continue

    return error("Αδυναμία δημιουργίας PIN.")

@staff_member_required
def host(request, pin):
    game = get_object_or_404(
        GameSession, pin=pin, host=request.user
    )
    return render(request, "quiz/game.html", {
        "game": game,
        "is_host": True,
    })

def join(request):
    message = ""

    if request.method == "POST":
        pin = request.POST.get("pin", "").strip()
        nickname = request.POST.get("nickname", "").strip()

        if not nickname or len(nickname) > 40:
            message = "Εισάγετε έγκυρο όνομα."
        else:
            try:
                with transaction.atomic():
                    game = GameSession.objects.select_for_update().get(
                        pin=pin, status="lobby"
                    )
                    player = Player.objects.create(
                        game=game,
                        nickname=nickname,
                    )

                request.session[f"quiz_player_{pin}"] = str(player.token)

                return redirect("quiz:player", pin=pin)

            except GameSession.DoesNotExist:
                message = "Το PIN δεν υπάρχει ή το παιχνίδι ξεκίνησε."
            except IntegrityError:
                message = "Το όνομα χρησιμοποιείται ήδη."

    return render(request, "quiz/join.html", {
        "message": message,
    })

def get_player(request, game):
    token = request.session.get(f"quiz_player_{game.pin}")

    if not token:
        raise Http404("Player not found")

    return get_object_or_404(
        Player, game=game, token=token
    )

def player(request, pin):
    game = get_object_or_404(GameSession, pin=pin)
    participant = get_player(request, game)

    return render(request, "quiz/game.html", {
        "game": game,
        "player": participant,
        "is_host": False,
    })

def remaining_seconds(game):
    if not game.current_question or not game.question_started_at:
        return 0

    elapsed = (
        timezone.now() - game.question_started_at
    ).total_seconds()

    return max(0, game.current_question.time_limit - elapsed)

@require_GET
def state(request, pin):
    game = get_object_or_404(GameSession, pin=pin)

    is_host = (
        request.user.is_authenticated
        and request.user.is_staff
        and game.host_id == request.user.pk
        and request.GET.get("role") == "host"
    )

    participant = None if is_host else get_player(request, game)

    remaining = remaining_seconds(game)
    status = game.status

    if status == "question" and remaining <= 0:
        status = "results"

    question = game.current_question
    players = game.players.all()

    data = {
        "pin": game.pin,
        "title": game.quiz.title,
        "status": status,
        "remaining": math.ceil(remaining) if status == "question" else 0,
        "player_count": players.count(),
        "total_questions": game.quiz.questions.count(),
        "leaderboard": [],
        "question": None,
        "answered": False,
    }

    if participant:
        data["score"] = participant.score
        data["nickname"] = participant.nickname

    if status in ("lobby", "results", "finished"):
        data["leaderboard"] = list(
            players.values("nickname", "score")
        )

    if question and status in ("question", "results"):
        question_ids = list(
            game.quiz.questions.values_list("id", flat=True)
        )

        data["question"] = {
            "id": question.id,
            "text": question.text,
            "number": question_ids.index(question.id) + 1,
            "time_limit": question.time_limit,
            "image": question.image.url if question.image else "",
            "choices": list(
                question.choices.order_by("id").values("id", "text")
            ),
        }

        data["answer_count"] = Answer.objects.filter(
            player__game=game,
            question=question,
        ).count()

        if participant:
            answer = Answer.objects.filter(
                player=participant,
                question=question,
            ).first()

            data["answered"] = answer is not None

            if answer and status == "results":
                data["correct"] = answer.is_correct
                data["points"] = answer.points

        if status == "results":
            data["correct_choices"] = list(
                question.choices.filter(
                    is_correct=True
                ).values_list("id", flat=True)
            )

    response = JsonResponse(data)
    response["Cache-Control"] = "no-store"
    return response

@staff_member_required
@require_POST
@transaction.atomic
def advance(request, pin):
    game = get_object_or_404(
        GameSession.objects.select_for_update(),
        pin=pin,
        host=request.user,
    )

    if request.POST.get("expected_question", "") != str(
        game.current_question_id or ""
    ):
        return error("Η κατάσταση του παιχνιδιού άλλαξε.")

    action = request.POST.get("action")

    if action == "reveal":
        if game.status != "question":
            return error("Δεν υπάρχει ενεργή ερώτηση.")

        game.status = "results"
        game.save(update_fields=["status"])
        return JsonResponse({"ok": True})

    if action != "next":
        return error("Μη έγκυρη ενέργεια.")

    if game.status == "finished":
        return error("Το παιχνίδι ολοκληρώθηκε.")

    if game.status == "question" and remaining_seconds(game) > 0:
        return error("Η ερώτηση είναι ακόμη ενεργή.")

    questions = list(game.quiz.questions.all())

    if game.current_question_id:
        ids = [q.id for q in questions]
        index = ids.index(game.current_question_id) + 1
    else:
        index = 0

    if index >= len(questions):
        game.status = "finished"
    else:
        game.current_question = questions[index]
        game.question_started_at = timezone.now()
        game.status = "question"

    game.save()

    return JsonResponse({"ok": True})

@require_POST
@transaction.atomic
def submit_answer(request, pin):
    game = get_object_or_404(
        GameSession.objects.select_for_update(),
        pin=pin,
    )

    participant = get_player(request, game)

    if game.status != "question" or remaining_seconds(game) <= 0:
        return error("Ο χρόνος τελείωσε.")

    if request.POST.get("question_id") != str(game.current_question_id):
        return error("Η ερώτηση έχει αλλάξει.")

    if Answer.objects.filter(
        player=participant,
        question=game.current_question,
    ).exists():
        return error("Έχετε ήδη απαντήσει.")

    choice_id = request.POST.get("choice_id", "")

    if not choice_id.isdigit():
        return error("Μη έγκυρη απάντηση.")

    choice = get_object_or_404(
        Choice,
        id=int(choice_id),
        question=game.current_question,
    )

    remaining = remaining_seconds(game)

    if remaining <= 0:
        return error("Ο χρόνος τελείωσε.")

    points = 0

    if choice.is_correct:
        points = round(
            500 + 500 * remaining / game.current_question.time_limit
        )

    Answer.objects.create(
        player=participant,
        question=game.current_question,
        choice=choice,
        is_correct=choice.is_correct,
        points=points,
        response_time=game.current_question.time_limit - remaining,
    )

    participant.score += points
    participant.save(update_fields=["score"])

    return JsonResponse({"ok": True})

@staff_member_required
def manage(request):
    return render(request, "quiz/manage.html", {
        "quizzes": Quiz.objects.all(),
        "quiz_count": Quiz.objects.count(),
        "question_count": Question.objects.count(),
        "active_games": GameSession.objects.filter(
            host=request.user,
            status__in=["lobby", "question", "results"]
        ).order_by("-created_at"),
    })
