from django.urls import path

from . import views

app_name = "mtgather"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("parties/", views.match_list, name="list"),
    path("parties/<int:pk>/", views.match_detail, name="detail"),
    path("parties/<int:pk>/deck/", views.set_deck, name="set_deck"),
    path("parties/<int:pk>/resultat/", views.match_toggle_result, name="toggle_result"),
]
