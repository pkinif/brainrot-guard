"""Load, merge, and save brainrot-guard configuration."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from brainrot_guard import paths

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


DEFAULT_TOML = """\
# brainrot-guard configuration
# Docs: https://github.com/dopamines-/brainrot-guard#configuration

[general]
unlock_window_minutes = 5
daemon_poll_seconds = 5

[blocking]
blocked_sites = [
  "facebook.com",
  "linkedin.com",
  "x.com",
  "twitter.com",
  "reddit.com",
  "youtube.com",
  "instagram.com",
]
block_ip = "0.0.0.0"
include_www_variants = true

[[challenges.pool]]
id = "squats"
name = "squats"
type = "reps"
base_reps = 15
duration_seconds = 45

[[challenges.pool]]
id = "pushups"
name = "push-ups"
type = "reps"
base_reps = 15
duration_seconds = 40

[[challenges.pool]]
id = "burpees"
name = "burpees"
type = "reps"
base_reps = 10
duration_seconds = 60

[[challenges.pool]]
id = "plank"
name = "plank"
type = "hold"
base_reps = 45
duration_seconds = 45

[escalation]
multipliers = [1.0, 1.67, 2.67, 4.0]
fallback_multiplier_per_step = 1.5

[ui]
message_rotate_seconds = 8
enable_sarcasm = true
"""


@dataclass
class ChallengeTemplate:
    id: str
    name: str
    type: str  # reps | hold
    base_reps: int
    duration_seconds: int


@dataclass
class Config:
    unlock_window_minutes: int = 5
    daemon_poll_seconds: int = 5
    blocked_sites: list[str] = field(default_factory=list)
    block_ip: str = "0.0.0.0"
    include_www_variants: bool = True
    challenge_pool: list[ChallengeTemplate] = field(default_factory=list)
    multipliers: list[float] = field(default_factory=lambda: [1.0, 1.67, 2.67, 4.0])
    fallback_multiplier_per_step: float = 1.5
    message_rotate_seconds: int = 8
    enable_sarcasm: bool = True


def _parse_raw(data: dict[str, Any]) -> Config:
    general = data.get("general", {})
    blocking = data.get("blocking", {})
    challenges = data.get("challenges", {})
    escalation = data.get("escalation", {})
    ui = data.get("ui", {})

    pool: list[ChallengeTemplate] = []
    for item in challenges.get("pool", []):
        pool.append(
            ChallengeTemplate(
                id=item["id"],
                name=item["name"],
                type=item["type"],
                base_reps=int(item["base_reps"]),
                duration_seconds=int(item["duration_seconds"]),
            )
        )

    return Config(
        unlock_window_minutes=int(general.get("unlock_window_minutes", 5)),
        daemon_poll_seconds=int(general.get("daemon_poll_seconds", 5)),
        blocked_sites=list(blocking.get("blocked_sites", [])),
        block_ip=str(blocking.get("block_ip", "0.0.0.0")),
        include_www_variants=bool(blocking.get("include_www_variants", True)),
        challenge_pool=pool,
        multipliers=[float(x) for x in escalation.get("multipliers", [1.0, 1.67, 2.67, 4.0])],
        fallback_multiplier_per_step=float(escalation.get("fallback_multiplier_per_step", 1.5)),
        message_rotate_seconds=int(ui.get("message_rotate_seconds", 8)),
        enable_sarcasm=bool(ui.get("enable_sarcasm", True)),
    )


def load_config(path: Path | None = None) -> Config:
    paths.ensure_dirs()
    cfg_path = path or paths.config_path()
    if not cfg_path.exists():
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(DEFAULT_TOML, encoding="utf-8")
    raw = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    return _parse_raw(raw)


def save_config(cfg: Config, path: Path | None = None) -> None:
    """Write config back to TOML (hand-rolled; ponytail: no tomli-w dep)."""
    cfg_path = path or paths.config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# brainrot-guard configuration",
        "# Docs: https://github.com/dopamines-/brainrot-guard#configuration",
        "",
        "[general]",
        f"unlock_window_minutes = {cfg.unlock_window_minutes}",
        f"daemon_poll_seconds = {cfg.daemon_poll_seconds}",
        "",
        "[blocking]",
        "blocked_sites = [",
    ]
    for site in cfg.blocked_sites:
        lines.append(f'  "{site}",')
    lines.extend(
        [
            "]",
            f'block_ip = "{cfg.block_ip}"',
            f"include_www_variants = {'true' if cfg.include_www_variants else 'false'}",
            "",
        ]
    )
    for ch in cfg.challenge_pool:
        lines.extend(
            [
                "[[challenges.pool]]",
                f'id = "{ch.id}"',
                f'name = "{ch.name}"',
                f'type = "{ch.type}"',
                f"base_reps = {ch.base_reps}",
                f"duration_seconds = {ch.duration_seconds}",
                "",
            ]
        )
    mult = ", ".join(str(m) for m in cfg.multipliers)
    lines.extend(
        [
            "[escalation]",
            f"multipliers = [{mult}]",
            f"fallback_multiplier_per_step = {cfg.fallback_multiplier_per_step}",
            "",
            "[ui]",
            f"message_rotate_seconds = {cfg.message_rotate_seconds}",
            f"enable_sarcasm = {'true' if cfg.enable_sarcasm else 'false'}",
            "",
        ]
    )
    cfg_path.write_text("\n".join(lines), encoding="utf-8")


def config_to_dict(cfg: Config) -> dict[str, Any]:
    return {
        "general": {
            "unlock_window_minutes": cfg.unlock_window_minutes,
            "daemon_poll_seconds": cfg.daemon_poll_seconds,
        },
        "blocking": {
            "blocked_sites": cfg.blocked_sites,
            "block_ip": cfg.block_ip,
            "include_www_variants": cfg.include_www_variants,
        },
        "challenges": {
            "pool": [
                {
                    "id": c.id,
                    "name": c.name,
                    "type": c.type,
                    "base_reps": c.base_reps,
                    "duration_seconds": c.duration_seconds,
                }
                for c in cfg.challenge_pool
            ]
        },
        "escalation": {
            "multipliers": cfg.multipliers,
            "fallback_multiplier_per_step": cfg.fallback_multiplier_per_step,
        },
        "ui": {
            "message_rotate_seconds": cfg.message_rotate_seconds,
            "enable_sarcasm": cfg.enable_sarcasm,
        },
    }
