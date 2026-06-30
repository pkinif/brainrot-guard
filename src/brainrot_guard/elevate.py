"""Elevated hosts writes (sudo on Unix, UAC on Windows)."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys


def is_admin() -> bool:
    if sys.platform == "win32":
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _ps_start(args: list[str], wait: bool) -> int:
    quoted = ",".join(f'"{a.replace(chr(34), chr(92) + chr(34))}"' for a in args[1:])
    wait_flag = "-Wait" if wait else ""
    ps = (
        f'Start-Process -FilePath "{args[0]}" -ArgumentList {quoted} '
        f"-Verb RunAs {wait_flag} -WindowStyle Hidden"
    ).strip()
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False).returncode


def run_elevated(args: list[str]) -> None:
    """Re-run command with admin rights. Blocks until the elevated process exits."""
    if is_admin():
        subprocess.run(args, check=True)
        return
    if sys.platform == "win32":
        code = _ps_start(args, wait=True)
        if code != 0:
            raise subprocess.CalledProcessError(code, args)
        return
    subprocess.run(["sudo", *args], check=True)


def run_elevated_async(args: list[str]) -> None:
    """Start elevated process without blocking the current terminal (Windows UAC)."""
    if is_admin():
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        subprocess.Popen(args, creationflags=flags)
        return
    if sys.platform == "win32":
        code = _ps_start(args, wait=False)
        if code != 0:
            raise subprocess.CalledProcessError(code, args)
        return
    subprocess.Popen(["sudo", *args])


def privileged_hosts(action: str) -> None:
    run_elevated([sys.executable, "-m", "brainrot_guard", "hosts", action])
