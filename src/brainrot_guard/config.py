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
auto_start_on_boot = true
stop_cooldown_hours = 2
api_port = 9876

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
block_ip = "127.0.0.1"
include_www_variants = true
block_ipv6 = true
block_ip_v6 = "::1"
include_companion_domains = true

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
id = "kiss_wife"
name = "Go kiss your wife"
type = "action"
base_reps = 1
duration_seconds = 30

[escalation]
multipliers = [1.0, 1.67, 2.67, 4.0]
fallback_multiplier_per_step = 1.5

[ui]
message_rotate_seconds = 8
enable_sarcasm = true

[chrome]
enabled = false
block_page_port = 8765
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
    auto_start_on_boot: bool = True
    stop_cooldown_hours: int = 2
    api_port: int = 9876
    blocked_sites: list[str] = field(default_factory=list)
    block_ip: str = "127.0.0.1"
    include_www_variants: bool = True
    block_ipv6: bool = True
    block_ip_v6: str = "::1"
    include_companion_domains: bool = True
    challenge_pool: list[ChallengeTemplate] = field(default_factory=list)
    multipliers: list[float] = field(default_factory=lambda: [1.0, 1.67, 2.67, 4.0])
    fallback_multiplier_per_step: float = 1.5
    message_rotate_seconds: int = 8
    enable_sarcasm: bool = True
    chrome_enabled: bool = False
    block_page_port: int = 8765


def _parse_raw(data: dict[str, Any]) -> Config:
    general = data.get("general", {})
    blocking = data.get("blocking", {})
    challenges = data.get("challenges", {})
    escalation = data.get("escalation", {})
    ui = data.get("ui", {})

    chrome = data.get("chrome", {})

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
        auto_start_on_boot=bool(general.get("auto_start_on_boot", True)),
        stop_cooldown_hours=int(general.get("stop_cooldown_hours", 2)),
        api_port=int(general.get("api_port", 9876)),
        blocked_sites=list(blocking.get("blocked_sites", [])),
        block_ip=str(blocking.get("block_ip", "127.0.0.1")),
        include_www_variants=bool(blocking.get("include_www_variants", True)),
        block_ipv6=bool(blocking.get("block_ipv6", True)),
        block_ip_v6=str(blocking.get("block_ip_v6", "::1")),
        include_companion_domains=bool(blocking.get("include_companion_domains", True)),
        challenge_pool=pool,
        multipliers=[float(x) for x in escalation.get("multipliers", [1.0, 1.67, 2.67, 4.0])],
        fallback_multiplier_per_step=float(escalation.get("fallback_multiplier_per_step", 1.5)),
        message_rotate_seconds=int(ui.get("message_rotate_seconds", 8)),
        enable_sarcasm=bool(ui.get("enable_sarcasm", True)),
        chrome_enabled=bool(chrome.get("enabled", False)),
        block_page_port=int(chrome.get("block_page_port", 8765)),
    )


def default_config() -> Config:
    return _parse_raw(tomllib.loads(DEFAULT_TOML))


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
        f"auto_start_on_boot = {'true' if cfg.auto_start_on_boot else 'false'}",
        f"stop_cooldown_hours = {cfg.stop_cooldown_hours}",
        f"api_port = {cfg.api_port}",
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
            f"block_ipv6 = {'true' if cfg.block_ipv6 else 'false'}",
            f'block_ip_v6 = "{cfg.block_ip_v6}"',
            f"include_companion_domains = {'true' if cfg.include_companion_domains else 'false'}",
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
            "[chrome]",
            f"enabled = {'true' if cfg.chrome_enabled else 'false'}",
            f"block_page_port = {cfg.block_page_port}",
            "",
        ]
    )
    cfg_path.write_text("\n".join(lines), encoding="utf-8")


def config_to_dict(cfg: Config) -> dict[str, Any]:
    return {
        "general": {
            "unlock_window_minutes": cfg.unlock_window_minutes,
            "daemon_poll_seconds": cfg.daemon_poll_seconds,
            "auto_start_on_boot": cfg.auto_start_on_boot,
            "stop_cooldown_hours": cfg.stop_cooldown_hours,
            "api_port": cfg.api_port,
        },
        "blocking": {
            "blocked_sites": cfg.blocked_sites,
            "block_ip": cfg.block_ip,
            "include_www_variants": cfg.include_www_variants,
            "block_ipv6": cfg.block_ipv6,
            "block_ip_v6": cfg.block_ip_v6,
            "include_companion_domains": cfg.include_companion_domains,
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
        "chrome": {
            "enabled": cfg.chrome_enabled,
            "block_page_port": cfg.block_page_port,
        },
    }
