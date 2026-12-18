from django.urls import path
from . import views

app_name = "quiz"

urlpatterns = [
    path("", views.home, name="home"),
    path("join/", views.join, name="join"),
    path("create/<int:quiz_id>/", views.create_game, name="create"),
    path("host/<str:pin>/", views.host, name="host"),
    path("play/<str:pin>/", views.player, name="player"),
    path("api/<str:pin>/state/", views.state, name="state"),
    path("api/<str:pin>/advance/", views.advance, name="advance"),
    path("api/<str:pin>/answer/", views.submit_answer, name="answer"),
]

urlpatterns += [
    path("manage/", views.manage, name="manage"),
]
