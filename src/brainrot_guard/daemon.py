"""Background daemon: poll state and auto re-block."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from brainrot_guard import paths
from brainrot_guard.config import load_config
from brainrot_guard.elevate import privileged_hosts
from brainrot_guard import hosts
from brainrot_guard.state import read_state, unlock_expired, write_state
from brainrot_guard import stats as stats_mod


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True,
            text=True,
            check=False,
        )
        return str(pid) in result.stdout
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
    if os.name == "nt":
        from brainrot_guard.elevate import run_elevated

        try:
            run_elevated(["taskkill", "/PID", str(pid), "/F"])
        except subprocess.CalledProcessError:
            pass
        time.sleep(0.3)
        remove_pid()
        return not pid_alive(pid)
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


def apply_block_privileged() -> None:
    if os.name == "nt":
        hosts.apply_block(load_config())
    else:
        privileged_hosts("apply")


def _reblock_if_needed() -> None:
    state = read_state()
    if not state.active:
        return
    if not state.unlock_until:
        return
    if not unlock_expired(state):
        return
    apply_block_privileged()
    state.blocked = True
    state.unlock_until = None
    write_state(state)
    stats_mod.log_event("auto_reblock")


def daemon_main() -> None:
    cfg = load_config()
    if os.name != "nt":
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    while True:
        try:
            _reblock_if_needed()
        except (subprocess.CalledProcessError, OSError, hosts.HostsError):
            pass
        time.sleep(cfg.daemon_poll_seconds)


def _daemon_python() -> str:
    if os.name == "nt":
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if pythonw.is_file():
            return str(pythonw)
    return sys.executable


def start_daemon() -> int:
    if os.name == "nt":
        flags = (
            subprocess.CREATE_NO_WINDOW
            | subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
        )
        proc = subprocess.Popen(
            [_daemon_python(), "-m", "brainrot_guard", "daemon-run"],
            creationflags=flags,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        write_pid(proc.pid)
        return proc.pid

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


def cleanup_stale_daemon() -> None:
    """Kill orphan PID or clear stale pid file."""
    pid = read_pid()
    if pid is None:
        return
    if not pid_alive(pid):
        remove_pid()
        return
    state = read_state()
    if not state.active:
        stop_daemon()


def is_daemon_running() -> bool:
    pid = read_pid()
    if pid is None:
        return False
    if not pid_alive(pid):
        remove_pid()
        return False
    return True


def wait_for_windows_bootstrap(timeout: float = 15.0) -> bool:
    """Poll until hosts block + daemon are up after async UAC bootstrap."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            blocked = hosts.has_block(hosts.read_hosts())
        except OSError:
            blocked = False
        if blocked and is_daemon_running():
            return True
        time.sleep(0.5)
    return False
