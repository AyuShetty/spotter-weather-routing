"""
External API integrations for Geocoding, OSRM 3-Route Generation, and
Batched Open-Meteo 0-48h Weather Sampling + Corridor Heatmap Generation.
"""

from datetime import datetime, timezone
import math
from typing import Dict, List, Optional, Tuple
import requests

from .risk import (
    METERS_PER_MILE,
    WeatherSample,
    evaluate_checkpoint_risk,
    sample_route_checkpoints,
    summarize_and_rank_routes,
)

HTTP_TIMEOUT = 15
USER_AGENT = "SpotterWeatherTruckRouting/1.0"


def geocode_place(query: str) -> Dict[str, object]:
    """Geocode a city/address using Open-Meteo Geocoding with Nominatim fallback."""
    q = query.strip()
    if not q:
        raise ValueError("Location query cannot be empty.")

    # Handle direct "lat, lon" input
    parts = [p.strip() for p in q.split(",")]
    if len(parts) == 2:
        try:
            lat, lon = float(parts[0]), float(parts[1])
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return {"name": f"{lat:.4f}, {lon:.4f}", "lat": lat, "lon": lon}
        except ValueError:
            pass

    # Primary: Open-Meteo Geocoding (split "City, State" -> search city, match state/country)
    city_token = parts[0]
    try:
        resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city_token, "count": 8, "language": "en", "format": "json"},
            headers={"User-Agent": USER_AGENT},
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
        if results:
            # Prefer match containing secondary tokens (e.g., "IL", "Colorado", "TX")
            if len(parts) > 1:
                hint = parts[1].lower()
                for r in results:
                    admin = f"{r.get('admin1', '')} {r.get('country_code', '')} {r.get('country', '')}".lower()
                    if hint in admin:
                        label = ", ".join(filter(None, [r.get("name"), r.get("admin1"), r.get("country_code")]))
                        return {"name": label, "lat": r["latitude"], "lon": r["longitude"]}
            r0 = results[0]
            label = ", ".join(filter(None, [r0.get("name"), r0.get("admin1"), r0.get("country_code")]))
            return {"name": label, "lat": r0["latitude"], "lon": r0["longitude"]}
    except requests.RequestException:
        pass

    # Fallback: Nominatim
    resp = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": q, "format": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=HTTP_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data:
        raise ValueError(f"Could not geocode location: {query}")
    return {
        "name": data[0].get("display_name", q).split(",")[0:3] and ", ".join(data[0].get("display_name", q).split(",")[:2]),
        "lat": float(data[0]["lat"]),
        "lon": float(data[0]["lon"]),
    }


def _osrm_route_request(waypoints_lon_lat: List[Tuple[float, float]], alternatives: int = 3) -> List[dict]:
    coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in waypoints_lon_lat)
    url = f"https://router.project-osrm.org/route/v1/driving/{coord_str}"
    params = {
        "alternatives": str(alternatives) if len(waypoints_lon_lat) == 2 else "false",
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }
    resp = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != "Ok":
        return []
    return payload.get("routes") or []


def fetch_three_routes(origin: Dict[str, object], destination: Dict[str, object]) -> List[dict]:
    """
    Fetch up to 3 distinct driving routes from OSRM.
    If OSRM returns fewer than 3 alternatives, generate northern/southern or
    east/west perpendicular waypoint detours to guarantee 3 route options.
    """
    o_lon, o_lat = float(origin["lon"]), float(origin["lat"])
    d_lon, d_lat = float(destination["lon"]), float(destination["lat"])

    routes = _osrm_route_request([(o_lon, o_lat), (d_lon, d_lat)], alternatives=3)

    # Deduplicate by rounded distance + duration
    unique: List[dict] = []
    seen_sig = set()
    for r in routes:
        sig = (round(r["distance"] / 5000), round(r["duration"] / 300))
        if sig not in seen_sig:
            seen_sig.add(sig)
            unique.append(r)

    if len(unique) < 3:
        mid_lon = (o_lon + d_lon) / 2.0
        mid_lat = (o_lat + d_lat) / 2.0
        dx = d_lon - o_lon
        dy = d_lat - o_lat
        length = math.hypot(dx, dy) or 1.0
        # Perpendicular unit vector * ~12% of corridor length
        perp_lon = (-dy / length) * max(0.18, length * 0.14)
        perp_lat = (dx / length) * max(0.18, length * 0.14)

        for sign in (1.0, -1.0, 1.8, -1.8):
            if len(unique) >= 3:
                break
            via = (mid_lon + sign * perp_lon, mid_lat + sign * perp_lat)
            try:
                detours = _osrm_route_request([(o_lon, o_lat), via, (d_lon, d_lat)], alternatives=1)
                for r in detours:
                    sig = (round(r["distance"] / 5000), round(r["duration"] / 300))
                    if sig not in seen_sig:
                        seen_sig.add(sig)
                        unique.append(r)
                        break
            except requests.RequestException:
                continue

    return unique[:3]


def fetch_weather_batch(points: List[Tuple[float, float]]) -> List[Dict[str, object]]:
    """
    Fetch 48-hour hourly forecast (wind mph, rain in/hr, snow in/hr) for a list of
    (lat, lon) coordinates using Open-Meteo batched endpoint.
    """
    if not points:
        return []

    results: List[Dict[str, object]] = []
    chunk_size = 45  # Safe URL length for Open-Meteo batching
    for start in range(0, len(points), chunk_size):
        chunk = points[start : start + chunk_size]
        lats = ",".join(f"{lat:.4f}" for lat, _ in chunk)
        lons = ",".join(f"{lon:.4f}" for _, lon in chunk)
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lats,
                "longitude": lons,
                "hourly": "wind_speed_10m,rain,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "forecast_hours": 49,
                "timezone": "UTC",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=20,
        )
        resp.raise_for_status()
        payload = resp.json()
        entries = payload if isinstance(payload, list) else [payload]

        for entry in entries:
            hourly = entry.get("hourly") or {}
            units = entry.get("hourly_units") or {}
            snow_unit = (units.get("snowfall") or "cm").lower()
            snow_div = 2.54 if "cm" in snow_unit else 1.0

            times = hourly.get("time") or []
            winds = hourly.get("wind_speed_10m") or []
            rains = hourly.get("rain") or []
            snows = hourly.get("snowfall") or []

            results.append({
                "times": times,
                "wind_mph": [float(w or 0.0) for w in winds],
                "rain_in_hr": [float(r or 0.0) for r in rains],
                "snow_in_hr": [round(float(s or 0.0) / snow_div, 3) for s in snows],
            })

    return results


def _weather_at_hour(forecast: Dict[str, object], hour_offset: int) -> WeatherSample:
    winds = forecast.get("wind_mph") or [0.0]
    rains = forecast.get("rain_in_hr") or [0.0]
    snows = forecast.get("snow_in_hr") or [0.0]
    idx = max(0, min(len(winds) - 1, hour_offset))
    return WeatherSample(
        wind_mph=round(winds[idx], 1),
        rain_in_hr=round(rains[idx], 3),
        snow_in_hr=round(snows[idx], 3),
    )


def plan_weather_aware_routes(
    origin_query: str,
    destination_query: str,
    departure_iso: str,
    load_weight_lbs: float,
    sample_interval_miles: int = 25,
) -> Dict[str, object]:
    """Full pipeline: Geocode -> 3 Routes -> Sample Checkpoints -> Batch Weather -> Rank & Heatmap."""
    origin = geocode_place(origin_query)
    destination = geocode_place(destination_query)

    try:
        departure_dt = datetime.fromisoformat(departure_iso.replace("Z", "+00:00"))
        if departure_dt.tzinfo is None:
            departure_dt = departure_dt.replace(tzinfo=timezone.utc)
    except Exception:
        departure_dt = datetime.now(timezone.utc)

    now_utc = datetime.now(timezone.utc)
    base_hour_offset = max(0, min(48, int(round((departure_dt - now_utc).total_seconds() / 3600.0))))

    raw_routes = fetch_three_routes(origin, destination)
    if not raw_routes:
        raise ValueError("Routing API could not find driving routes between these locations.")

    # Build checkpoints for each route
    route_structs = []
    all_cp_coords: List[Tuple[float, float]] = []
    for idx, r in enumerate(raw_routes):
        coords_lon_lat = r["geometry"]["coordinates"]
        dist_miles = float(r["distance"]) / METERS_PER_MILE
        dur_seconds = float(r["duration"])

        # Decimate geometry slightly for fast frontend rendering while preserving shape
        step = max(1, len(coords_lon_lat) // 220)
        display_coords = [[c[1], c[0]] for c in coords_lon_lat[::step]]
        if display_coords and display_coords[-1] != [coords_lon_lat[-1][1], coords_lon_lat[-1][0]]:
            display_coords.append([coords_lon_lat[-1][1], coords_lon_lat[-1][0]])

        cps = sample_route_checkpoints(
            coords_lon_lat=coords_lon_lat,
            total_distance_miles=dist_miles,
            total_duration_seconds=dur_seconds,
            departure_dt=departure_dt,
            interval_miles=sample_interval_miles,
        )
        start_idx = len(all_cp_coords)
        for cp in cps:
            all_cp_coords.append((cp["lat"], cp["lon"]))

        route_structs.append({
            "id": f"route-{idx + 1}",
            "name": f"Route {chr(65 + idx)}",
            "distance_miles": dist_miles,
            "duration_seconds": dur_seconds,
            "geometry_lat_lon": display_coords,
            "checkpoints": cps,
            "_cp_slice": (start_idx, len(all_cp_coords)),
        })

    # Deduplicate weather coordinates to minimize Open-Meteo payload
    # Use rounded (lat, lon) key to ~0.05 deg (~3 miles) for fast batching
    coord_map: Dict[Tuple[float, float], int] = {}
    unique_coords: List[Tuple[float, float]] = []
    cp_to_unique_idx: List[int] = []
    for lat, lon in all_cp_coords:
        key = (round(lat, 2), round(lon, 2))
        if key not in coord_map:
            coord_map[key] = len(unique_coords)
            unique_coords.append((lat, lon))
        cp_to_unique_idx.append(coord_map[key])

    forecasts = fetch_weather_batch(unique_coords)

    # Evaluate checkpoint weather & risk using ETA-based forecast hour
    for route in route_structs:
        start_i, end_i = route.pop("_cp_slice")
        for local_i, cp in enumerate(route["checkpoints"]):
            u_idx = cp_to_unique_idx[start_i + local_i]
            fc = forecasts[u_idx] if u_idx < len(forecasts) else {}
            eta_hour = min(48, max(0, base_hour_offset + int(round(cp["hours_from_departure"]))))
            w = _weather_at_hour(fc, eta_hour)
            risk = evaluate_checkpoint_risk(w, load_weight_lbs)
            cp["weather"] = {
                "wind_mph": w.wind_mph,
                "rain_in_hr": w.rain_in_hr,
                "snow_in_hr": w.snow_in_hr,
                "forecast_hour": eta_hour,
            }
            cp["risk"] = risk

    ranked_routes = summarize_and_rank_routes(route_structs, sample_interval_miles)

    # Build 0-48h corridor heatmap frames from sampled unique corridor points (~36 max points)
    corridor_stride = max(1, len(unique_coords) // 36)
    corridor_indices = list(range(0, len(unique_coords), corridor_stride))
    heatmap_frames: List[List[Dict[str, object]]] = []
    for hour in range(49):
        frame = []
        for u_idx in corridor_indices:
            lat, lon = unique_coords[u_idx]
            fc = forecasts[u_idx] if u_idx < len(forecasts) else {}
            w = _weather_at_hour(fc, hour)
            risk = evaluate_checkpoint_risk(w, load_weight_lbs)
            frame.append({
                "lat": round(lat, 4),
                "lon": round(lon, 4),
                "score": risk["risk_score"],
                "risk_level": risk["risk_level"],
                "wind_mph": w.wind_mph,
                "rain_in_hr": w.rain_in_hr,
                "snow_in_hr": w.snow_in_hr,
            })
        heatmap_frames.append(frame)

    return {
        "origin": origin,
        "destination": destination,
        "departure_utc": departure_dt.astimezone(timezone.utc).isoformat(),
        "load_weight_lbs": load_weight_lbs,
        "sample_interval_miles": sample_interval_miles,
        "routes": ranked_routes,
        "heatmap_hours": 48,
        "heatmap_frames": heatmap_frames,
    }
