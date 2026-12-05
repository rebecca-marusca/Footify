"""AI #4 - Coaching: turn measurements + findings into actionable feedback.

Rule-based tips always work offline. If an Anthropic credential is available (and
FOOTIFY_COACH_LLM is not "off"), Claude rewrites the facts into a short, natural coaching
message for the chosen audience; any failure falls back to the rule-based text.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

from .. import config

log = logging.getLogger("footify.coaching")

AUDIENCES = ("athlete", "coach", "patient", "general")

FOCUS = {
    "athlete": "performance and injury prevention",
    "coach": "what to change in training or substitutions",
    "patient": "comfort, safety and when to see a professional",
    "general": "better everyday movement habits",
}


def _tip(title: str, detail: str, priority: int, based_on: str) -> dict[str, Any]:
    return {"title": title, "detail": detail, "priority": priority, "based_on": based_on}


def rule_tips(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    f = ctx.get("features") or {}
    activity = ctx.get("activity", "walking")
    running = activity in ("running", "sprinting")
    tips: list[dict[str, Any]] = []

    for a in ctx.get("anomalies", []):
        feat, code = a.get("feature", ""), a.get("code", "")
        if feat.startswith("asym_load") or code.startswith("ASYMMETRY"):
            side = "left" if (a.get("value") or 0) > 0 else "right"
            tips.append(_tip(f"You favour your {side} leg",
                             f"{a['message']} Add single-leg work for the other side (step-downs, single-leg "
                             "deadlifts, 3x10) and check if one shoe wears faster.", 1, code))
        elif feat.startswith("cop_x"):
            inward = (a.get("value") or 0) > (a.get("baseline_mean") or 0)
            if inward:
                tips.append(_tip("Your feet are rolling inwards",
                                 f"{a['message']} Strengthen the arch (short-foot exercise, calf raises with "
                                 "the big toe pressing down) and review your running technique / shoe support.", 1, code))
            else:
                tips.append(_tip("Your lateral loading has increased",
                                 f"{a['message']} Review your running technique: land under the hips and roll off "
                                 "through the big toe rather than the outside edge.", 1, code))
        elif feat in ("stance_cv", "stride_cv") or code == "IRREGULAR_STEPS":
            tips.append(_tip("Steps are getting irregular",
                             f"{a['message']} Add balance work (single-leg stance on a cushion, 3x30 s) and "
                             "a metronome run to steady your rhythm.", 2, code))
        elif feat == "cadence_spm":
            tips.append(_tip("Cadence changed", f"{a['message']}", 3, code))
        elif feat == "loading_rate":
            tips.append(_tip("Harder impacts than usual",
                             f"{a['message']} Shorter, quicker steps and a softer landing reduce impact.", 2, code))

    fat = ctx.get("fatigue") or {}
    if fat.get("available"):
        idx = fat["index"]
        if idx >= 60:
            tips.append(_tip("High fatigue detected",
                             f"{ctx.get('fatigue_headline', '')} Technique is breaking down - this is when "
                             "injuries happen. Plan a rest, substitution or easier block.", 1, "fatigue"))
        elif idx >= 35:
            tips.append(_tip("Fatigue is building",
                             f"{ctx.get('fatigue_headline', '')} Focus on form cues: tall posture, quick feet.", 2, "fatigue"))
        exp = fat.get("explosiveness_change_pct")
        if exp is not None and exp <= -10:
            tips.append(_tip("Explosiveness dropped",
                             f"Push-off power (quick-start proxy) fell {abs(exp):.0f}% from the first to the second "
                             "half. Add repeated-sprint or plyometric work to build fatigue resistance.", 2, "explosiveness"))

    if running:
        cad = f.get("cadence_spm")
        if isinstance(cad, (int, float)) and 120 <= cad < 160:
            tips.append(_tip("Try a slightly higher cadence",
                             f"Your running cadence is {cad:.0f} steps/min. +5-10% shortens your stride, lowers "
                             "braking forces and impact.", 3, "cadence_spm"))
        heel = f.get("heel_frac")
        if isinstance(heel, (int, float)) and heel > 0.5:
            tips.append(_tip("Heavy heel strike",
                             f"{heel*100:.0f}% of the load lands on the heel. Land closer to under your hips.", 3, "heel_frac"))

    for h in ctx.get("health", []):
        tips.append(_tip(h["title"], f"{h['message']} {h.get('recommendation', '')}", 2, h["code"]))

    if not tips:
        tips.append(_tip("Solid session", "No issues detected - your loading stayed balanced and consistent. "
                                          "Keep the same routine.", 3, "none"))

    seen, unique = set(), []
    for t in sorted(tips, key=lambda t: t["priority"]):
        if t["based_on"] not in seen:
            seen.add(t["based_on"])
            unique.append(t)
    return unique[:6]


def rule_summary(ctx: dict[str, Any], tips: list[dict[str, Any]]) -> str:
    gait = ctx.get("gait") or {}
    mins = sum(gait.get("seconds", {}).values()) / 60 if gait else 0
    head = f"{mins:.0f} min session, mostly {gait.get('dominant', ctx.get('activity', 'moving'))}."
    main = tips[0]
    return f"{head} Top priority: {main['title'].lower()}. {main['detail']}"


def _llm_enabled() -> bool:
    if config.COACH_LLM == "off":
        return False
    if config.COACH_LLM == "on":
        return True
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


async def _llm_message(ctx: dict[str, Any], tips: list[dict[str, Any]], audience: str) -> str | None:
    try:
        import anthropic
    except ImportError:
        return None
    facts = {
        "audience": audience,
        "athlete_name": ctx.get("user_name"),
        "activity": ctx.get("activity"),
        "gait_breakdown": (ctx.get("gait") or {}).get("seconds"),
        "key_metrics": {k: ctx.get("features", {}).get(k) for k in
                        ("cadence_spm", "stance_time_s", "asym_load_pct", "cop_x_mean", "heel_frac")},
        "fatigue": {k: (ctx.get("fatigue") or {}).get(k) for k in ("index", "level", "explosiveness_change_pct")},
        "fatigue_summary": ctx.get("fatigue_headline"),
        "findings": [{k: a.get(k) for k in ("title", "message", "severity")} for a in ctx.get("anomalies", [])][:5],
        "health_findings": [h["title"] for h in ctx.get("health", [])],
        "recommended_actions": [t["title"] + ": " + t["detail"] for t in tips],
    }
    system = (
        "You are the coaching voice of Footify, a smart pressure-sensing insole. You receive measured gait data "
        "and pre-computed findings. Write one short message (max 110 words) for the given audience, focused on "
        f"{FOCUS.get(audience, FOCUS['general'])}. Speak directly to the person (for a coach, about the athlete). "
        "Use only the numbers provided, never invent measurements. Lead with the most important finding, give at "
        "most three concrete actions, and keep a positive, motivating tone. Health-related patterns are screening "
        "hints, not diagnoses: say so and suggest a professional when they appear. Plain text, no markdown headings."
    )
    try:
        client = anthropic.AsyncAnthropic(timeout=30.0, max_retries=1)
        response = await client.beta.messages.create(
            model=config.COACH_MODEL,
            max_tokens=2000,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=system,
            messages=[{"role": "user", "content": json.dumps(facts, default=str)}],
        )
        if response.stop_reason == "refusal":
            return None
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        return text or None
    except anthropic.APIConnectionError:
        log.warning("coaching LLM unreachable, using rule-based text")
    except anthropic.APIStatusError as e:
        log.warning("coaching LLM error %s: %s", e.status_code, e.message)
    except Exception as e:  # never let coaching break a report
        log.warning("coaching LLM failed: %s", e)
    return None


async def coach(ctx: dict[str, Any], audience: str = "athlete", use_llm: bool | None = None) -> dict[str, Any]:
    audience = audience if audience in AUDIENCES else "general"
    tips = rule_tips(ctx)
    message, source = rule_summary(ctx, tips), "rules"
    if (use_llm if use_llm is not None else True) and _llm_enabled():
        text = await _llm_message(ctx, tips, audience)
        if text:
            message, source = text, f"llm:{config.COACH_MODEL}"
    return {"audience": audience, "message": message, "tips": tips, "source": source}
