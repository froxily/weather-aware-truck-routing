from django.urls import path

from trips.api.views import HealthView, PlacesView, PlanView

urlpatterns = [
    path("api/plan/", PlanView.as_view()),
    path("api/places/", PlacesView.as_view()),
    path("api/health/", HealthView.as_view()),
]
