"""Atomic JSON runtime state."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from brainrot_guard import paths


@dataclass
class State:
    active: bool = False
    blocked: bool = False
    unlock_until: str | None = None
    session_started_at: str | None = None
    stop_locked_until: str | None = None


def _default_state() -> State:
    return State()


def read_state(path: Path | None = None) -> State:
    p = path or paths.state_path()
    if not p.exists():
        return _default_state()
    data: dict[str, Any] = json.loads(p.read_text(encoding="utf-8"))
    return State(
        active=bool(data.get("active", False)),
        blocked=bool(data.get("blocked", False)),
        unlock_until=data.get("unlock_until"),
        session_started_at=data.get("session_started_at"),
        stop_locked_until=data.get("stop_locked_until"),
    )


def write_state(state: State, path: Path | None = None) -> None:
    p = path or paths.state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(state), indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".state-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def is_unlocked(state: State) -> bool:
    if not state.unlock_until:
        return False
    try:
        until = datetime.fromisoformat(state.unlock_until)
    except ValueError:
        return False
    return datetime.now() < until


def unlock_expired(state: State, now: datetime | None = None) -> bool:
    if not state.unlock_until:
        return False
    current = now or datetime.now()
    try:
        until = datetime.fromisoformat(state.unlock_until)
    except ValueError:
        return True
    if until.tzinfo:
        current = current.astimezone(until.tzinfo)
    return current >= until
