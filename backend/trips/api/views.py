from rest_framework.response import Response
from rest_framework.views import APIView

from ..planner import plan_trip, timezone_at
from ..providers.photon import search_places
from .serializers import TripRequestSerializer, plan_to_json


class PlanView(APIView):
    """POST a trip, get three routes with weather, risk and a recommendation."""

    throttle_scope = "plan"

    def post(self, request):
        serializer = TripRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(plan_to_json(plan_trip(serializer.to_trip())))


class PlacesView(APIView):
    """GET ?q=denver for place suggestions while the driver types."""

    throttle_scope = "places"

    def get(self, request):
        text = request.query_params.get("q", "").strip()[:200]
        places = search_places(text) if len(text) >= 2 else []
        return Response(
            [
                {
                    "label": place.label,
                    "lat": place.lat,
                    "lon": place.lon,
                    "timezone": timezone_at((place.lat, place.lon)),
                }
                for place in places
            ]
        )


class HealthView(APIView):
    def get(self, request):
        return Response({"status": "ok"})
