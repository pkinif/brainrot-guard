"""XDG-style paths for brainrot-guard state."""

from __future__ import annotations

import os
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


def _xdg(env_var: str, default_suffix: str) -> Path:
    base = os.environ.get(env_var)
    if base:
        return Path(base)
    return user_home() / default_suffix


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config") / "brainrot-guard"


def config_path() -> Path:
    return config_dir() / "config.toml"


def data_dir() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share") / "brainrot-guard"


def stats_path() -> Path:
    return data_dir() / "stats.db"


def hosts_backup_path() -> Path:
    return data_dir() / "hosts.backup"


def state_dir() -> Path:
    return _xdg("XDG_STATE_HOME", ".local/state") / "brainrot-guard"


def state_path() -> Path:
    return state_dir() / "state.json"


def run_dir() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return Path(runtime)
    return Path.home() / ".local/run"


def pid_path() -> Path:
    return run_dir() / "brainrot-guard.pid"


def ensure_dirs() -> None:
    for d in (config_dir(), data_dir(), state_dir(), run_dir()):
        d.mkdir(parents=True, exist_ok=True)
