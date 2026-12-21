"""
Domain logic for Weather-Aware Truck Routing:
- Risk thresholds (Wind, Rain, Snow)
- Load weight rules
- Haversine distance & route checkpoint sampling (10 / 25 / 50 miles)
- Route recommendation ranking
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from typing import Dict, List, Sequence, Tuple

RISK_LEVELS = ("Low", "Moderate", "High", "Severe", "No Travel")
RISK_SCORE = {
    "Low": 1,
    "Moderate": 2,
    "High": 3,
    "Severe": 4,
    "No Travel": 5,
}
METERS_PER_MILE = 1609.344


@dataclass(frozen=True)
class WeatherSample:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


def classify_wind(wind_mph: float) -> str:
    """Classify wind speed (mph) per specification."""
    if wind_mph >= 55:
        return "No Travel"
    if wind_mph >= 45:
        return "Severe"
    if wind_mph >= 35:
        return "High"
    if wind_mph >= 25:
        return "Moderate"
    return "Low"


def classify_rain(rain_in_hr: float) -> str:
    """Classify rainfall rate (in/hr) per specification."""
    if rain_in_hr > 1.00:
        return "No Travel"
    if rain_in_hr >= 0.50:
        return "Severe"
    if rain_in_hr >= 0.25:
        return "High"
    if rain_in_hr >= 0.10:
        return "Moderate"
    return "Low"


def classify_snow(snow_in_hr: float) -> str:
    """Classify snowfall rate (in/hr) per specification."""
    if snow_in_hr > 3.0:
        return "No Travel"
    if snow_in_hr >= 2.0:
        return "Severe"
    if snow_in_hr >= 1.0:
        return "High"
    if snow_in_hr >= 0.5:
        return "Moderate"
    return "Low"


def evaluate_checkpoint_risk(weather: WeatherSample, load_weight_lbs: float) -> Dict[str, object]:
    """
    Combine Wind, Rain, Snow classifications and Load Weight rules.
    Load rules:
      - >=55 mph -> No Travel for any load
      - 45-54 mph + >30,000 lb -> No Travel
      - 35-44 mph + >40,000 lb -> Severe
    """
    wind_risk = classify_wind(weather.wind_mph)
    rain_risk = classify_rain(weather.rain_in_hr)
    snow_risk = classify_snow(weather.snow_in_hr)

    load_override_reason = None
    effective_wind_risk = wind_risk

    if weather.wind_mph >= 55:
        effective_wind_risk = "No Travel"
        load_override_reason = "Wind >= 55 mph (No Travel for any load)"
    elif 45 <= weather.wind_mph < 55 and load_weight_lbs > 30000:
        effective_wind_risk = "No Travel"
        load_override_reason = "Wind 45-54 mph with load > 30,000 lb -> No Travel"
    elif 35 <= weather.wind_mph < 45 and load_weight_lbs > 40000:
        effective_wind_risk = "Severe"
        load_override_reason = "Wind 35-44 mph with load > 40,000 lb -> Severe"

    candidates = [
        ("Wind", effective_wind_risk),
        ("Rain", rain_risk),
        ("Snow", snow_risk),
    ]
    dominant_factor, overall_risk = max(candidates, key=lambda pair: RISK_SCORE[pair[1]])

    return {
        "risk_level": overall_risk,
        "risk_score": RISK_SCORE[overall_risk],
        "dominant_factor": load_override_reason or dominant_factor,
        "breakdown": {
            "wind": effective_wind_risk,
            "rain": rain_risk,
            "snow": snow_risk,
        },
        "load_override": load_override_reason is not None,
    }


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two (lat, lon) points in miles."""
    r_miles = 3958.7613
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r_miles * math.asin(min(1.0, math.sqrt(a)))


def sample_route_checkpoints(
    coords_lon_lat: Sequence[Tuple[float, float]],
    total_distance_miles: float,
    total_duration_seconds: float,
    departure_dt: datetime,
    interval_miles: int = 25,
) -> List[Dict[str, object]]:
    """
    Sample checkpoints every `interval_miles` (10 / 25 / 50) along the route polyline,
    interpolating exact (lat, lon) and estimated arrival time (ETA).
    Always includes Origin (mile 0) and Destination (final mile).
    """
    if not coords_lon_lat:
        return []
    if interval_miles not in (10, 25, 50):
        interval_miles = 25

    # Build cumulative geometric distances along polyline
    cum_miles = [0.0]
    for i in range(1, len(coords_lon_lat)):
        lon1, lat1 = coords_lon_lat[i - 1]
        lon2, lat2 = coords_lon_lat[i]
        cum_miles.append(cum_miles[-1] + haversine_miles(lat1, lon1, lat2, lon2))

    geom_total = cum_miles[-1] or max(total_distance_miles, 0.01)
    effective_total = total_distance_miles if total_distance_miles > 0 else geom_total

    # Target mileposts: 0, interval, 2*interval, ..., total
    targets = [0.0]
    m = float(interval_miles)
    while m < effective_total - 0.5:
        targets.append(m)
        m += interval_miles
    targets.append(effective_total)

    checkpoints = []
    seg_idx = 0
    for idx, target_mile in enumerate(targets):
        # Map road-distance target_mile onto geometric polyline distance
        geom_target = (target_mile / effective_total) * geom_total if effective_total > 0 else 0.0
        while seg_idx < len(cum_miles) - 2 and cum_miles[seg_idx + 1] < geom_target:
            seg_idx += 1

        d0 = cum_miles[seg_idx]
        d1 = cum_miles[min(seg_idx + 1, len(cum_miles) - 1)]
        lon0, lat0 = coords_lon_lat[seg_idx]
        lon1, lat1 = coords_lon_lat[min(seg_idx + 1, len(coords_lon_lat) - 1)]

        if d1 > d0:
            t = max(0.0, min(1.0, (geom_target - d0) / (d1 - d0)))
        else:
            t = 0.0

        lat = lat0 + t * (lat1 - lat0)
        lon = lon0 + t * (lon1 - lon0)
        progress = (target_mile / effective_total) if effective_total > 0 else 0.0
        eta = departure_dt + timedelta(seconds=progress * total_duration_seconds)

        checkpoints.append({
            "index": idx,
            "mile": round(target_mile, 1),
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "eta_iso": eta.astimezone(timezone.utc).isoformat(),
            "hours_from_departure": round((eta - departure_dt).total_seconds() / 3600.0, 2),
        })

    return checkpoints


def summarize_and_rank_routes(routes: List[Dict[str, object]], interval_miles: int) -> List[Dict[str, object]]:
    """
    Compute per-route exposure miles (No Travel, Severe, High, Moderate, Low),
    average risk score, and rank routes according to specification:
      1. Fewest No Travel miles (safety gate)
      2. Fewest Severe miles
      3. Fewest High miles
      4. Lowest average risk
      5. Shortest travel time
    """
    for route in routes:
        cps = route.get("checkpoints", [])
        total_miles = float(route.get("distance_miles", 0.0))
        counts = {lvl: 0 for lvl in RISK_LEVELS}
        miles_by_risk = {lvl: 0.0 for lvl in RISK_LEVELS}

        for i, cp in enumerate(cps):
            lvl = cp["risk"]["risk_level"]
            counts[lvl] += 1
            if i < len(cps) - 1:
                seg_miles = max(0.0, cps[i + 1]["mile"] - cp["mile"])
            else:
                seg_miles = 0.0
            miles_by_risk[lvl] += seg_miles

        avg_risk = (
            sum(cp["risk"]["risk_score"] for cp in cps) / len(cps)
            if cps
            else 1.0
        )
        max_risk = max((cp["risk"]["risk_level"] for cp in cps), key=lambda l: RISK_SCORE[l], default="Low")

        route["summary"] = {
            "total_miles": round(total_miles, 1),
            "duration_minutes": round(float(route.get("duration_seconds", 0.0)) / 60.0, 1),
            "checkpoint_count": len(cps),
            "interval_miles": interval_miles,
            "no_travel_miles": round(miles_by_risk["No Travel"], 1),
            "severe_miles": round(miles_by_risk["Severe"], 1),
            "high_miles": round(miles_by_risk["High"], 1),
            "moderate_miles": round(miles_by_risk["Moderate"], 1),
            "low_miles": round(miles_by_risk["Low"], 1),
            "average_risk": round(avg_risk, 2),
            "max_risk": max_risk,
            "counts": counts,
            "has_no_travel": miles_by_risk["No Travel"] > 0 or counts["No Travel"] > 0,
        }

    ranked = sorted(
        routes,
        key=lambda r: (
            r["summary"]["no_travel_miles"],
            r["summary"]["severe_miles"],
            r["summary"]["high_miles"],
            r["summary"]["average_risk"],
            r["summary"]["duration_minutes"],
        ),
    )

    for idx, route in enumerate(ranked):
        route["rank"] = idx + 1
        route["is_recommended"] = idx == 0
        s = route["summary"]
        if idx == 0:
            if s["has_no_travel"]:
                reason = "Lowest-risk option available, though No Travel conditions exist — delay departure."
            else:
                reason = (
                    f"Best balance: {s['severe_miles']} Severe mi, {s['high_miles']} High mi, "
                    f"avg risk {s['average_risk']}/5, {round(s['duration_minutes'] / 60, 1)}h travel time."
                )
        else:
            reason = (
                f"Ranked #{idx + 1}: {s['no_travel_miles']} No Travel mi, {s['severe_miles']} Severe mi, "
                f"{s['high_miles']} High mi, avg risk {s['average_risk']}/5."
            )
        route["recommendation_reason"] = reason

    return ranked
