"""Typer CLI for brainrot-guard."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from brainrot_guard import daemon, hosts, paths, stats
from brainrot_guard.challenges import Challenge, pick_challenge
from brainrot_guard.client import ApiError, api_request, service_available
from brainrot_guard.config import config_to_dict, default_config, load_config, save_config
from brainrot_guard.elevate import is_admin, privileged_hosts, run_elevated, run_elevated_async
from brainrot_guard.state import State, is_unlocked, read_state, write_state
from brainrot_guard.timer import run_countdown

app = typer.Typer(
    name="brainrot-guard",
    help="Block distraction sites. Unlock with squats.",
    no_args_is_help=True,
)
config_app = typer.Typer(help="Manage configuration.")
stats_app = typer.Typer(help="Exercise statistics.")
hosts_app = typer.Typer(help="Internal hosts management (requires root).", hidden=True)

app.add_typer(config_app, name="config")
app.add_typer(stats_app, name="stats")
app.add_typer(hosts_app, name="hosts")

console = Console()


def _use_service() -> bool:
    return sys.platform == "win32" and service_available()


def _hosts_privileged(action: str) -> None:
    privileged_hosts(action)


def _legacy_start() -> None:
    paths.ensure_dirs()
    stats.init_db()
    state = read_state()
    daemon.cleanup_stale_daemon()
    if daemon.is_daemon_running() and state.active:
        console.print("[yellow]Daemon already running.[/yellow]")
        raise typer.Exit(1)
    try:
        if sys.platform == "win32":
            console.print("[dim]Approving UAC popup…[/dim]")
            run_elevated_async([sys.executable, "-m", "brainrot_guard", "win-bootstrap"])
            if not daemon.wait_for_windows_bootstrap():
                console.print("[red]Start failed. Approve UAC or run: brainrot-guard install[/red]")
                raise typer.Exit(1)
        else:
            _hosts_privileged("apply")
            daemon.start_daemon()
    except subprocess.CalledProcessError:
        console.print("[red]Failed to update hosts file.[/red]")
        raise typer.Exit(1) from None
    from brainrot_guard.commitment import apply_session_start

    cfg = load_config()
    write_state(apply_session_start(State(), cfg))
    stats.log_event("daemon_started")


@app.command("service-run", hidden=True)
def service_run_cmd() -> None:
    """Background service loop (Task Scheduler SYSTEM)."""
    from brainrot_guard.service_win import service_run_loop

    service_run_loop()


@app.command("_install-elevated", hidden=True)
def install_elevated_cmd() -> None:
    from brainrot_guard.service_win import cleanup_hosts_block, install_service

    if cleanup_hosts_block():
        console.print("[dim]Cleared stale hosts block.[/dim]")
    install_service()
    console.print("[green]Service installed and started.[/green]")


@app.command("_clean-hosts-elevated", hidden=True)
def clean_hosts_elevated_cmd() -> None:
    from brainrot_guard.service_win import cleanup_hosts_block

    if cleanup_hosts_block():
        console.print("[green]Hosts block removed.[/green]")
    else:
        console.print("[red]Could not write hosts file.[/red]")
        raise typer.Exit(1)


@app.command("_uninstall-elevated", hidden=True)
def uninstall_elevated_cmd() -> None:
    from brainrot_guard.service_win import uninstall_service

    uninstall_service()
    console.print("[green]Service removed.[/green]")


@app.command("_restart-elevated", hidden=True)
def restart_elevated_cmd() -> None:
    from brainrot_guard.service_win import restart_service

    restart_service()
    console.print("[green]Service restarted.[/green]")


def _wait_for_service_or_exit() -> None:
    from brainrot_guard.service_win import ensure_service_running

    if ensure_service_running():
        console.print("[green]Service running.[/green]")
        return
    console.print(
        "[red]Service failed to start.[/red] Try: [cyan]brainrot-guard install[/cyan]"
    )
    raise typer.Exit(1)


@app.command("fix-hosts")
def fix_hosts() -> None:
    """Remove stale hosts block (one UAC prompt). Use if sites refuse connection after unlock."""
    if sys.platform != "win32":
        console.print("[yellow]fix-hosts is Windows-only.[/yellow]")
        raise typer.Exit(1)
    try:
        if is_admin():
            clean_hosts_elevated_cmd()
        else:
            run_elevated([sys.executable, "-m", "brainrot_guard", "_clean-hosts-elevated"])
    except subprocess.CalledProcessError:
        console.print("[red]fix-hosts failed (admin required).[/red]")
        raise typer.Exit(1) from None


@app.command()
def repair() -> None:
    """Kill duplicate services and restart (Windows)."""
    if sys.platform != "win32":
        console.print("[yellow]repair is Windows-only.[/yellow]")
        raise typer.Exit(1)
    from brainrot_guard.service_win import activate_blocking, ensure_service_running, kill_orphan_services

    kill_orphan_services()
    console.print("[dim]Stopped orphan processes.[/dim]")
    if not ensure_service_running():
        console.print(
            "[red]Service failed to start.[/red] Run: [cyan]python -m brainrot_guard service-run[/cyan]"
        )
        raise typer.Exit(1)
    activate_blocking()
    home = paths.windows_service_home()
    if home:
        console.print(f"[dim]Config/data: {home}[/dim]")
    try:
        status = api_request("GET", "/status")
        if status.get("hosts_block_active") and status.get("chrome_enabled"):
            console.print(
                "[yellow]Stale hosts block detected.[/yellow] "
                "Run once: [cyan]brainrot-guard fix-hosts[/cyan]"
            )
    except Exception:
        pass
    console.print("[green]Repair complete. Reload Chrome extension and click Sync rules now.[/green]")


@app.command()
def restart() -> None:
    """Restart Windows service (one UAC prompt)."""
    if sys.platform != "win32":
        console.print("[yellow]restart is Windows-only.[/yellow]")
        raise typer.Exit(1)
    try:
        if is_admin():
            restart_elevated_cmd()
        else:
            run_elevated([sys.executable, "-m", "brainrot_guard", "_restart-elevated"])
    except subprocess.CalledProcessError:
        console.print("[yellow]Task Scheduler restart skipped.[/yellow]")
    from brainrot_guard.service_win import ensure_service_running, start_local_service

    if not ensure_service_running():
        start_local_service()
    _wait_for_service_or_exit()
    console.print("[dim]Config reloaded (e.g. chrome.enabled).[/dim]")


@app.command()
def install() -> None:
    """Install Windows always-on service (one UAC prompt)."""
    if sys.platform != "win32":
        console.print("[yellow]install is Windows-only. Use start on Linux/macOS.[/yellow]")
        raise typer.Exit(1)
    paths.ensure_dirs()
    stats.init_db()
    try:
        if is_admin():
            install_elevated_cmd()
        else:
            run_elevated([sys.executable, "-m", "brainrot_guard", "_install-elevated"])
    except subprocess.CalledProcessError:
        console.print("[red]Install failed (admin required).[/red]")
        raise typer.Exit(1) from None
    from brainrot_guard.service_win import activate_blocking, ensure_service_running

    if not ensure_service_running():
        console.print("[yellow]Scheduled task slow — starting local service...[/yellow]")
        from brainrot_guard.service_win import start_local_service

        start_local_service()
        if not ensure_service_running():
            console.print("[red]Service not up. Run: brainrot-guard repair[/red]")
            raise typer.Exit(1)
    activate_blocking()
    status = api_request("GET", "/status")
    if status.get("hosts_writable"):
        console.print("[green]Hosts writable — full blocking active.[/green]")
    elif status.get("chrome_enabled"):
        console.print("[green]Chrome mode — extension handles blocking.[/green]")
    console.print(
        "\n[bold]Done.[/bold] Service runs at boot. No more UAC for unlock.\n"
        "Enable Chrome page: [cyan]brainrot-guard config set chrome.enabled true[/cyan]\n"
        "Then load extension from [cyan]extension/[/cyan] in Chrome.\n"
        "If sites refuse connection after unlock: [cyan]brainrot-guard fix-hosts[/cyan] (once).\n"
    )


@app.command()
def uninstall() -> None:
    """Remove service and clean hosts block."""
    if sys.platform != "win32":
        console.print("[yellow]Nothing to uninstall on this platform.[/yellow]")
        raise typer.Exit(1)
    try:
        if is_admin():
            uninstall_elevated_cmd()
        else:
            run_elevated([sys.executable, "-m", "brainrot_guard", "_uninstall-elevated"])
    except subprocess.CalledProcessError:
        console.print("[red]Uninstall failed (admin required).[/red]")
        raise typer.Exit(1) from None
    write_state(State())
    console.print("[green]Uninstalled.[/green]")


@app.command("daemon-run", hidden=True)
def daemon_run_cmd() -> None:
    daemon.daemon_main()


@app.command("win-bootstrap", hidden=True)
def win_bootstrap_cmd() -> None:
    if not is_admin():
        raise typer.Exit(1)
    hosts.apply_block(load_config())
    if not daemon.is_daemon_running():
        daemon.start_daemon()
    os._exit(0)


@app.command()
def start() -> None:
    """Activate blocking (uses service if installed)."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        console.print("[red]Do not run with sudo.[/red]")
        raise typer.Exit(1)
    paths.ensure_dirs()
    stats.init_db()

    if sys.platform == "win32" and not service_available():
        from brainrot_guard.service_win import ensure_service_running

        if not ensure_service_running():
            console.print("[red]Service not running. Run: brainrot-guard repair[/red]")
            raise typer.Exit(1)

    if _use_service():
        try:
            result = api_request("POST", "/session/start")
            console.print("[green]Blocking active[/green] (service).")
            if result.get("stop_locked_until"):
                console.print(f"[dim]Stop locked until {result['stop_locked_until']}[/dim]")
        except ApiError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1) from None
    else:
        _legacy_start()
        console.print("[green]Blocking active.[/green]")

    _print_unlock_hint()


def _print_unlock_hint() -> None:
    console.print(
        "\n[bold]Acces temporaire :[/bold] [cyan]brainrot-guard unlock[/cyan] "
        "ou page Chrome si extension activee.\n"
    )
    console.print(hosts.dns_flush_hint(), style="dim")


@app.command()
def stop() -> None:
    """Stop blocking (refused during stop lock)."""
    if _use_service():
        try:
            api_request("POST", "/session/stop")
            console.print("[green]Stopped.[/green]")
        except ApiError as e:
            console.print(f"[red]{e}[/red]")
            if "Cannot write hosts" in str(e):
                console.print("[dim]Run: brainrot-guard install (needs SYSTEM service)[/dim]")
            raise typer.Exit(1) from None
        return

    daemon.stop_daemon()
    try:
        _hosts_privileged("remove")
    except subprocess.CalledProcessError:
        console.print("[yellow]Could not clean hosts file.[/yellow]")
    write_state(State(active=False, blocked=False, unlock_until=None))
    stats.log_event("daemon_stopped")
    console.print("[green]Stopped.[/green]")


@app.command()
def unlock() -> None:
    """Exercise challenge for temporary access."""
    cfg = load_config()

    if _use_service():
        try:
            data = api_request("POST", "/unlock/begin")
            if not data.get("ok"):
                console.print(f"[red]{data.get('error', 'failed')}[/red]")
                raise typer.Exit(1)
            challenge = Challenge(
                id=data["id"],
                name=data["name"],
                type=data["type"],
                reps=data["reps"],
                duration_seconds=data["duration_seconds"],
            )
            run_countdown(challenge, cfg, console=console)
            answer = typer.prompt("Did you actually do them?", default="no").strip().lower()
            honest = answer in ("y", "yes")
            result = api_request("POST", "/unlock/complete", {"honest": honest})
            if result.get("granted"):
                console.print(f"[green]Unlocked for {result['minutes']} minutes.[/green]")
            else:
                console.print(f"[cyan]{result.get('message', 'Stay blocked.')}[/cyan]")
        except ApiError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1) from None
        return

    state = read_state()
    daemon.cleanup_stale_daemon()
    if not state.active or not daemon.is_daemon_running():
        console.print("[red]Not running. Use: brainrot-guard install[/red] or brainrot-guard start[/red]")
        raise typer.Exit(1)
    if is_unlocked(state):
        console.print("[yellow]Already unlocked.[/yellow]")
        raise typer.Exit(1)

    unlock_index = stats.today_unlock_count()
    stats.log_event("unlock_attempt", unlock_index_today=unlock_index + 1)
    challenge = pick_challenge(cfg, unlock_index)
    run_countdown(challenge, cfg, console=console)
    answer = typer.prompt("Did you actually do them?", default="no").strip().lower()
    if answer not in ("y", "yes"):
        stats.log_event("unlock_declined")
        console.print("[cyan]Respect. Sites stay blocked.[/cyan]")
        raise typer.Exit(0)
    try:
        _hosts_privileged("remove")
    except subprocess.CalledProcessError:
        console.print("[red]Failed to unlock.[/red]")
        raise typer.Exit(1) from None
    until = datetime.now() + timedelta(minutes=cfg.unlock_window_minutes)
    write_state(State(active=True, blocked=False, unlock_until=until.isoformat(timespec="seconds")))
    stats.log_event(
        "unlock_granted",
        challenge_id=challenge.id,
        reps=challenge.reps,
        duration_seconds=challenge.duration_seconds,
        unlock_index_today=unlock_index + 1,
    )
    console.print(f"[green]Unlocked for {cfg.unlock_window_minutes} minutes.[/green]")


@app.command()
def status() -> None:
    """Show current state and today's stats."""
    if _use_service():
        try:
            data = api_request("GET", "/status")
        except ApiError as e:
            console.print(f"[red]{e}[/red]")
            raise typer.Exit(1) from None
        _print_service_status(data)
        return

    state = read_state()
    cfg = load_config()
    summary = stats.today_summary()
    running = daemon.is_daemon_running()
    pid = daemon.read_pid()
    table = Table(title="brainrot-guard status")
    table.add_column("Key", style="cyan")
    table.add_column("Value")
    table.add_row("Mode", "legacy daemon")
    table.add_row("Daemon", "running" if running else "stopped")
    table.add_row("PID", str(pid) if pid and running else "—")
    if is_unlocked(state):
        table.add_row("Block state", f"unlocked until {state.unlock_until}")
    elif state.active and state.blocked:
        table.add_row("Block state", "blocked")
    else:
        table.add_row("Block state", "stopped")
    table.add_row("Hostnames", str(len(hosts.expand_domains(cfg))))
    console.print(table)
    _print_unlock_hint() if state.active and state.blocked else None
    _print_stats_table(summary)


def _print_service_status(data: dict) -> None:
    state = data["state"]
    lock = data["stop_lock"]
    table = Table(title="brainrot-guard status")
    table.add_column("Key", style="cyan")
    table.add_column("Value")
    table.add_row("Mode", "Windows service")
    table.add_row("Active", str(state.get("active")))
    if state.get("unlock_until"):
        table.add_row("Block state", f"unlocked until {state['unlock_until']}")
    elif state.get("blocked"):
        table.add_row("Block state", "blocked")
    else:
        table.add_row("Block state", "not blocking")
    table.add_row("Stop lock", lock.get("message", "—"))
    table.add_row("Hostnames", str(data.get("domains_count", 0)))
    table.add_row("Chrome mode", "on" if data.get("chrome_enabled") else "off")
    if data.get("hosts_block_active") and data.get("chrome_enabled"):
        table.add_row(
            "Hosts stale",
            "Run once (admin): brainrot-guard fix-hosts",
        )
    elif data.get("hosts_writable") is False:
        if data.get("chrome_enabled"):
            table.add_row("Hosts layer", "Off (Chrome extension blocks)")
        else:
            table.add_row("Warning", "Service cannot write hosts - run: brainrot-guard install")
    console.print(table)
    if state.get("blocked") and not state.get("unlock_until"):
        _print_unlock_hint()
    from brainrot_guard.stats import DailySummary

    s = data.get("today", {})
    _print_stats_table(
        DailySummary(
            day=s.get("day", ""),
            unlock_attempts=s.get("unlock_attempts", 0),
            unlocks_granted=s.get("unlocks_granted", 0),
            unlocks_declined=s.get("unlocks_declined", 0),
            total_reps=s.get("total_reps", 0),
            exercises_completed=s.get("exercises_completed", 0),
        )
    )


def _print_stats_table(summary: stats.DailySummary) -> None:
    stats_table = Table(title="Today")
    stats_table.add_column("Metric")
    stats_table.add_column("Count", justify="right")
    stats_table.add_row("Unlock attempts", str(summary.unlock_attempts))
    stats_table.add_row("Exercises completed", str(summary.exercises_completed))
    stats_table.add_row("Unlocks declined", str(summary.unlocks_declined))
    stats_table.add_row("Total reps", str(summary.total_reps))
    console.print(stats_table)


@config_app.command("show")
def config_show() -> None:
    cfg = load_config()
    console.print_json(json.dumps(config_to_dict(cfg), indent=2))


@config_app.command("challenges-reset")
def config_challenges_reset() -> None:
    """Reset exercise pool to defaults (squats, push-ups, kiss your wife)."""
    cfg = load_config()
    cfg.challenge_pool = list(default_config().challenge_pool)
    save_config(cfg)
    console.print("[green]Challenge pool reset.[/green]")
    for ch in cfg.challenge_pool:
        console.print(f"  - {ch.name} ({ch.type})")


@config_app.command("set")
def config_set(key: str, value: str) -> None:
    cfg = load_config()
    section, _, name = key.partition(".")
    if section == "general" and name == "unlock_window_minutes":
        cfg.unlock_window_minutes = int(value)
    elif section == "general" and name == "daemon_poll_seconds":
        cfg.daemon_poll_seconds = int(value)
    elif section == "general" and name == "auto_start_on_boot":
        cfg.auto_start_on_boot = value.lower() in ("true", "1", "yes")
    elif section == "general" and name == "stop_cooldown_hours":
        cfg.stop_cooldown_hours = int(value)
    elif section == "general" and name == "api_port":
        cfg.api_port = int(value)
    elif section == "chrome" and name == "enabled":
        cfg.chrome_enabled = value.lower() in ("true", "1", "yes")
    elif section == "chrome" and name == "block_page_port":
        cfg.block_page_port = int(value)
    elif section == "blocking" and name == "block_ip":
        cfg.block_ip = value
    elif section == "blocking" and name == "include_www_variants":
        cfg.include_www_variants = value.lower() in ("true", "1", "yes")
    elif section == "blocking" and name == "include_companion_domains":
        cfg.include_companion_domains = value.lower() in ("true", "1", "yes")
    elif section == "blocking" and name == "block_ipv6":
        cfg.block_ipv6 = value.lower() in ("true", "1", "yes")
    elif section == "ui" and name == "message_rotate_seconds":
        cfg.message_rotate_seconds = int(value)
    elif section == "ui" and name == "enable_sarcasm":
        cfg.enable_sarcasm = value.lower() in ("true", "1", "yes")
    elif section == "escalation" and name == "fallback_multiplier_per_step":
        cfg.fallback_multiplier_per_step = float(value)
    else:
        console.print(f"[red]Unknown key: {key}[/red]")
        raise typer.Exit(1)
    save_config(cfg)
    console.print(f"[green]Set {key} = {value}[/green]")
    if name == "enabled" and section == "chrome":
        console.print("[dim]Restart service: brainrot-guard restart[/dim]")


@config_app.command("sites")
def config_sites(
    action: str = typer.Argument(..., help="list, add, or remove"),
    domain: str | None = typer.Argument(None, help="Domain for add/remove"),
) -> None:
    cfg = load_config()
    action = action.lower()
    if action == "list":
        for site in cfg.blocked_sites:
            console.print(site)
        return
    if action in ("add", "remove"):
        if not domain:
            console.print("[red]Domain required.[/red]")
            raise typer.Exit(1)
        d = domain.strip().lower()
        if action == "add":
            if d not in cfg.blocked_sites:
                cfg.blocked_sites.append(d)
                save_config(cfg)
            console.print(f"[green]Added {d}[/green]")
        else:
            cfg.blocked_sites = [s for s in cfg.blocked_sites if s != d]
            save_config(cfg)
            console.print(f"[green]Removed {d}[/green]")
        return
    console.print("[red]Action must be list, add, or remove.[/red]")
    raise typer.Exit(1)


@stats_app.command("week")
def stats_week(json_out: bool = typer.Option(False, "--json", help="JSON output")) -> None:
    _stats_report("week", json_out)


@stats_app.command("month")
def stats_month(json_out: bool = typer.Option(False, "--json", help="JSON output")) -> None:
    _stats_report("month", json_out)


def _stats_report(period: str, json_out: bool) -> None:
    rep = stats.report(period)
    if json_out:
        console.print_json(json.dumps(stats.report_to_dict(rep), indent=2))
        return
    title = "Last 7 days" if period == "week" else "Last 30 days"
    table = Table(title=title)
    table.add_column("Day")
    table.add_column("Granted", justify="right")
    table.add_column("Reps", justify="right")
    for d in rep.days:
        table.add_row(d.day, str(d.unlocks_granted), str(d.total_reps))
    console.print(table)


@hosts_app.command("apply")
def hosts_apply(config: Path | None = typer.Option(None, help="Config path")) -> None:
    hosts.apply_block(load_config(config))


@hosts_app.command("remove")
def hosts_remove() -> None:
    hosts.remove_block()


def main() -> None:
    app()


if __name__ == "__main__":
    main()
