from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .services import plan_weather_aware_routes


@api_view(["GET"])
def health(request):
    return Response({"status": "ok", "service": "spotter-weather-routing"})


@api_view(["POST"])
def plan_route(request):
    data = request.data or {}
    origin = (data.get("origin") or "").strip()
    destination = (data.get("destination") or "").strip()
    departure_time = (data.get("departure_time") or "").strip()

    if not origin or not destination:
        return Response(
            {"error": "Both 'origin' and 'destination' are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        load_weight_lbs = float(data.get("load_weight_lbs", 25000))
    except (TypeError, ValueError):
        return Response({"error": "Invalid load_weight_lbs."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        sample_interval_miles = int(data.get("sample_interval_miles", 25))
    except (TypeError, ValueError):
        sample_interval_miles = 25

    if sample_interval_miles not in (10, 25, 50):
        return Response(
            {"error": "sample_interval_miles must be 10, 25, or 50."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = plan_weather_aware_routes(
            origin_query=origin,
            destination_query=destination,
            departure_iso=departure_time,
            load_weight_lbs=load_weight_lbs,
            sample_interval_miles=sample_interval_miles,
        )
        return Response(result, status=status.HTTP_200_OK)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as exc:
        return Response(
            {"error": f"Failed to plan weather-aware routes: {exc}"},
            status=status.HTTP_502_BAD_GATEWAY,
        )
