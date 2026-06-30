"""Sentinel-based /etc/hosts blocking."""

from __future__ import annotations

import shutil
from pathlib import Path

from brainrot_guard.config import Config
from brainrot_guard import paths

HOSTS_BEGIN = "# BEGIN brainrot-guard (do not edit)"
HOSTS_END = "# END brainrot-guard"
DEFAULT_HOSTS_PATH = Path("/etc/hosts")


class HostsError(Exception):
    pass


def expand_domains(cfg: Config) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for domain in cfg.blocked_sites:
        d = domain.strip().lower()
        if not d or d in seen:
            continue
        seen.add(d)
        result.append(d)
        if cfg.include_www_variants and not d.startswith("www."):
            www = f"www.{d}"
            if www not in seen:
                seen.add(www)
                result.append(www)
    return result


def build_block_lines(cfg: Config) -> list[str]:
    lines = [HOSTS_BEGIN]
    for domain in expand_domains(cfg):
        lines.append(f"{cfg.block_ip}\t{domain}")
    lines.append(HOSTS_END)
    return lines


def split_hosts(content: str) -> tuple[list[str], list[str] | None, list[str]]:
    """Return (before, block_or_none, after). Detects malformed blocks."""
    lines = content.splitlines()
    begin_idx = None
    end_idx = None
    begin_count = 0
    end_count = 0
    for i, line in enumerate(lines):
        if line.strip() == HOSTS_BEGIN:
            begin_count += 1
            if begin_idx is None:
                begin_idx = i
        if line.strip() == HOSTS_END:
            end_count += 1
            end_idx = i

    if begin_count != end_count:
        raise HostsError(
            "Malformed brainrot-guard block in hosts file "
            f"(BEGIN count={begin_count}, END count={end_count}). "
            "Fix manually or restore from backup."
        )
    if begin_count == 0:
        return lines, None, []

    if begin_idx is None or end_idx is None or end_idx < begin_idx:
        raise HostsError("Malformed brainrot-guard block: END before BEGIN.")

    before = lines[:begin_idx]
    block = lines[begin_idx : end_idx + 1]
    after = lines[end_idx + 1 :]
    return before, block, after


def has_block(content: str) -> bool:
    _, block, _ = split_hosts(content)
    return block is not None


def remove_block_content(content: str) -> str:
    before, block, after = split_hosts(content)
    if block is None:
        return content if content.endswith("\n") else content + "\n"
    merged = before + after
    text = "\n".join(merged)
    if not text.endswith("\n"):
        text += "\n"
    return text


def apply_block_content(content: str, cfg: Config) -> str:
    cleaned = remove_block_content(content)
    block = build_block_lines(cfg)
    base = cleaned.rstrip("\n")
    if base:
        return base + "\n" + "\n".join(block) + "\n"
    return "\n".join(block) + "\n"


def read_hosts(hosts_path: Path = DEFAULT_HOSTS_PATH) -> str:
    return hosts_path.read_text(encoding="utf-8")


def write_hosts(content: str, hosts_path: Path = DEFAULT_HOSTS_PATH) -> None:
    hosts_path.write_text(content, encoding="utf-8")


def backup_hosts(hosts_path: Path = DEFAULT_HOSTS_PATH) -> None:
    backup = paths.hosts_backup_path()
    backup.parent.mkdir(parents=True, exist_ok=True)
    if hosts_path.exists() and not backup.exists():
        shutil.copy2(hosts_path, backup)


def apply_block(cfg: Config, hosts_path: Path = DEFAULT_HOSTS_PATH) -> None:
    backup_hosts(hosts_path)
    content = read_hosts(hosts_path)
    new_content = apply_block_content(content, cfg)
    write_hosts(new_content, hosts_path)


def remove_block(hosts_path: Path = DEFAULT_HOSTS_PATH) -> None:
    content = read_hosts(hosts_path)
    new_content = remove_block_content(content)
    write_hosts(new_content, hosts_path)


def dns_flush_hint() -> str:
    import platform
    import shutil

    system = platform.system()
    if system == "Darwin":
        return "sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder"
    if shutil.which("resolvectl"):
        return "sudo resolvectl flush-caches"
    return "Restart your browser or flush DNS manually if sites still resolve."
