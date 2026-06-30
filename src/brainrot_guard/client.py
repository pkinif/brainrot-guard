"""HTTP client for brainrot-guard local API."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from brainrot_guard.config import load_config


class ApiError(Exception):
    def __init__(self, message: str, code: int = 0, payload: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.payload = payload or {}


def _base_url() -> str:
    cfg = load_config()
    return f"http://127.0.0.1:{cfg.api_port}"


def service_available() -> bool:
    try:
        api_request("GET", "/status", timeout=0.5)
        return True
    except (ApiError, OSError, urllib.error.URLError):
        return False


def api_request(
    method: str,
    path: str,
    body: dict | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    url = _base_url() + path
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        payload = {}
        try:
            payload = json.loads(e.read().decode("utf-8"))
        except json.JSONDecodeError:
            pass
        raise ApiError(payload.get("error", str(e)), code=e.code, payload=payload) from e
    except urllib.error.URLError as e:
        raise ApiError(f"Service unavailable: {e.reason}", code=0) from e
