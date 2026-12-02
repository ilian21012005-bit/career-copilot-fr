"""Offline French city lookup and pure Haversine distance utilities."""

from __future__ import annotations

from career_copilot.geo.cities import lookup_city, search_cities
from career_copilot.geo.distance import (
    distances_to_zones,
    haversine_km,
    locate_coordinates,
    nearest_zone,
    resolve_offer_location,
)

__all__ = [
    "distances_to_zones",
    "haversine_km",
    "locate_coordinates",
    "lookup_city",
    "nearest_zone",
    "resolve_offer_location",
    "search_cities",
]
