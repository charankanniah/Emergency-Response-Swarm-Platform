import logging
import math
from typing import Any
import httpx

logger = logging.getLogger("swarmcore.external")

_WEATHER_CACHE: dict[tuple[float, float], dict[str, Any]] = {}
_GEO_CACHE: dict[str, dict[str, Any]] = {}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 3)


def point_to_segment_km(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    """Approximate minimum distance in km from point (px=lat, py=lon) to segment AB."""
    # Scale longitude by cos(lat) for local Euclidean projection
    scale_lon = math.cos(math.radians(px))
    kx = 111.32
    ky = 111.32 * max(0.1, scale_lon)
    pxm, pym = px * kx, py * ky
    axm, aym = ax * kx, ay * ky
    bxm, bym = bx * kx, by * ky
    dx, dy = bxm - axm, bym - aym
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0:
        return math.hypot(pxm - axm, pym - aym)
    t = max(0.0, min(1.0, ((pxm - axm) * dx + (pym - aym) * dy) / seg_len_sq))
    projx = axm + t * dx
    projy = aym + t * dy
    return math.hypot(pxm - projx, pym - projy)


def compute_hazard_score(rain_mm: float, wind_gusts_kmh: float, weather_code: int) -> tuple[int, str, str]:
    """Compute hazard score 0-100, alert severity, and weather summary from meteorological telemetry."""
    rain_pts = min(40.0, max(0.0, rain_mm) * 2.5)
    gust_pts = min(35.0, max(0.0, wind_gusts_kmh - 15.0) * 0.65)
    if weather_code >= 95:
        code_pts = 30.0
        cond = "Thunderstorm / squall"
    elif weather_code >= 80:
        code_pts = 20.0
        cond = "Heavy rain showers"
    elif weather_code >= 61:
        code_pts = 14.0
        cond = "Steady rainfall"
    elif weather_code >= 51:
        code_pts = 8.0
        cond = "Light drizzle"
    elif weather_code >= 45:
        code_pts = 6.0
        cond = "Fog / low visibility"
    else:
        code_pts = 2.0
        cond = "Clear / overcast"

    score = int(round(min(100.0, max(0.0, rain_pts + gust_pts + code_pts))))
    if score >= 75:
        severity = "CRITICAL"
    elif score >= 55:
        severity = "HIGH"
    elif score >= 30:
        severity = "MEDIUM"
    else:
        severity = "LOW"

    summary = f"{cond}, rain {rain_mm:.1f} mm/h, gusts {wind_gusts_kmh:.0f} km/h (WMO {weather_code})"
    return score, severity, summary


def fetch_open_meteo(lat: float, lon: float) -> dict[str, Any]:
    """Fetch current weather from Open-Meteo with last-good cache fallback."""
    cache_key = (round(lat, 2), round(lon, 2))
    try:
        resp = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "precipitation,rain,wind_speed_10m,wind_gusts_10m,weather_code",
                "timezone": "UTC",
            },
            timeout=4.5,
        )
        resp.raise_for_status()
        cur = resp.json().get("current", {})
        result = {
            "rain_mm": float(cur.get("rain") if cur.get("rain") is not None else cur.get("precipitation", 0.0) or 0.0),
            "wind_speed_kmh": float(cur.get("wind_speed_10m", 0.0) or 0.0),
            "wind_gusts_kmh": float(cur.get("wind_gusts_10m", 0.0) or 0.0),
            "weather_code": int(cur.get("weather_code", 0) or 0),
            "source": "open-meteo",
        }
        _WEATHER_CACHE[cache_key] = result
        return result
    except Exception as exc:
        logger.warning("Open-Meteo fetch failed (%s); using cached/fallback weather.", exc)
        if cache_key in _WEATHER_CACHE:
            cached = dict(_WEATHER_CACHE[cache_key])
            cached["source"] = "cache"
            return cached
        return {
            "rain_mm": 3.5,
            "wind_speed_kmh": 18.0,
            "wind_gusts_kmh": 28.0,
            "weather_code": 61,
            "source": "fallback",
        }


def _build_synthetic_route(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    offset_factor: float = 0.0,
    label: str = "Direct Corridor",
) -> dict[str, Any]:
    """Generate a deterministic multi-point GeoJSON route using haversine geometry."""
    dlat = dest_lat - origin_lat
    dlon = dest_lon - origin_lon
    # Perpendicular vector for bypass curvature
    perp_lat = -dlon * offset_factor
    perp_lon = dlat * offset_factor

    pts = [
        [round(origin_lon, 5), round(origin_lat, 5)],
        [round(origin_lon + 0.33 * dlon + perp_lon * 0.85, 5), round(origin_lat + 0.33 * dlat + perp_lat * 0.85, 5)],
        [round(origin_lon + 0.67 * dlon + perp_lon * 0.85, 5), round(origin_lat + 0.67 * dlat + perp_lat * 0.85, 5)],
        [round(dest_lon, 5), round(dest_lat, 5)],
    ]
    dist = 0.0
    for i in range(len(pts) - 1):
        dist += haversine_km(pts[i][1], pts[i][0], pts[i + 1][1], pts[i + 1][0])
    dist = max(0.3, round(dist, 2))
    dur = round((dist / 36.0) * 60.0, 1)
    return {
        "label": label,
        "distance_km": dist,
        "duration_minutes": dur,
        "geojson": {"type": "LineString", "coordinates": pts},
        "source": "haversine-fallback",
    }


def fetch_osrm_routes(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float) -> list[dict[str, Any]]:
    """Query OSRM public demo server for candidate routes, falling back/supplementing with haversine routes."""
    candidates: list[dict[str, Any]] = []
    try:
        url = (
            f"https://router.project-osrm.org/route/v1/driving/"
            f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
        )
        resp = httpx.get(
            url,
            params={"overview": "full", "geometries": "geojson", "alternatives": "true"},
            timeout=5.0,
        )
        resp.raise_for_status()
        data = resp.json()
        for idx, route in enumerate(data.get("routes", [])[:3]):
            dist_km = round(float(route.get("distance", 1000.0)) / 1000.0, 2)
            dur_min = round(float(route.get("duration", 120.0)) / 60.0, 1)
            candidates.append({
                "label": "OSRM Primary Route" if idx == 0 else f"OSRM Alternative {idx}",
                "distance_km": max(0.2, dist_km),
                "duration_minutes": max(1.0, dur_min),
                "geojson": route["geometry"],
                "source": "osrm",
            })
    except Exception as exc:
        logger.warning("OSRM routing failed (%s); using haversine fallback.", exc)

    if not candidates:
        candidates.append(_build_synthetic_route(origin_lat, origin_lon, dest_lat, dest_lon, 0.0, "Direct Haversine Corridor"))
    if len(candidates) < 2:
        candidates.append(_build_synthetic_route(origin_lat, origin_lon, dest_lat, dest_lon, 0.35, "Western Bypass Corridor"))
    if len(candidates) < 3:
        candidates.append(_build_synthetic_route(origin_lat, origin_lon, dest_lat, dest_lon, -0.35, "Eastern Perimeter Corridor"))
    return candidates


def geocode_nominatim(query: str) -> dict[str, Any] | None:
    """Optional Nominatim geocoder with caching and required User-Agent."""
    key = query.strip().lower()
    if not key:
        return None
    if key in _GEO_CACHE:
        return _GEO_CACHE[key]
    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 1},
            headers={"User-Agent": "ReliefGrid-SwarmCore/1.0 (disaster-logistics-platform)"},
            timeout=4.0,
        )
        resp.raise_for_status()
        items = resp.json()
        if not items:
            return None
        res = {"lat": float(items[0]["lat"]), "lon": float(items[0]["lon"]), "display_name": items[0].get("display_name", query)}
        _GEO_CACHE[key] = res
        return res
    except Exception as exc:
        logger.warning("Nominatim geocode failed (%s).", exc)
        return None
