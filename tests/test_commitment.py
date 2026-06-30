"""Tests for stop lock commitment."""

from datetime import datetime, timedelta

from brainrot_guard.commitment import apply_session_start, can_stop, stop_lock_status
from brainrot_guard.config import Config
from brainrot_guard.state import State


def test_apply_session_start_sets_lock() -> None:
    cfg = Config(stop_cooldown_hours=2)
    now = datetime(2026, 6, 30, 10, 0, 0)
    state = apply_session_start(State(), cfg, now=now)
    assert state.active is True
    assert state.stop_locked_until == "2026-06-30T12:00:00"


def test_can_stop_denied_while_locked() -> None:
    cfg = Config(stop_cooldown_hours=2)
    now = datetime(2026, 6, 30, 11, 0, 0)
    state = State(
        active=True,
        blocked=True,
        stop_locked_until="2026-06-30T12:00:00",
    )
    ok, msg = can_stop(state, cfg, now=now)
    assert ok is False
    assert "12:00" in msg


def test_can_stop_after_expiry() -> None:
    cfg = Config(stop_cooldown_hours=2)
    now = datetime(2026, 6, 30, 13, 0, 0)
    state = State(
        active=True,
        blocked=True,
        stop_locked_until="2026-06-30T12:00:00",
    )
    ok, _ = can_stop(state, cfg, now=now)
    assert ok is True
    assert stop_lock_status(state, now=now).locked is False
