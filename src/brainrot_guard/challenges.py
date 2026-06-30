"""Exercise challenges and daily escalation."""

from __future__ import annotations

import random
from dataclasses import dataclass

from brainrot_guard.config import ChallengeTemplate, Config


@dataclass
class Challenge:
    id: str
    name: str
    type: str  # reps | hold
    reps: int
    duration_seconds: int


def multiplier_for_index(cfg: Config, unlock_index: int) -> float:
    """unlock_index is 1-based (next unlock number today)."""
    if unlock_index <= 0:
        unlock_index = 1
    mults = cfg.multipliers
    if unlock_index <= len(mults):
        return mults[unlock_index - 1]
    extra = unlock_index - len(mults)
    m = mults[-1] if mults else 1.0
    for _ in range(extra):
        m *= cfg.fallback_multiplier_per_step
    return m


def scale_reps(base_reps: int, multiplier: float) -> int:
    return max(1, round(base_reps * multiplier))


def pick_challenge(cfg: Config, unlock_index_today: int) -> Challenge:
    if not cfg.challenge_pool:
        raise ValueError("No challenges configured")
    template: ChallengeTemplate = random.choice(cfg.challenge_pool)
    mult = multiplier_for_index(cfg, unlock_index_today + 1)
    if template.type == "action":
        reps = 1
        duration = template.duration_seconds
    elif template.type == "hold":
        reps = scale_reps(template.base_reps, mult)
        duration = template.duration_seconds
    else:
        reps = scale_reps(template.base_reps, mult)
        duration = template.duration_seconds
    return Challenge(
        id=template.id,
        name=template.name,
        type=template.type,
        reps=reps,
        duration_seconds=duration,
    )


def challenge_prompt(ch: Challenge) -> str:
    if ch.type == "action":
        return f"{ch.name}. Timer starts now."
    if ch.type == "hold":
        return f"Hold a plank for {ch.reps} seconds. Timer starts now."
    return f"Do {ch.reps} {ch.name}. Timer starts now."
