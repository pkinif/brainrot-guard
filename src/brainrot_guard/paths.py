"""XDG-style paths for brainrot-guard state."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def user_home() -> Path:
    """Config/data home; follows SUDO_USER when invoked via sudo."""
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user and hasattr(os, "geteuid") and os.geteuid() == 0:
        import pwd

        try:
            return Path(pwd.getpwnam(sudo_user).pw_dir)
        except KeyError:
            pass
    return Path.home()


def windows_service_home() -> Path | None:
    """Shared data dir on Windows (CLI + SYSTEM service)."""
    if sys.platform != "win32":
        return None
    explicit = os.environ.get("BRAINROT_GUARD_HOME")
    if explicit:
        return Path(explicit)
    programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    return Path(programdata) / "brainrot-guard"


def _xdg(env_var: str, default_suffix: str) -> Path:
    base = os.environ.get(env_var)
    if base:
        return Path(base)
    return user_home() / default_suffix


def _migrate_legacy_windows_data() -> None:
    """Copy user profile data into ProgramData once (Windows)."""
    root = windows_service_home()
    if root is None:
        return
    legacy = user_home() / ".config" / "brainrot-guard"
    if not legacy.is_dir():
        return
    root.mkdir(parents=True, exist_ok=True)
    for name in ("config.toml",):
        src = legacy / name
        dst = root / name
        if src.is_file() and not dst.exists():
            shutil.copy2(src, dst)
    legacy_state = user_home() / ".local" / "state" / "brainrot-guard" / "state.json"
    if legacy_state.is_file() and not (root / "state.json").exists():
        shutil.copy2(legacy_state, root / "state.json")
    legacy_stats = user_home() / ".local" / "share" / "brainrot-guard" / "stats.db"
    if legacy_stats.is_file() and not (root / "stats.db").exists():
        shutil.copy2(legacy_stats, root / "stats.db")


def _data_root() -> Path:
    root = windows_service_home()
    if root is not None:
        _migrate_legacy_windows_data()
        return root
    return user_home()


def config_dir() -> Path:
    root = windows_service_home()
    if root is not None:
        return root
    return _xdg("XDG_CONFIG_HOME", ".config") / "brainrot-guard"


def config_path() -> Path:
    return config_dir() / "config.toml"


def data_dir() -> Path:
    root = windows_service_home()
    if root is not None:
        return root
    return _xdg("XDG_DATA_HOME", ".local/share") / "brainrot-guard"


def stats_path() -> Path:
    return data_dir() / "stats.db"


def hosts_backup_path() -> Path:
    return data_dir() / "hosts.backup"


def state_dir() -> Path:
    root = windows_service_home()
    if root is not None:
        return root
    return _xdg("XDG_STATE_HOME", ".local/state") / "brainrot-guard"


def state_path() -> Path:
    return state_dir() / "state.json"


def service_pid_path() -> Path:
    return data_dir() / "service.pid"


def run_dir() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return Path(runtime)
    root = windows_service_home()
    if root is not None:
        return root
    return Path.home() / ".local/run"


def pid_path() -> Path:
    return run_dir() / "brainrot-guard.pid"


def ensure_dirs() -> None:
    for d in (config_dir(), data_dir(), state_dir(), run_dir()):
        d.mkdir(parents=True, exist_ok=True)
