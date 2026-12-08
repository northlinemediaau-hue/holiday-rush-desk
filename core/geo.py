"""Coordinates as the data writes them: one quoted text field, "40.264070, -76.795410"."""
from __future__ import annotations


def parse_coordinates(text):
    """Return (latitude, longitude) as floats, or raise ValueError."""
    parts = [p.strip() for p in str(text or "").split(",")]
    if len(parts) != 2:
        raise ValueError("coordinates must look like '40.26, -76.79': %r" % (text,))
    lat, lon = float(parts[0]), float(parts[1])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("coordinates out of range: %r" % (text,))
    return lat, lon
