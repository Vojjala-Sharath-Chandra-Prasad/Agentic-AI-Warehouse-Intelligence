"""Planning coordinates are city references, never surveyed facility coordinates."""

from data_generation.providers.indian_location_provider import IndianLocationProvider

CENTRES = {city: (lat, lon) for city, _, lat, lon in IndianLocationProvider.LOCATIONS}


def match_city_coords(value: str | None) -> tuple[float, float] | None:
    if not value:
        return None
    low = value.lower()
    for city, coords in CENTRES.items():
        if city.lower() in low:
            return coords
    return None
