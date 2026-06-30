"""Stop lock — hard commitment window after session start."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from brainrot_guard.config import Config
from brainrot_guard.state import State


@dataclass
class StopLockStatus:
    locked: bool
    until: datetime | None
    message: str


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def apply_session_start(state: State, cfg: Config, now: datetime | None = None) -> State:
    current = now or datetime.now()
    lock_until = current + timedelta(hours=cfg.stop_cooldown_hours)
    state.active = True
    state.blocked = True
    state.unlock_until = None
    state.session_started_at = current.isoformat(timespec="seconds")
    state.stop_locked_until = lock_until.isoformat(timespec="seconds")
    return state


def stop_lock_status(state: State, now: datetime | None = None) -> StopLockStatus:
    until = _parse_iso(state.stop_locked_until)
    current = now or datetime.now()
    if until is None:
        return StopLockStatus(locked=False, until=None, message="Stop lock inactive")
    if current < until:
        return StopLockStatus(
            locked=True,
            until=until,
            message=f"Stop locked until {until.strftime('%H:%M')}. Use unlock for temporary access.",
        )
    return StopLockStatus(locked=False, until=until, message="Stop lock expired")


def can_stop(state: State, cfg: Config, now: datetime | None = None) -> tuple[bool, str]:
    if cfg.stop_cooldown_hours <= 0:
        return True, ""
    status = stop_lock_status(state, now)
    if status.locked:
        return False, status.message
    return True, ""


def clear_session(state: State) -> State:
    state.active = False
    state.blocked = False
    state.unlock_until = None
    state.session_started_at = None
    state.stop_locked_until = None
    return state
