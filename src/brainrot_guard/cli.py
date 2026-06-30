"""Typer CLI for brainrot-guard."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from brainrot_guard import daemon, hosts, paths, stats
from brainrot_guard.challenges import pick_challenge
from brainrot_guard.config import config_to_dict, load_config, save_config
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


def sudo_hosts(action: str) -> None:
    subprocess.run(
        ["sudo", sys.executable, "-m", "brainrot_guard", "hosts", action],
        check=True,
    )


@app.command()
def start() -> None:
    """Activate blocking and start the daemon."""
    if sys.platform == "win32":
        console.print("[red]brainrot-guard requires Linux or macOS.[/red]")
        raise typer.Exit(1)

    paths.ensure_dirs()
    stats.init_db()
    cfg = load_config()

    if daemon.is_daemon_running():
        console.print("[yellow]Daemon already running.[/yellow]")
        raise typer.Exit(1)

    try:
        sudo_hosts("apply")
    except subprocess.CalledProcessError:
        console.print("[red]Failed to update /etc/hosts (sudo required).[/red]")
        raise typer.Exit(1) from None

    daemon.start_daemon()
    write_state(State(active=True, blocked=True, unlock_until=None))
    stats.log_event("daemon_started")
    console.print("[green]Blocking active.[/green] Daemon started.")
    console.print(f"[dim]DNS hint if sites still load: {hosts.dns_flush_hint()}[/dim]")


@app.command()
def stop() -> None:
    """Deactivate blocking and stop the daemon."""
    daemon.stop_daemon()
    try:
        sudo_hosts("remove")
    except subprocess.CalledProcessError:
        console.print("[yellow]Could not clean /etc/hosts (try: sudo brainrot-guard stop)[/yellow]")
    write_state(State(active=False, blocked=False, unlock_until=None))
    stats.log_event("daemon_stopped")
    console.print("[green]Stopped. Hosts block removed.[/green]")


@app.command()
def unlock() -> None:
    """Request temporary access via exercise challenge."""
    state = read_state()
    if not state.active:
        console.print("[red]Daemon not running. Start with: brainrot-guard start[/red]")
        raise typer.Exit(1)
    if is_unlocked(state):
        console.print("[yellow]Already unlocked for now. Check: brainrot-guard status[/yellow]")
        raise typer.Exit(1)

    cfg = load_config()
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
        sudo_hosts("remove")
    except subprocess.CalledProcessError:
        console.print("[red]Failed to unlock (sudo required).[/red]")
        raise typer.Exit(1) from None

    until = datetime.now() + timedelta(minutes=cfg.unlock_window_minutes)
    write_state(
        State(
            active=True,
            blocked=False,
            unlock_until=until.isoformat(timespec="seconds"),
        )
    )
    stats.log_event(
        "unlock_granted",
        challenge_id=challenge.id,
        reps=challenge.reps,
        duration_seconds=challenge.duration_seconds,
        unlock_index_today=unlock_index + 1,
    )
    console.print(
        f"[green]Unlocked for {cfg.unlock_window_minutes} minutes.[/green] "
        "Use it wisely. Re-block is automatic."
    )


@app.command()
def status() -> None:
    """Show current state and today's stats."""
    state = read_state()
    cfg = load_config()
    summary = stats.today_summary()
    running = daemon.is_daemon_running()
    pid = daemon.read_pid()

    table = Table(title="brainrot-guard status")
    table.add_column("Key", style="cyan")
    table.add_column("Value")
    table.add_row("Daemon", "running" if running else "stopped")
    table.add_row("PID", str(pid) if pid and running else "—")
    if is_unlocked(state):
        table.add_row("Block state", f"temporarily unlocked until {state.unlock_until}")
    elif state.active and state.blocked:
        table.add_row("Block state", "blocked")
    elif state.active:
        table.add_row("Block state", "active (unblocked window)")
    else:
        table.add_row("Block state", "stopped")
    table.add_row("Sites configured", str(len(cfg.blocked_sites)))
    console.print(table)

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
    """Print effective configuration."""
    cfg = load_config()
    console.print_json(json.dumps(config_to_dict(cfg), indent=2))


@config_app.command("set")
def config_set(key: str, value: str) -> None:
    """Set a scalar config value (e.g. general.unlock_window_minutes 10)."""
    cfg = load_config()
    section, _, name = key.partition(".")
    if section == "general" and name == "unlock_window_minutes":
        cfg.unlock_window_minutes = int(value)
    elif section == "general" and name == "daemon_poll_seconds":
        cfg.daemon_poll_seconds = int(value)
    elif section == "blocking" and name == "block_ip":
        cfg.block_ip = value
    elif section == "blocking" and name == "include_www_variants":
        cfg.include_www_variants = value.lower() in ("true", "1", "yes")
    elif section == "ui" and name == "message_rotate_seconds":
        cfg.message_rotate_seconds = int(value)
    elif section == "ui" and name == "enable_sarcasm":
        cfg.enable_sarcasm = value.lower() in ("true", "1", "yes")
    elif section == "escalation" and name == "fallback_multiplier_per_step":
        cfg.fallback_multiplier_per_step = float(value)
    else:
        console.print(f"[red]Unknown or unsupported key: {key}[/red]")
        raise typer.Exit(1)
    save_config(cfg)
    console.print(f"[green]Set {key} = {value}[/green]")


@config_app.command("sites")
def config_sites(
    action: str = typer.Argument(..., help="list, add, or remove"),
    domain: str | None = typer.Argument(None, help="Domain for add/remove"),
) -> None:
    """List, add, or remove blocked sites."""
    cfg = load_config()
    action = action.lower()
    if action == "list":
        for site in cfg.blocked_sites:
            console.print(site)
        return
    if action in ("add", "remove"):
        if not domain:
            console.print("[red]Domain required for add/remove.[/red]")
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
    """Weekly exercise summary."""
    _stats_report("week", json_out)


@stats_app.command("month")
def stats_month(json_out: bool = typer.Option(False, "--json", help="JSON output")) -> None:
    """Monthly exercise summary."""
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
    console.print(
        f"Total: {rep.exercises_completed} exercises, {rep.total_reps} reps, "
        f"{rep.unlocks_granted} unlocks granted."
    )
    if rep.top_challenges:
        console.print("Top challenges: " + ", ".join(f"{c} ({n})" for c, n in rep.top_challenges))


@hosts_app.command("apply")
def hosts_apply(
    config: Path | None = typer.Option(None, help="Config path for privileged apply"),
) -> None:
    """Apply hosts block (root only)."""
    cfg = load_config(config)
    hosts.apply_block(cfg)


@hosts_app.command("remove")
def hosts_remove() -> None:
    """Remove hosts block (root only)."""
    hosts.remove_block()


def main() -> None:
    app()


if __name__ == "__main__":
    main()
