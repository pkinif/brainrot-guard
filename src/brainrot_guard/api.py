"""Localhost HTTP API for brainrot-guard service."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING
from urllib.parse import urlparse

if TYPE_CHECKING:
    from brainrot_guard.service_core import ServiceEngine


class ApiServer:
    def __init__(self, engine: ServiceEngine, host: str = "127.0.0.1", port: int = 9876) -> None:
        self.engine = engine
        self.host = host
        self.port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        handler = _make_handler(self.engine)
        try:
            self._httpd = ThreadingHTTPServer((self.host, self.port), handler)
        except OSError as e:
            raise RuntimeError(f"API port {self.port} in use: {e}") from e
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd = None


def _make_handler(engine: ServiceEngine) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", 0))
            if length == 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/status":
                self._json(200, engine.status_payload())
            elif path == "/domains":
                self._json(200, {"domains": engine.domains_list()})
            elif path == "/unlock/active":
                self._json(200, engine.unlock_active())
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                data = self._read_json()
                if path == "/session/start":
                    result = engine.session_start()
                elif path == "/session/stop":
                    result = engine.session_stop()
                elif path == "/unlock/begin":
                    result = engine.unlock_begin()
                elif path == "/unlock/complete":
                    result = engine.unlock_complete(bool(data.get("honest", False)))
                else:
                    self._json(404, {"error": "not found"})
                    return
                code = result.get("code", 200 if result.get("ok") else 400)
                self._json(int(code) if isinstance(code, int) else 400, result)
            except Exception as e:
                self._json(500, {"ok": False, "error": str(e), "code": 500})

    return Handler
