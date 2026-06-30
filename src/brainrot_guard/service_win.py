"""Windows autostart service via Scheduled Task (SYSTEM) + service-run loop."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from brainrot_guard import paths
from brainrot_guard.api import ApiServer
from brainrot_guard.block_page import BlockPageServer
from brainrot_guard.config import Config, load_config
from brainrot_guard.service_core import ServiceEngine

TASK_NAME = "BrainrotGuard"


def _service_python() -> str:
    """Python executable for background service (python.exe, not brainrot-guard.exe)."""
    exe = Path(sys.executable).resolve()
    name = exe.name.lower()
    if name in ("brainrot-guard.exe", "brainrot-guard"):
        for candidate in (exe.parent / "python.exe", exe.parent / "pythonw.exe"):
            if candidate.is_file():
                return str(candidate)
    if name == "pythonw.exe":
        py = exe.with_name("python.exe")
        if py.is_file():
            return str(py)
    return str(exe)


def _pythonw() -> str:
    return _service_python()


def _service_home() -> Path:
    home = paths.windows_service_home()
    assert home is not None
    return home


def _service_cmd() -> str:
    home = _service_home()
    py = _service_python()
    return f'cmd /c "set BRAINROT_GUARD_HOME={home} && "{py}" -m brainrot_guard service-run"'


def _service_pids(except_pid: int = -1) -> list[int]:
    """PIDs of brainrot-guard service-run processes (excluding except_pid)."""
    ps = (
        "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" | "
        "Where-Object { "
        "($_.CommandLine -like '*brainrot_guard*service-run*' "
        "-or $_.CommandLine -like '*service_run_loop*') "
        f"-and $_.ProcessId -ne {except_pid} "
        "} | Select-Object -ExpandProperty ProcessId"
    )
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        check=False,
    )
    pids: list[int] = []
    for line in (r.stdout or "").splitlines():
        line = line.strip()
        if line.isdigit():
            pid = int(line)
            if pid != except_pid:
                pids.append(pid)
    return pids


def kill_orphan_services(except_pid: int | None = None) -> None:
    """Stop stray brainrot-guard service-run processes (fixes port 9876 conflicts)."""
    if sys.platform != "win32":
        return
    skip = except_pid if except_pid is not None else -1
    for pid in _service_pids(skip):
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=False)
    pid_file = paths.service_pid_path()
    if pid_file.exists():
        try:
            pid = int(pid_file.read_text(encoding="utf-8").strip())
            if pid != skip:
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=False)
        except (OSError, ValueError):
            pass
        try:
            pid_file.unlink()
        except OSError:
            pass
    time.sleep(1)


def _claim_service_pid() -> None:
    paths.ensure_dirs()
    pid_file = paths.service_pid_path()
    pid_file.write_text(str(os.getpid()), encoding="utf-8")


def is_service_installed() -> bool:
    if sys.platform != "win32":
        return False
    r = subprocess.run(
        ["schtasks", "/Query", "/TN", TASK_NAME],
        capture_output=True,
        text=True,
        check=False,
    )
    return r.returncode == 0


def start_local_service() -> None:
    """Start service-run in user session (fallback when Task Scheduler fails)."""
    if sys.platform != "win32":
        return
    home = _service_home()
    home.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["BRAINROT_GUARD_HOME"] = str(home)
    py = _service_python()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    flags |= getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    subprocess.Popen(
        [py, "-m", "brainrot_guard", "service-run"],
        env=env,
        creationflags=flags,
        close_fds=True,
    )


def wait_for_service(timeout_seconds: float = 15.0) -> bool:
    from brainrot_guard.client import service_available

    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if service_available():
            return True
        time.sleep(0.5)
    return False


def ensure_service_running() -> bool:
    """Ensure API is up — start local service if needed."""
    if wait_for_service(timeout_seconds=1.0):
        return True
    if sys.platform != "win32":
        return False
    start_local_service()
    return wait_for_service(timeout_seconds=15.0)


def activate_blocking() -> None:
    """Start session via API if service is up."""
    from brainrot_guard.client import api_request, service_available

    if not service_available():
        return
    status = api_request("GET", "/status")
    state = status.get("state", {})
    if state.get("active") and state.get("blocked") and not state.get("unlock_until"):
        return
    api_request("POST", "/session/start")


def is_service_running() -> bool:
    try:
        from brainrot_guard.client import service_available

        return service_available()
    except Exception:
        return False


def install_service() -> None:
    if sys.platform != "win32":
        raise RuntimeError("install is Windows-only")
    paths.ensure_dirs()
    kill_orphan_services()
    home = _service_home()
    home.mkdir(parents=True, exist_ok=True)
    cmd = _service_cmd()
    subprocess.run(
        [
            "schtasks",
            "/Create",
            "/F",
            "/TN",
            TASK_NAME,
            "/TR",
            cmd,
            "/SC",
            "ONSTART",
            "/RU",
            "SYSTEM",
            "/RL",
            "HIGHEST",
        ],
        check=True,
    )
    subprocess.run(["schtasks", "/Run", "/TN", TASK_NAME], check=False)
    time.sleep(2)
    if not wait_for_service(timeout_seconds=10.0):
        start_local_service()
        wait_for_service(timeout_seconds=15.0)


def cleanup_hosts_block() -> bool:
    """Remove brainrot-guard entries from hosts (requires admin on Windows)."""
    from brainrot_guard import hosts

    try:
        hosts.remove_block()
        return True
    except OSError:
        return False


def restart_service() -> None:
    if sys.platform != "win32":
        raise RuntimeError("restart is Windows-only")
    kill_orphan_services()
    subprocess.run(["schtasks", "/End", "/TN", TASK_NAME], check=False)
    time.sleep(1)
    subprocess.run(["schtasks", "/Run", "/TN", TASK_NAME], check=False)
    time.sleep(2)


def uninstall_service() -> None:
    if sys.platform != "win32":
        return
    kill_orphan_services()
    subprocess.run(["schtasks", "/End", "/TN", TASK_NAME], check=False)
    subprocess.run(["schtasks", "/Delete", "/F", "/TN", TASK_NAME], check=False)
    from brainrot_guard import hosts

    try:
        hosts.remove_block()
    except OSError:
        pass


def _sync_block_page(
    cfg: Config,
    block: BlockPageServer | None,
    api_port: int,
) -> BlockPageServer | None:
    if not cfg.chrome_enabled:
        if block is not None:
            block.stop()
        return None
    if block is None:
        block = BlockPageServer(port=cfg.block_page_port, api_port=api_port)
        block.start()
    return block


def service_run_loop() -> None:
    """Main entry for background service (Task Scheduler / service-run)."""
    _service_run_loop_inner()


def _service_run_loop_inner() -> None:
    """Main entry for background service (Task Scheduler / service-run)."""
    _claim_service_pid()
    from brainrot_guard.client import service_available

    if service_available():
        return
    paths.ensure_dirs()
    engine = ServiceEngine()
    cfg = load_config()
    engine.boot_auto_start()

    api = ApiServer(engine, port=cfg.api_port)
    api.start()

    block = _sync_block_page(cfg, None, cfg.api_port)
    chrome_enabled = cfg.chrome_enabled

    try:
        while True:
            engine.poll_reblock()
            cfg = load_config()
            if cfg.chrome_enabled != chrome_enabled or (
                cfg.chrome_enabled and block is None
            ):
                chrome_enabled = cfg.chrome_enabled
                block = _sync_block_page(cfg, block, cfg.api_port)
            time.sleep(cfg.daemon_poll_seconds)
    finally:
        api.stop()
        if block:
            block.stop()
