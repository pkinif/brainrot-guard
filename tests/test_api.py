"""Tests for local API."""

import json
from http.client import HTTPConnection

import pytest

from brainrot_guard.api import ApiServer
from brainrot_guard.service_core import ServiceEngine


@pytest.fixture
def api_server(tmp_path, monkeypatch):
    monkeypatch.setattr("brainrot_guard.paths.state_path", lambda: tmp_path / "state.json")
    monkeypatch.setattr("brainrot_guard.paths.stats_path", lambda: tmp_path / "stats.db")
    monkeypatch.setattr("brainrot_guard.service_core.load_config", lambda: __import__(
        "brainrot_guard.config", fromlist=["Config"]
    ).Config(stop_cooldown_hours=2))
    engine = ServiceEngine()
    server = ApiServer(engine, port=19876)
    server.start()
    yield "127.0.0.1", 19876
    server.stop()


def _get(host_port, path):
    host, port = host_port
    conn = HTTPConnection(host, port, timeout=2)
    conn.request("GET", path)
    resp = conn.getresponse()
    body = json.loads(resp.read().decode())
    conn.close()
    return resp.status, body


def _post(host_port, path, payload=None):
    host, port = host_port
    conn = HTTPConnection(host, port, timeout=2)
    data = json.dumps(payload or {}).encode()
    conn.request("POST", path, body=data, headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    body = json.loads(resp.read().decode())
    conn.close()
    return resp.status, body


def test_status(api_server, monkeypatch):
    monkeypatch.setattr(
        "brainrot_guard.hosts.apply_block",
        lambda cfg: None,
    )
    code, body = _get(api_server, "/status")
    assert code == 200
    assert "state" in body


def test_stop_denied_when_locked(api_server, monkeypatch):
    monkeypatch.setattr("brainrot_guard.hosts.apply_block", lambda cfg: None)
    monkeypatch.setattr("brainrot_guard.hosts.remove_block", lambda: None)
    _post(api_server, "/session/start")
    code, body = _post(api_server, "/session/stop")
    assert code == 403
    assert body["ok"] is False


def test_unlock_granted_with_chrome_when_hosts_fails(api_server, monkeypatch):
    from brainrot_guard.commitment import apply_session_start
    from brainrot_guard.config import Config, load_config
    from brainrot_guard.state import State, write_state

    cfg = Config(stop_cooldown_hours=2, chrome_enabled=True)
    cfg.challenge_pool = load_config().challenge_pool
    monkeypatch.setattr("brainrot_guard.service_core.load_config", lambda: cfg)
    monkeypatch.setattr(
        "brainrot_guard.hosts.remove_block",
        lambda: (_ for _ in ()).throw(OSError("Permission denied")),
    )
    write_state(apply_session_start(State(), cfg))
    code, begin = _post(api_server, "/unlock/begin")
    assert code == 200 and begin.get("ok")
    code, body = _post(api_server, "/unlock/complete", {"honest": True})
    assert code == 200
    assert body.get("granted") is True
