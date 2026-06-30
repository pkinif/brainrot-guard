"""Rich terminal countdown for unlock ritual."""

from __future__ import annotations

import time

from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TextColumn, TimeRemainingColumn
from rich.text import Text

from brainrot_guard.challenges import Challenge, challenge_prompt
from brainrot_guard.config import Config

MESSAGES = [
    "Your PR can wait. Your glutes can't.",
    "Compile time is leg day.",
    "The algorithm believes in you. Barely.",
    "Scroll later. Squat now.",
    "This is cheaper than a gym membership.",
    "Your future self is watching. Judging.",
    "One more rep than your last excuse.",
    "The build is still running. You aren't.",
    "Doomscrolling burns zero calories.",
    "Respect the timer. Or don't. We know.",
]

SARCASTIC = [
    "Sure, you *needed* to check LinkedIn.",
    "Ah yes, the classic 'just five minutes' opener.",
    "Your thumb has more stamina than you.",
    "Another thread about Rust. How novel.",
]


def run_countdown(challenge: Challenge, cfg: Config, console: Console | None = None) -> None:
    con = console or Console()
    prompt = challenge_prompt(challenge)
    total = challenge.duration_seconds
    rotate = max(1, cfg.message_rotate_seconds)
    pool = list(MESSAGES)
    if cfg.enable_sarcasm:
        pool.extend(SARCASTIC)

    progress = Progress(
        TextColumn("[bold cyan]{task.description}"),
        BarColumn(),
        TimeRemainingColumn(),
        console=con,
        transient=False,
    )
    task = progress.add_task("Timer", total=total)

    start = time.monotonic()
    msg_idx = 0
    last_rotate = start

    def render() -> Panel:
        nonlocal msg_idx, last_rotate
        elapsed = time.monotonic() - start
        remaining = max(0, total - int(elapsed))
        progress.update(task, completed=min(elapsed, total))
        if time.monotonic() - last_rotate >= rotate:
            msg_idx = (msg_idx + 1) % len(pool)
            last_rotate = time.monotonic()
        mm, ss = divmod(remaining, 60)
        return Panel(
            Group(
                Text(prompt),
                Text(""),
                progress,
                Text(""),
                Text(pool[msg_idx], style="dim"),
                Text(""),
                Text(f"{mm:02d}:{ss:02d}", style="bold"),
            ),
            title="brainrot-guard",
            border_style="cyan",
        )

    with Live(render(), console=con, refresh_per_second=4) as live:
        while time.monotonic() - start < total:
            live.update(render())
            time.sleep(0.25)
        progress.update(task, completed=total)
        live.update(render())
