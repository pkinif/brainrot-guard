"""End-to-end integration tests for API + chrome unlock flow."""

import json
from http.client import HTTPConnection
from pathlib import Path

import pytest

from brainrot_guard.api import ApiServer
from brainrot_guard.commitment import apply_session_start
from brainrot_guard.config import Config, load_config
from brainrot_guard.service_core import ServiceEngine
from brainrot_guard.state import State, read_state, write_state


@pytest.fixture
def live_api(tmp_path, monkeypatch):
    monkeypatch.setattr("brainrot_guard.paths.config_path", lambda: tmp_path / "config.toml")
    monkeypatch.setattr("brainrot_guard.paths.state_path", lambda: tmp_path / "state.json")
    monkeypatch.setattr("brainrot_guard.paths.stats_path", lambda: tmp_path / "stats.db")
    monkeypatch.setattr("brainrot_guard.paths.data_dir", lambda: tmp_path)
    monkeypatch.setattr("brainrot_guard.paths.state_dir", lambda: tmp_path)
    monkeypatch.setattr("brainrot_guard.paths.config_dir", lambda: tmp_path)

    cfg = load_config()
    cfg.chrome_enabled = True
    from brainrot_guard.config import default_config, save_config

    default = default_config()
    cfg.challenge_pool = default.challenge_pool
    save_config(cfg)

    engine = ServiceEngine()
    server = ApiServer(engine, port=19877)
    server.start()
    yield "127.0.0.1", 19877, tmp_path
    server.stop()


def default_pool():
    from brainrot_guard.config import default_config

    return default_config().challenge_pool


def _post(host_port, path, payload=None):
    host, port, _ = host_port
    conn = HTTPConnection(host, port, timeout=3)
    data = json.dumps(payload or {}).encode()
    conn.request("POST", path, body=data, headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    body = json.loads(resp.read().decode())
    conn.close()
    return resp.status, body


def _get(host_port, path):
    host, port, _ = host_port
    conn = HTTPConnection(host, port, timeout=3)
    conn.request("GET", path)
    resp = conn.getresponse()
    body = json.loads(resp.read().decode())
    conn.close()
    return resp.status, body


def test_session_start_chrome_without_hosts(live_api, monkeypatch):
    monkeypatch.setattr(
        "brainrot_guard.hosts.apply_block",
        lambda cfg: (_ for _ in ()).throw(OSError("denied")),
    )
    code, body = _post(live_api, "/session/start")
    assert code == 200
    assert body["ok"] is True
    _, status = _get(live_api, "/status")
    assert status["state"]["active"] is True
    assert status["state"]["blocked"] is True
    assert status["chrome_enabled"] is True


def test_chrome_mode_skips_hosts_when_not_writable(live_api, monkeypatch):
    monkeypatch.setattr("brainrot_guard.service_core.ServiceEngine._hosts_writable", lambda: False)
    applied = {"count": 0}

    def fake_apply(cfg):
        applied["count"] += 1

    monkeypatch.setattr("brainrot_guard.hosts.apply_block", fake_apply)
    code, body = _post(live_api, "/session/start")
    assert code == 200
    assert applied["count"] == 0


def test_full_unlock_flow_chrome_without_hosts(live_api, monkeypatch):
    monkeypatch.setattr(
        "brainrot_guard.hosts.apply_block",
        lambda cfg: (_ for _ in ()).throw(OSError("denied")),
    )
    monkeypatch.setattr(
        "brainrot_guard.hosts.remove_block",
        lambda: (_ for _ in ()).throw(OSError("denied")),
    )
    _post(live_api, "/session/start")
    code, begin = _post(live_api, "/unlock/begin")
    assert code == 200 and begin["ok"]
    code, done = _post(live_api, "/unlock/complete", {"honest": True})
    assert code == 200
    assert done.get("granted") is True
    _, status = _get(live_api, "/status")
    assert status["state"]["unlock_until"] is not None


def test_unlock_begin_already_unlocked(live_api, monkeypatch):
    monkeypatch.setattr("brainrot_guard.service_core.ServiceEngine._hosts_writable", lambda: False)
    _post(live_api, "/session/start")
    _post(live_api, "/unlock/begin")
    _post(live_api, "/unlock/complete", {"honest": True})
    code, body = _post(live_api, "/unlock/begin")
    assert code == 200
    assert body.get("already_unlocked") is True


def test_chrome_mode_clears_stale_hosts_on_start(live_api, monkeypatch):
    removed = {"count": 0}

    def fake_remove():
        removed["count"] += 1

    monkeypatch.setattr("brainrot_guard.service_core.ServiceEngine._hosts_writable", lambda: False)
    monkeypatch.setattr("brainrot_guard.hosts.remove_block", fake_remove)
    monkeypatch.setattr("brainrot_guard.hosts.apply_block", lambda cfg: None)
    _post(live_api, "/session/start")
    assert removed["count"] >= 1


def test_extension_files_use_builtin_page():
    root = Path(__file__).resolve().parents[1] / "extension"
    bg = (root / "background.js").read_text(encoding="utf-8")
    assert "8765" not in bg
    assert "getURL" in bg
    assert (root / "blocked.html").is_file()
    assert (root / "blocked.js").is_file()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] >= "0.2.1"


def test_should_block_logic():
    """Mirror extension shouldBlock() in Python."""
    status = {
        "chrome_enabled": True,
        "state": {"active": True, "blocked": True, "unlock_until": None},
    }

    def should_block(s):
        state = s.get("state", {})
        if not s.get("chrome_enabled"):
            return False
        if state.get("unlock_until"):
            from datetime import datetime

            if datetime.fromisoformat(state["unlock_until"]) > datetime.now():
                return False
        return state.get("active") and state.get("blocked") is not False

    assert should_block(status) is True
    status["state"]["unlock_until"] = "2099-01-01T12:00:00"
    assert should_block(status) is False
