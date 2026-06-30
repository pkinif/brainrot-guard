import json
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from brainrot_guard import daemon, state
from brainrot_guard.state import State, unlock_expired, write_state


def test_atomic_state_write(tmp_path: Path) -> None:
    p = tmp_path / "state.json"
    write_state(State(active=True, blocked=True), path=p)
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["active"] is True
    assert data["blocked"] is True


def test_unlock_expired() -> None:
    past = (datetime.now() - timedelta(minutes=1)).isoformat(timespec="seconds")
    s = State(active=True, blocked=False, unlock_until=past)
    assert unlock_expired(s)

    future = (datetime.now() + timedelta(minutes=5)).isoformat(timespec="seconds")
    s2 = State(active=True, blocked=False, unlock_until=future)
    assert not unlock_expired(s2)


def test_pid_read_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pid_file = tmp_path / "brainrot-guard.pid"
    monkeypatch.setattr(daemon.paths, "pid_path", lambda: pid_file)

    daemon.write_pid(4242)
    assert daemon.read_pid() == 4242
    daemon.remove_pid()
    assert daemon.read_pid() is None


def test_reblock_when_expired(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    state_file = tmp_path / "state.json"
    past = (datetime.now() - timedelta(seconds=1)).isoformat(timespec="seconds")
    write_state(State(active=True, blocked=False, unlock_until=past), path=state_file)

    monkeypatch.setattr(daemon, "read_state", lambda: state.read_state(state_file))
    monkeypatch.setattr(daemon, "write_state", lambda s: state.write_state(s, state_file))
    applied: list[str] = []

    def fake_sudo() -> None:
        applied.append("apply")

    monkeypatch.setattr(daemon, "apply_block_privileged", fake_sudo)
    monkeypatch.setattr(daemon.stats_mod, "log_event", lambda *a, **k: None)

    daemon._reblock_if_needed()
    assert applied == ["apply"]
    updated = state.read_state(state_file)
    assert updated.blocked is True
    assert updated.unlock_until is None
