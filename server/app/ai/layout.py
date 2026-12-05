"""Sensor layouts on the insole.

Coordinate frame (identical for left and right foot, so features are side-agnostic):
  x in [-1, 1]  : -1 = lateral edge (little-toe side), +1 = medial edge (big-toe side)
  y in [0, 1]   :  0 = back of the heel, 1 = tip of the toes
region            : heel | midfoot | forefoot | toes

The app can register a custom layout per insole (PUT /api/v1/users/{id}/devices/{side});
otherwise the default for the sensor count is used.
"""
from __future__ import annotations

from typing import Any

REGIONS = ("heel", "midfoot", "forefoot", "toes")


def _s(name: str, x: float, y: float, region: str) -> dict[str, Any]:
    return {"name": name, "x": x, "y": y, "region": region}


DEFAULT_LAYOUTS: dict[int, list[dict[str, Any]]] = {
    1: [_s("center", 0.0, 0.5, "midfoot")],
    2: [_s("heel", 0.0, 0.1, "heel"), _s("forefoot", 0.0, 0.72, "forefoot")],
    3: [_s("heel", 0.0, 0.1, "heel"),
        _s("met1", 0.55, 0.72, "forefoot"),
        _s("met5", -0.55, 0.68, "forefoot")],
    4: [_s("heel", 0.0, 0.1, "heel"),
        _s("midfoot_lat", -0.6, 0.45, "midfoot"),
        _s("met1", 0.55, 0.72, "forefoot"),
        _s("met5", -0.55, 0.68, "forefoot")],
    6: [_s("heel_med", 0.3, 0.08, "heel"),
        _s("heel_lat", -0.3, 0.08, "heel"),
        _s("midfoot_lat", -0.6, 0.45, "midfoot"),
        _s("met1", 0.55, 0.72, "forefoot"),
        _s("met5", -0.55, 0.68, "forefoot"),
        _s("hallux", 0.55, 0.95, "toes")],
    8: [_s("heel_med", 0.3, 0.08, "heel"),
        _s("heel_lat", -0.3, 0.08, "heel"),
        _s("midfoot_med", 0.45, 0.45, "midfoot"),
        _s("midfoot_lat", -0.6, 0.45, "midfoot"),
        _s("met1", 0.55, 0.72, "forefoot"),
        _s("met3", 0.0, 0.74, "forefoot"),
        _s("met5", -0.55, 0.68, "forefoot"),
        _s("hallux", 0.55, 0.95, "toes")],
}


def default_layout(sensor_count: int) -> list[dict[str, Any]]:
    if sensor_count in DEFAULT_LAYOUTS:
        return [dict(s) for s in DEFAULT_LAYOUTS[sensor_count]]
    # Generic: two columns (lateral / medial) walking from heel to toes.
    out = []
    for i in range(sensor_count):
        y = (i // 2 + 0.5) / max(1, (sensor_count + 1) // 2)
        x = 0.5 if i % 2 else -0.5
        region = "heel" if y < 0.25 else "midfoot" if y < 0.55 else "forefoot" if y < 0.85 else "toes"
        out.append(_s(f"s{i}", x, round(y, 3), region))
    return out


def validate_layout(layout: list[dict[str, Any]], sensor_count: int) -> list[dict[str, Any]]:
    if len(layout) != sensor_count:
        raise ValueError(f"layout has {len(layout)} sensors, expected {sensor_count}")
    out = []
    for i, s in enumerate(layout):
        region = s.get("region", "midfoot")
        if region not in REGIONS:
            raise ValueError(f"sensor {i}: region must be one of {REGIONS}")
        out.append(_s(str(s.get("name", f"s{i}")), float(s["x"]), float(s["y"]), region))
    return out
