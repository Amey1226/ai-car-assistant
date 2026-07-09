"""Navigation tool — Google Places (New) for POI search, OSRM for real routing."""
import math

import httpx

from app.can import messages as msg
from app.can.bus import CANFrame, get_bus
from app.config import settings
from app.services import vehicle

_CATEGORY_TO_PLACE_TYPE: dict[str, str] = {
    "gas station":       "gas_station",
    "charging station":  "electric_vehicle_charging_station",
    "restaurant":        "restaurant",
    "coffee":            "cafe",
    "hospital":          "hospital",
    "parking":           "parking",
}

_DEFAULT_LAT = 18.5204
_DEFAULT_LNG = 73.8567
_SEARCH_RADIUS_M = 5000
_MAX_RESULTS = 5

# Cache of recently found places keyed by lowercase name.
# Populated on every nearby search so "navigate to X" can use exact coords.
_place_cache: dict[str, dict] = {}


# ----------------------------------------------------------------- helpers

def _distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(dlng / 2) ** 2)
    return round(R * 2 * math.asin(math.sqrt(a)), 1)


def _current_location() -> tuple[float, float]:
    loc = vehicle.get_state().get("location", {})
    return loc.get("lat", _DEFAULT_LAT), loc.get("lng", _DEFAULT_LNG)


def _fetch_nearby(category: str, lat: float, lng: float) -> list[dict]:
    """Call Google Places API (New) Nearby Search."""
    place_type = _CATEGORY_TO_PLACE_TYPE.get(category, "establishment")
    resp = httpx.post(
        "https://places.googleapis.com/v1/places:searchNearby",
        headers={
            "X-Goog-Api-Key": settings.google_places_api_key,
            "X-Goog-FieldMask": (
                "places.displayName,places.formattedAddress,"
                "places.location,places.rating,places.currentOpeningHours"
            ),
        },
        json={
            "includedTypes": [place_type],
            "maxResultCount": _MAX_RESULTS,
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lng},
                    "radius": float(_SEARCH_RADIUS_M),
                }
            },
        },
        timeout=10,
    )
    resp.raise_for_status()
    results = resp.json().get("places", [])
    places = []
    for r in results:
        loc = r.get("location", {})
        place_lat = loc.get("latitude", lat)
        place_lng = loc.get("longitude", lng)
        places.append({
            "name": r.get("displayName", {}).get("text", "Unknown"),
            "address": r.get("formattedAddress", ""),
            "lat": place_lat,
            "lng": place_lng,
            "rating": r.get("rating"),
            "open_now": r.get("currentOpeningHours", {}).get("openNow"),
            "distance_km": _distance_km(lat, lng, place_lat, place_lng),
        })
    places.sort(key=lambda p: p["distance_km"])
    return places


def _real_route(origin_lat: float, origin_lng: float,
                dest_lat: float, dest_lng: float) -> dict:
    """Get real road distance and ETA from OSRM (free, no key required).

    OSRM uses OpenStreetMap data and returns actual driving routes.
    Coordinates are lon,lat order (GeoJSON convention).
    """
    url = (
        f"http://router.project-osrm.org/route/v1/driving/"
        f"{origin_lng},{origin_lat};{dest_lng},{dest_lat}"
        f"?overview=false"
    )
    resp = httpx.get(url, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError(f"OSRM: {data.get('code')}")
    route = data["routes"][0]
    return {
        "distance_km": round(route["distance"] / 1000, 1),
        "eta_min":     max(1, round(route["duration"] / 60)),
    }


def _lookup_cached_place(destination: str) -> dict | None:
    """Find the best matching cached place for a destination string."""
    dest_lower = destination.lower()
    # Exact match first
    if dest_lower in _place_cache:
        return _place_cache[dest_lower]
    # Partial match — destination contains the cached name or vice versa
    for name, place in _place_cache.items():
        if name in dest_lower or dest_lower in name:
            return place
    return None


# ----------------------------------------------------------------- tool

def navigation(args: dict) -> dict:
    action = args.get("action", "route")
    get_bus().send(CANFrame(msg.NAV_CMD,
                            msg.encode_nav_cmd(action, args.get("destination", ""))))

    # ---- nearby search ----
    if action == "nearby":
        category = (args.get("category") or "restaurant").lower()

        if not settings.google_places_api_key:
            return {"success": False, "message": "Google Places API key not configured."}

        lat, lng = _current_location()
        try:
            places = _fetch_nearby(category, lat, lng)
        except Exception as exc:
            return {"success": False, "message": f"Places API error: {exc}"}

        if not places:
            return {"success": True, "message": f"No {category} found within 5 km."}

        # Cache every returned place so "navigate to X" can use exact coords
        for p in places:
            _place_cache[p["name"].lower()] = p

        summary = "; ".join(
            f"{p['name']} ({p['distance_km']} km)"
            + (f" ★{p['rating']}" if p.get("rating") else "")
            for p in places
        )
        return {
            "success": True,
            "message": f"Found {len(places)} {category}(s) nearby: {summary}",
            "places": places,
            "center": {"lat": lat, "lng": lng},
        }

    # ---- route ----
    destination = args.get("destination", "").strip()
    if not destination:
        return {"success": False, "message": "No destination provided."}

    origin_lat, origin_lng = _current_location()

    # Try to find exact coordinates from the cached nearby results
    cached = _lookup_cached_place(destination)

    if cached:
        dest_lat, dest_lng = cached["lat"], cached["lng"]
        dest_label = cached["name"]
        try:
            route = _real_route(origin_lat, origin_lng, dest_lat, dest_lng)
            return {
                "success": True,
                "message": (
                    f"Route to {dest_label}: {route['distance_km']} km, "
                    f"about {route['eta_min']} min by road."
                ),
                "state": {
                    "destination": dest_label,
                    "distance_km": route["distance_km"],
                    "eta_min": route["eta_min"],
                },
            }
        except Exception:
            pass  # fall through to haversine estimate

    # No cached coords — estimate from haversine + avg city speed (30 km/h)
    straight_km = _distance_km(origin_lat, origin_lng,
                               cached["lat"] if cached else origin_lat,
                               cached["lng"] if cached else origin_lng)
    # Road distance is typically ~1.3× straight-line distance in cities
    road_km = round(straight_km * 1.3, 1) if straight_km > 0 else None
    eta_min = max(1, round(road_km / 30 * 60)) if road_km else None

    if road_km:
        return {
            "success": True,
            "message": (
                f"Route to {destination}: approx {road_km} km, "
                f"about {eta_min} min (estimated)."
            ),
            "state": {"destination": destination, "distance_km": road_km, "eta_min": eta_min},
        }

    return {
        "success": True,
        "message": f"Route set to {destination}. Starting navigation.",
        "state": {"destination": destination},
    }
