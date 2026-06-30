"""Core service logic shared by API and service-run loop."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

from brainrot_guard import hosts, stats
from brainrot_guard.challenges import Challenge, challenge_prompt, pick_challenge
from brainrot_guard.commitment import apply_session_start, can_stop, clear_session, stop_lock_status
from brainrot_guard.config import Config, load_config
from brainrot_guard.state import State, is_unlocked, read_state, unlock_expired, write_state


@dataclass
class PendingUnlock:
    challenge: Challenge
    unlock_index_today: int


class ServiceEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: PendingUnlock | None = None

    @staticmethod
    def _hosts_writable() -> bool:
        import os

        try:
            fd = os.open(hosts.system_hosts_path(), os.O_RDWR)
            os.close(fd)
            return True
        except OSError:
            return False

    @staticmethod
    def _use_hosts_blocking(cfg: Config) -> bool:
        """Hosts layer: always without Chrome; with Chrome only if we can write hosts."""
        if not cfg.chrome_enabled:
            return True
        return ServiceEngine._hosts_writable()

    def _try_remove_stale_hosts(self, cfg: Config) -> None:
        """Clear leftover hosts block when Chrome handles blocking (no re-apply)."""
        if not cfg.chrome_enabled:
            return
        try:
            hosts.remove_block()
        except OSError:
            pass

    def _apply_hosts_block(self, cfg: Config) -> None:
        if self._use_hosts_blocking(cfg):
            hosts.apply_block(cfg)
        else:
            self._try_remove_stale_hosts(cfg)

    def _remove_hosts_block(self, cfg: Config) -> None:
        if self._use_hosts_blocking(cfg):
            hosts.remove_block()
        else:
            self._try_remove_stale_hosts(cfg)

    def reload_config(self) -> Config:
        return load_config()

    def get_state(self) -> State:
        return read_state()

    def status_payload(self) -> dict[str, Any]:
        cfg = self.reload_config()
        state = self.get_state()
        lock = stop_lock_status(state)
        summary = stats.today_summary()
        return {
            "state": asdict(state),
            "stop_lock": {
                "locked": lock.locked,
                "until": lock.until.isoformat(timespec="seconds") if lock.until else None,
                "message": lock.message,
            },
            "domains_count": len(hosts.expand_domains(cfg)),
            "chrome_enabled": cfg.chrome_enabled,
            "api_port": cfg.api_port,
            "block_page_port": cfg.block_page_port,
            "hosts_writable": self._hosts_writable(),
            "hosts_block_active": hosts.block_active(),
            "today": asdict(summary),
        }

    def domains_list(self) -> list[str]:
        return hosts.expand_domains(self.reload_config())

    def session_start(self) -> dict[str, Any]:
        with self._lock:
            cfg = self.reload_config()
            state = read_state()
            if state.active and state.blocked and not is_unlocked(state):
                return {"ok": True, "message": "Already blocking"}
            try:
                self._apply_hosts_block(cfg)
            except OSError:
                if not cfg.chrome_enabled:
                    return {"ok": False, "error": "Cannot write hosts file", "code": 500}
            state = apply_session_start(state, cfg)
            write_state(state)
            stats.log_event("daemon_started")
            return {"ok": True, "stop_locked_until": state.stop_locked_until}

    def session_stop(self) -> dict[str, Any]:
        with self._lock:
            cfg = self.reload_config()
            state = read_state()
            allowed, msg = can_stop(state, cfg)
            if not allowed:
                stats.log_event("stop_denied")
                return {"ok": False, "error": msg, "code": 403}
            try:
                self._remove_hosts_block(cfg)
            except OSError as e:
                return {"ok": False, "error": f"Cannot write hosts file: {e}", "code": 500}
            state = clear_session(state)
            write_state(state)
            self._pending = None
            stats.log_event("daemon_stopped")
            return {"ok": True}

    def unlock_begin(self) -> dict[str, Any]:
        with self._lock:
            state = read_state()
            if not state.active:
                return {"ok": False, "error": "Not active", "code": 400}
            if is_unlocked(state):
                return {
                    "ok": True,
                    "already_unlocked": True,
                    "unlock_until": state.unlock_until,
                    "prompt": "",
                    "duration_seconds": 0,
                }
            cfg = self.reload_config()
            unlock_index = stats.today_unlock_count()
            stats.log_event("unlock_attempt", unlock_index_today=unlock_index + 1)
            challenge = pick_challenge(cfg, unlock_index)
            self._pending = PendingUnlock(challenge=challenge, unlock_index_today=unlock_index + 1)
            return {
                "ok": True,
                "id": challenge.id,
                "name": challenge.name,
                "type": challenge.type,
                "reps": challenge.reps,
                "duration_seconds": challenge.duration_seconds,
                "prompt": challenge_prompt(challenge),
            }

    def unlock_active(self) -> dict[str, Any]:
        with self._lock:
            if not self._pending:
                return {"ok": True, "active": False}
            ch = self._pending.challenge
            return {
                "ok": True,
                "active": True,
                "id": ch.id,
                "reps": ch.reps,
                "duration_seconds": ch.duration_seconds,
                "prompt": challenge_prompt(ch),
            }

    def unlock_complete(self, honest: bool) -> dict[str, Any]:
        with self._lock:
            if not self._pending:
                return {"ok": False, "error": "No unlock in progress", "code": 400}
            pending = self._pending
            self._pending = None
            if not honest:
                stats.log_event("unlock_declined")
                return {"ok": True, "granted": False, "message": "Respect. Sites stay blocked."}
            cfg = self.reload_config()
            try:
                self._remove_hosts_block(cfg)
            except OSError as e:
                if self._use_hosts_blocking(cfg):
                    return {"ok": False, "error": f"Cannot write hosts file: {e}", "code": 500}
            hosts_stale = cfg.chrome_enabled and hosts.block_active()
            until = datetime.now() + timedelta(minutes=cfg.unlock_window_minutes)
            state = read_state()
            state.blocked = False
            state.unlock_until = until.isoformat(timespec="seconds")
            write_state(state)
            stats.log_event(
                "unlock_granted",
                challenge_id=pending.challenge.id,
                reps=pending.challenge.reps,
                duration_seconds=pending.challenge.duration_seconds,
                unlock_index_today=pending.unlock_index_today,
            )
            result: dict[str, Any] = {
                "ok": True,
                "granted": True,
                "unlock_until": state.unlock_until,
                "minutes": cfg.unlock_window_minutes,
            }
            if hosts_stale:
                result["hosts_stale"] = True
                result["fix_hosts"] = "Run once (admin): brainrot-guard fix-hosts"
            return result

    def poll_reblock(self) -> None:
        with self._lock:
            state = read_state()
            if not state.active or not state.unlock_until:
                return
            if not unlock_expired(state):
                return
            cfg = self.reload_config()
            try:
                self._apply_hosts_block(cfg)
            except OSError:
                if self._use_hosts_blocking(cfg):
                    return
            state.blocked = True
            state.unlock_until = None
            write_state(state)
            stats.log_event("auto_reblock")

    def boot_auto_start(self) -> None:
        cfg = self.reload_config()
        if not cfg.auto_start_on_boot:
            return
        state = read_state()
        if state.active:
            return
        with self._lock:
            try:
                self._apply_hosts_block(cfg)
            except OSError:
                if self._use_hosts_blocking(cfg):
                    return
            state = apply_session_start(state, cfg)
            write_state(state)
            stats.log_event("daemon_started")
