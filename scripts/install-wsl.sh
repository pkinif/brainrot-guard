#!/usr/bin/env bash
# Install brainrot-guard on Linux/macOS/WSL.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

find_python() {
  for cmd in python3.12 python3.11 python3.10 python3; do
    if command -v "$cmd" >/dev/null 2>&1 && "$cmd" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      echo "$cmd"
      return 0
    fi
  done
  return 1
}

bootstrap_with_uv() {
  if ! command -v uv >/dev/null 2>&1; then
    echo "Python 3.10+ not found. Installing uv (no sudo needed)..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="${HOME}/.local/bin:${PATH}"
  fi
  uv python install 3.12
  rm -rf .venv
  uv venv --python 3.12 .venv
  # shellcheck disable=SC1091
  source .venv/bin/activate
  uv pip install -e ".[dev]"
}

PY="$(find_python)" || PY=""

if [ -n "$PY" ]; then
  echo "Using: $PY ($("$PY" --version))"
  if [ -d .venv ]; then
    venv_ok="$(.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null && echo yes || echo no)"
    if [ "$venv_ok" = "no" ]; then
      echo "Removing old .venv (Python too old)..."
      rm -rf .venv
    fi
  fi
  if [ ! -d .venv ]; then
    "$PY" -m venv .venv
  fi
  # shellcheck disable=SC1091
  source .venv/bin/activate
  python -m pip install -U pip setuptools wheel
  python -m pip install -e ".[dev]"
else
  bootstrap_with_uv
fi

echo ""
echo "Installed. Activate:"
echo "  source .venv/bin/activate"
echo ""
echo "Run (no sudo on the command — it will ask when needed):"
echo "  brainrot-guard config show"
echo "  brainrot-guard start"
echo "  brainrot-guard unlock"
echo "  python -m pytest -q"
echo ""
echo "Fallback if command not found:"
echo "  .venv/bin/brainrot-guard start"
echo "  python -m brainrot_guard start"
