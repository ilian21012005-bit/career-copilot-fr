"""Pure Haversine distance and offer-to-zone location resolution."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any

from career_copilot.geo.cities import lookup_city, normalize_city_label

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in kilometers between two WGS84 points."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, a)))


def distances_to_zones(
    lat: float,
    lon: float,
    zones: Sequence[dict[str, Any]],
) -> dict[str, float]:
    """Return Haversine distances in km from `(lat, lon)` to each configured zone."""
    return {
        str(z["name"]): round(haversine_km(lat, lon, float(z["lat"]), float(z["lon"])), 1)
        for z in zones
    }


def nearest_zone(
    lat: float,
    lon: float,
    zones: Sequence[dict[str, Any]],
) -> tuple[dict[str, Any], float]:
    """Return `(nearest_zone_dict, distance_km)` for a non-empty zone list."""
    if not zones:
        return {"name": "", "lat": lat, "lon": lon, "km": 0.0}, float("inf")
    best = dict(zones[0])
    best_km = haversine_km(lat, lon, float(best["lat"]), float(best["lon"]))
    for candidate in zones[1:]:
        dist = haversine_km(lat, lon, float(candidate["lat"]), float(candidate["lon"]))
        if dist < best_km:
            best, best_km = dict(candidate), dist
    return best, best_km


def locate_coordinates(
    lat: float | None,
    lon: float | None,
    zones: Sequence[dict[str, Any]],
    *,
    default_radius_km: float = 30.0,
    use_zone_radii: bool = True,
) -> dict[str, Any]:
    """Locate coordinates relative to `zones`, returning status `in_zone|out_zone|unknown`."""
    if lat is None or lon is None or not zones:
        return {
            "zone": "",
            "distance_km": None,
            "status": "unknown",
            "distances": {},
            "basins": [],
        }
    lat_f, lon_f = float(lat), float(lon)
    distances = distances_to_zones(lat_f, lon_f, zones)
    zone, distance = nearest_zone(lat_f, lon_f, zones)
    radii = {
        str(z.get("name") or ""): (
            float(z.get("km") or default_radius_km) if use_zone_radii else float(default_radius_km)
        )
        for z in zones
    }
    basins = [
        name for name, km in distances.items() if km <= radii.get(name, float(default_radius_km))
    ]
    if basins:
        best_basin = min(basins, key=lambda name: distances[name])
        return {
            "zone": best_basin,
            "distance_km": distances[best_basin],
            "status": "in_zone",
            "distances": distances,
            "basins": basins,
        }
    return {
        "zone": str(zone["name"]),
        "distance_km": round(distance, 1),
        "status": "out_zone",
        "distances": distances,
        "basins": [],
    }


def resolve_offer_location(
    offer: Any,
    zones: Sequence[dict[str, Any]],
    *,
    default_radius_km: float = 30.0,
    use_zone_radii: bool = True,
    geocoder: Callable[[str, str], tuple[float, float] | None] | None = None,
) -> Any:
    """Populate `latitude`, `longitude`, `zone`, `distance_km`, and `location_status` on `offer`."""
    lat = getattr(offer, "latitude", None)
    lon = getattr(offer, "longitude", None)
    city = str(getattr(offer, "city", "") or "")
    dept = str(getattr(offer, "department", "") or "")
    matched = lookup_city(city, dept) if city else None
    if city:
        clean_city, clean_dept = normalize_city_label(city, dept)
        if hasattr(offer, "city") and clean_city:
            offer.city = clean_city
        if not dept and clean_dept and hasattr(offer, "department"):
            offer.department = clean_dept
    if lat is None or lon is None:
        if geocoder is not None:
            point = geocoder(city, dept)
        else:
            point = (float(matched["lat"]), float(matched["lon"])) if matched else None
        if point:
            lat, lon = point
    offer.latitude = lat
    offer.longitude = lon
    result = locate_coordinates(
        lat,
        lon,
        zones,
        default_radius_km=default_radius_km,
        use_zone_radii=use_zone_radii,
    )
    offer.zone = result["zone"]
    offer.distance_km = result["distance_km"]
    offer.location_status = result["status"]
    return offer
