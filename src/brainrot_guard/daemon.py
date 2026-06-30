"""Background daemon: poll state and auto re-block."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from brainrot_guard import paths
from brainrot_guard.config import load_config
from brainrot_guard.state import read_state, unlock_expired, write_state
from brainrot_guard import stats as stats_mod


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def read_pid(path: Path | None = None) -> int | None:
    p = path or paths.pid_path()
    if not p.exists():
        return None
    try:
        return int(p.read_text(encoding="utf-8").strip())
    except ValueError:
        return None


def write_pid(pid: int, path: Path | None = None) -> None:
    p = path or paths.pid_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(pid), encoding="utf-8")


def remove_pid(path: Path | None = None) -> None:
    p = path or paths.pid_path()
    try:
        p.unlink()
    except FileNotFoundError:
        pass


def stop_daemon(wait_seconds: float = 3.0) -> bool:
    pid = read_pid()
    if pid is None:
        return False
    if not pid_alive(pid):
        remove_pid()
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        remove_pid()
        return False
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            remove_pid()
            return True
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    remove_pid()
    return True


def sudo_hosts_apply() -> None:
    subprocess.run(
        ["sudo", sys.executable, "-m", "brainrot_guard", "hosts", "apply"],
        check=True,
    )


def _reblock_if_needed() -> None:
    state = read_state()
    if not state.active:
        return
    if not state.unlock_until:
        return
    if not unlock_expired(state):
        return
    sudo_hosts_apply()
    state.blocked = True
    state.unlock_until = None
    write_state(state)
    stats_mod.log_event("auto_reblock")


def daemon_main() -> None:
    cfg = load_config()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    while True:
        try:
            _reblock_if_needed()
        except subprocess.CalledProcessError:
            pass
        time.sleep(cfg.daemon_poll_seconds)


def start_daemon() -> int:
    """Double-fork daemon on Unix. Returns child PID in parent."""
    if os.name == "nt":
        raise RuntimeError("Daemon mode requires Linux or macOS")

    pid = os.fork()
    if pid > 0:
        write_pid(pid)
        return pid

    os.setsid()
    pid2 = os.fork()
    if pid2 > 0:
        os._exit(0)

    sys.stdin = open(os.devnull)
    sys.stdout = open(os.devnull, "w")
    sys.stderr = open(os.devnull, "w")
    os.chdir("/")
    os.umask(0o022)
    daemon_main()
    return 0


def is_daemon_running() -> bool:
    pid = read_pid()
    if pid is None:
        return False
    if not pid_alive(pid):
        remove_pid()
        return False
    return True
