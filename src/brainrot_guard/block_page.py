"""HTTP block page + unlock flow in browser."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BLOCKED_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>brainrot-guard</title>
<style>
  body { font-family: system-ui, sans-serif; background: #0d1117; color: #c9d1d9;
         max-width: 520px; margin: 4rem auto; padding: 2rem; text-align: center; }
  h1 { color: #58a6ff; font-size: 1.5rem; }
  p { line-height: 1.5; color: #8b949e; }
  button { background: #238636; color: #fff; border: none; padding: 0.75rem 1.5rem;
           font-size: 1rem; border-radius: 6px; cursor: pointer; margin-top: 1rem; }
  button:disabled { background: #21262d; color: #484f58; cursor: not-allowed; }
  #timer { font-size: 2.5rem; font-weight: bold; margin: 1rem 0; color: #f0f6fc; }
  #challenge { font-size: 1.2rem; margin: 1rem 0; }
  .hidden { display: none; }
  #honesty { margin-top: 1.5rem; }
  .btn-no { background: #21262d; margin-left: 0.5rem; }
</style>
</head>
<body>
  <h1>brainrot-guard</h1>
  <p id="site-msg">Your compile finished. You're still here.</p>
  <div id="idle">
    <p>Want access? Do the reps first.</p>
    <button id="start-btn">Do the reps</button>
  </div>
  <div id="active" class="hidden">
    <div id="challenge"></div>
    <div id="timer">--:--</div>
  </div>
  <div id="honesty" class="hidden">
    <p>Did you actually do them?</p>
    <button id="yes-btn">Yes</button>
    <button id="no-btn" class="btn-no">No</button>
  </div>
  <p id="result" class="hidden"></p>
  <button id="retry-btn" class="hidden btn-no">Try again</button>
<script>
const API = "http://127.0.0.1:__API_PORT__";
const params = new URLSearchParams(location.search);
const site = params.get("site") || "this site";
document.getElementById("site-msg").textContent =
  site + " is blocked. Idle energy? Use your body.";

function resetUi() {
  clearInterval(timerId);
  timerId = null;
  document.getElementById("idle").classList.remove("hidden");
  document.getElementById("active").classList.add("hidden");
  document.getElementById("honesty").classList.add("hidden");
  document.getElementById("result").classList.add("hidden");
  document.getElementById("retry-btn").classList.add("hidden");
  document.getElementById("result").textContent = "";
}

document.getElementById("retry-btn").onclick = resetUi;

let remaining = 0;
let timerId = null;

async function api(path, body) {
  const r = await fetch(API + path, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: body ? JSON.stringify(body) : "{}",
  });
  const data = await r.json();
  if (!r.ok || data.ok === false) {
    return { ok: false, error: data.error || "Request failed" };
  }
  return data;
}

document.getElementById("start-btn").onclick = async () => {
  const data = await api("/unlock/begin");
  if (!data.ok) { alert(data.error || "Cannot start unlock"); return; }
  document.getElementById("idle").classList.add("hidden");
  document.getElementById("active").classList.remove("hidden");
  document.getElementById("challenge").textContent = data.prompt;
  remaining = data.duration_seconds;
  tick();
  timerId = setInterval(tick, 250);
};

function tick() {
  const m = Math.floor(remaining / 60).toString().padStart(2, "0");
  const s = (remaining % 60).toString().padStart(2, "0");
  document.getElementById("timer").textContent = m + ":" + s;
  if (remaining <= 0) {
    clearInterval(timerId);
    document.getElementById("active").classList.add("hidden");
    document.getElementById("honesty").classList.remove("hidden");
    return;
  }
  remaining -= 0.25;
}

async function finish(honest) {
  const data = await api("/unlock/complete", { honest });
  document.getElementById("honesty").classList.add("hidden");
  const el = document.getElementById("result");
  el.classList.remove("hidden");
  if (!data.ok) {
    el.textContent = data.error || "Unlock failed.";
    document.getElementById("retry-btn").classList.remove("hidden");
    return;
  }
  if (data.granted) {
    el.textContent = "Unlocked for " + data.minutes + " min. Go. Re-block is automatic.";
    window.dispatchEvent(new Event("brainrot-unlocked"));
    setTimeout(() => { if (site) location.href = "https://" + site; }, 800);
  } else {
    el.textContent = data.message || "Respect. Sites stay blocked.";
    document.getElementById("retry-btn").classList.remove("hidden");
  }
}

document.getElementById("yes-btn").onclick = () => finish(true);
document.getElementById("no-btn").onclick = () => finish(false);
</script>
</body>
</html>
"""


class BlockPageServer:
    def __init__(self, port: int = 8765, api_port: int = 9876) -> None:
        self.port = port
        self.api_port = api_port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        html = BLOCKED_HTML.replace("__API_PORT__", str(self.api_port))
        port = self.port

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path in ("/blocked", "/"):
                    body = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

        self._httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd = None
