"""Sentinel-based hosts file blocking."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from brainrot_guard.config import Config
from brainrot_guard import paths

HOSTS_BEGIN = "# BEGIN brainrot-guard (do not edit)"
HOSTS_END = "# END brainrot-guard"


def system_hosts_path() -> Path:
    if sys.platform == "win32":
        root = os.environ.get("SystemRoot", r"C:\Windows")
        return Path(root) / "System32" / "drivers" / "etc" / "hosts"
    return Path("/etc/hosts")


class HostsError(Exception):
    pass


# CDN / alternate hostnames (hosts file has no wildcards — list them explicitly).
COMPANION_DOMAINS: dict[str, list[str]] = {
    "linkedin.com": [
        "static.licdn.com",
        "media.licdn.com",
        "platform.linkedin.com",
        "licdn.com",
        "lnkd.in",
    ],
    "facebook.com": [
        "m.facebook.com",
        "web.facebook.com",
        "fb.com",
        "fbcdn.net",
    ],
    "instagram.com": [
        "cdninstagram.com",
        "static.cdninstagram.com",
    ],
    "youtube.com": [
        "youtu.be",
        "m.youtube.com",
        "googlevideo.com",
        "youtube-nocookie.com",
    ],
    "reddit.com": [
        "old.reddit.com",
        "i.redd.it",
        "v.redd.it",
        "redd.it",
    ],
    "x.com": [
        "mobile.twitter.com",
        "t.co",
        "twimg.com",
    ],
    "twitter.com": [
        "mobile.twitter.com",
        "t.co",
        "twimg.com",
    ],
}


def _add_domain(seen: set[str], result: list[str], domain: str) -> None:
    d = domain.strip().lower()
    if d and d not in seen:
        seen.add(d)
        result.append(d)


def expand_domains(cfg: Config) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for domain in cfg.blocked_sites:
        d = domain.strip().lower()
        if not d:
            continue
        _add_domain(seen, result, d)
        if cfg.include_www_variants and not d.startswith("www."):
            _add_domain(seen, result, f"www.{d}")
        if cfg.include_companion_domains:
            for extra in COMPANION_DOMAINS.get(d, []):
                _add_domain(seen, result, extra)
    return result


def build_block_lines(cfg: Config) -> list[str]:
    lines = [HOSTS_BEGIN]
    for domain in expand_domains(cfg):
        lines.append(f"{cfg.block_ip}\t{domain}")
        if cfg.block_ipv6:
            lines.append(f"{cfg.block_ip_v6}\t{domain}")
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


def read_hosts(hosts_path: Path | None = None) -> str:
    p = hosts_path or system_hosts_path()
    raw = p.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    return raw.decode("utf-8")


def write_hosts(content: str, hosts_path: Path | None = None) -> None:
    p = hosts_path or system_hosts_path()
    p.write_text(content, encoding="utf-8")


def backup_hosts(hosts_path: Path | None = None) -> None:
    p = hosts_path or system_hosts_path()
    backup = paths.hosts_backup_path()
    backup.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() and not backup.exists():
        shutil.copy2(p, backup)


def block_active(hosts_path: Path | None = None) -> bool:
    p = hosts_path or system_hosts_path()
    if not p.exists():
        return False
    try:
        return has_block(read_hosts(p))
    except (OSError, HostsError):
        return False


def apply_block(cfg: Config, hosts_path: Path | None = None) -> None:
    p = hosts_path or system_hosts_path()
    backup_hosts(p)
    content = read_hosts(p)
    new_content = apply_block_content(content, cfg)
    write_hosts(new_content, p)


def remove_block(hosts_path: Path | None = None) -> None:
    p = hosts_path or system_hosts_path()
    content = read_hosts(p)
    new_content = remove_block_content(content)
    write_hosts(new_content, p)


def dns_flush_hint() -> str:
    import platform
    import shutil as sh

    system = platform.system()
    if system == "Windows":
        return (
            "ipconfig /flushdns - disable Chrome Secure DNS at chrome://settings/security "
            "(Use secure DNS: Off)"
        )
    if system == "Darwin":
        return "sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder"
    if sh.which("resolvectl"):
        return "sudo resolvectl flush-caches"
    return "Restart your browser or flush DNS manually if sites still resolve."
