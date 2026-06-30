"""Tests for pythonw resolution from CLI entry points."""

import sys
from pathlib import Path

from brainrot_guard import service_win


def test_pythonw_from_venv_scripts(monkeypatch, tmp_path):
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    fake_cli = scripts / "brainrot-guard.exe"
    fake_cli.write_text("", encoding="utf-8")
    python = scripts / "python.exe"
    python.write_text("", encoding="utf-8")
    monkeypatch.setattr(sys, "executable", str(fake_cli))
    assert service_win._service_python() == str(python)
