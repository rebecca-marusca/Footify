"""Request bodies (pydantic). Responses are plain dicts documented in docs/API.md and /docs."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Side = Literal["L", "R"]
Role = Literal["athlete", "patient", "general"]
Activity = Literal["walk", "run", "match", "training", "balance", "free"]
Audience = Literal["athlete", "coach", "patient", "general"]


class TeamIn(BaseModel):
    name: str
    sport: Optional[str] = None


class UserIn(BaseModel):
    id: Optional[str] = Field(None, description="Optional client-chosen id (e.g. Firebase uid). Generated if omitted.")
    name: str
    role: Role = "general"
    team_id: Optional[str] = None
    birth_year: Optional[int] = None
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    shoe_size_eu: Optional[float] = None
    dominant_foot: Optional[Side] = None


class UserPatch(BaseModel):
    name: Optional[str] = None
    role: Optional[Role] = None
    team_id: Optional[str] = None
    birth_year: Optional[int] = None
    weight_kg: Optional[float] = None
    height_cm: Optional[float] = None
    shoe_size_eu: Optional[float] = None
    dominant_foot: Optional[Side] = None


class SensorPos(BaseModel):
    name: str
    x: float = Field(..., ge=-1, le=1, description="-1 lateral edge ... +1 medial edge")
    y: float = Field(..., ge=0, le=1, description="0 heel ... 1 toes")
    region: Literal["heel", "midfoot", "forefoot", "toes"]


class Calibration(BaseModel):
    offset: list[float] = Field(..., description="raw value with no load, per sensor")
    gain: list[float] = Field(..., description="multiplier per sensor after offset removal")


class DeviceIn(BaseModel):
    sensor_count: int = Field(..., ge=1, le=64)
    hardware_id: Optional[str] = None
    firmware: Optional[str] = None
    layout: Optional[list[SensorPos]] = None
    calibration: Optional[Calibration] = None


class SessionIn(BaseModel):
    user_id: str
    activity_type: Activity = "free"
    title: Optional[str] = None
    sides: list[Side] = Field(default_factory=lambda: ["L", "R"], description="insoles that will stream")
    sensor_count: Optional[int] = Field(None, description="required if no device is registered for the user")
    layout: Optional[list[SensorPos]] = None
    sample_rate_hz: float = 50
    started_at: Optional[str] = Field(None, description="ISO-8601; defaults to server time")
    notes: Optional[str] = None


class Frame(BaseModel):
    t: int = Field(..., description="ms since session start (app clock at BLE receive)")
    side: Side
    p: list[int] = Field(..., description="raw pressure per sensor, in layout order")


class ChunkIn(BaseModel):
    seq: int = Field(..., ge=0, description="0,1,2... per session; re-sending the same seq is ignored")
    frames: list[Frame]


class EndSessionIn(BaseModel):
    audience: Optional[Audience] = None
    use_llm: Optional[bool] = None


class ClassifyIn(BaseModel):
    sensor_count: int
    layout: Optional[list[SensorPos]] = None
    frames: list[Frame]


class GaitLabelIn(BaseModel):
    session_id: str
    t_start_ms: int
    t_end_ms: int
    label: Literal["idle", "standing", "walking", "running", "sprinting", "jumping"]


class BaselineIn(BaseModel):
    activity: str = "walking"
    session_ids: Optional[list[str]] = None
    last_n: Optional[int] = None
