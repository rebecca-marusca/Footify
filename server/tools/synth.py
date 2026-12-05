"""Synthetic insole data: physically plausible pressure frames for walking, running,
standing and jumping, with controllable asymmetry, medial/lateral shift and fatigue.

Used by tools/simulator.py (demo) and tests/. Not used by the server itself.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterator

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.ai.layout import default_layout  # noqa: E402


@dataclass
class Profile:
    activity: str = "walk"        # walk | run | sprint | stand | jump
    cadence: float = 110.0        # steps per minute
    duty: float = 0.62            # stance fraction of the stride
    load: float = 1800.0          # peak raw ADC per sensor at full load
    asym: float = 0.0             # +0.1 = left foot 10% heavier
    medial: float = 0.0           # + shifts load to the inside of the foot
    push_off: float = 1.0         # forefoot push-off strength
    heel: float = 1.0             # heel strike strength
    irregularity: float = 0.01    # random stride-time jitter (fraction)


WALK = Profile()
RUN = Profile("run", cadence=168, duty=0.36, load=2600, heel=0.8, push_off=1.2)
SPRINT = Profile("sprint", cadence=195, duty=0.27, load=3000, heel=0.3, push_off=1.4)
STAND = Profile("stand", cadence=0, duty=1.0, load=900)
JUMP = Profile("jump", cadence=50, duty=0.45, load=3000)


def fatigued(p: Profile, amount: float) -> Profile:
    """amount 0..1 - typical fatigue drift (longer contact, lower cadence, inward roll, weaker push-off)."""
    return replace(p, cadence=p.cadence * (1 - 0.07 * amount), duty=min(0.9, p.duty * (1 + 0.12 * amount)),
                   medial=p.medial + 0.25 * amount, push_off=p.push_off * (1 - 0.35 * amount),
                   asym=p.asym + 0.10 * amount, irregularity=p.irregularity + 0.04 * amount,
                   heel=p.heel * (1 + 0.3 * amount))


class Generator:
    def __init__(self, sensor_count: int = 4, fs: float = 50.0, seed: int = 0, sides: tuple[str, ...] = ("L", "R")):
        self.layout = default_layout(sensor_count)
        self.k = sensor_count
        self.fs = fs
        self.sides = sides
        self.rng = np.random.default_rng(seed)
        self.t = 0.0                       # seconds since session start
        self.phase = {"L": 0.0, "R": 0.5}  # position in the stride cycle

    def _foot(self, phi: float, p: Profile, side: str) -> np.ndarray:
        """Pressure for one foot at stride phase phi (0..1, stance first)."""
        side_gain = 1 + (p.asym / 2 if side == "L" else -p.asym / 2)
        if p.activity == "stand":
            sway = 0.08 * math.sin(2 * math.pi * 0.3 * self.t + (0 if side == "L" else 1))
            out = []
            for s in self.layout:
                w = (1 + (p.medial + sway) * s["x"]) * (1.2 if s["region"] == "heel" else 0.8)
                out.append(p.load * 0.5 * side_gain * max(w, 0.05))
            return np.array(out)
        if phi >= p.duty:
            return np.zeros(self.k)
        u = phi / p.duty                    # 0..1 within stance
        out = []
        for s in self.layout:
            if p.activity == "jump":
                c, width = 0.5, 0.35
            else:
                c = 0.12 + 0.72 * s["y"]   # heel early, toes late (roll-over)
                width = 0.22
            g = math.exp(-((u - c) / width) ** 2)
            region_gain = {"heel": p.heel, "midfoot": 0.45, "forefoot": p.push_off, "toes": 0.7 * p.push_off}[s["region"]]
            ml = max(0.05, 1 + p.medial * s["x"] * 1.6)
            out.append(p.load * g * region_gain * ml * side_gain)
        return np.array(out)

    def frames(self, profile: Profile, seconds: float, t_ms_offset: int = 0) -> list[dict]:
        out = []
        dt = 1.0 / self.fs
        n = int(seconds * self.fs)
        stride_s = 120.0 / profile.cadence if profile.cadence > 0 else 1.0
        for _ in range(n):
            for side in self.sides:
                if profile.activity == "jump":
                    phi = self.phase["L"]  # both feet together
                else:
                    phi = self.phase[side]
                p = self._foot(phi, profile, side)
                p = p + self.rng.normal(0, 12, self.k) + 15
                out.append({"t": int(round(self.t * 1000)) + t_ms_offset, "side": side,
                            "p": np.clip(p, 0, 4095).astype(int).tolist()})
            jitter = 1 + self.rng.normal(0, profile.irregularity)
            for side in self.phase:
                self.phase[side] = (self.phase[side] + dt / (stride_s * jitter)) % 1.0
            self.t += dt
        return out


def session_frames(segments: list[tuple[Profile, float]], sensor_count: int = 4, fs: float = 50.0,
                   seed: int = 0, chunk_s: float = 2.0, sides: tuple[str, ...] = ("L", "R")) -> Iterator[list[dict]]:
    """Yield chunks (lists of frames) for a sequence of (profile, seconds) segments."""
    gen = Generator(sensor_count, fs, seed, sides)
    buf: list[dict] = []
    per_chunk = int(chunk_s * fs) * len(sides)
    for profile, seconds in segments:
        remaining = seconds
        while remaining > 1e-9:
            step = min(1.0, remaining)
            buf.extend(gen.frames(profile, step))
            remaining -= step
            while len(buf) >= per_chunk:
                yield buf[:per_chunk]
                buf = buf[per_chunk:]
    if buf:
        yield buf


def match_segments(minutes: float, base: Profile = RUN, fatigue_max: float = 1.0) -> list[tuple[Profile, float]]:
    """A football-like session: running blocks with growing fatigue, occasional sprints and jumps."""
    segs: list[tuple[Profile, float]] = []
    total = minutes * 60
    t = 0.0
    while t < total:
        amount = fatigue_max * (t / total) ** 1.5
        segs.append((fatigued(base, amount), 40.0))
        if int(t / 40) % 3 == 2:
            segs.append((fatigued(SPRINT, amount), 10.0))
        t += 40 + (10 if int(t / 40) % 3 == 2 else 0)
    return segs
