"""SQLite stats tracking and rollups."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from brainrot_guard import paths

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL,
  event_type TEXT NOT NULL,
  challenge_id TEXT,
  reps INTEGER,
  duration_seconds INTEGER,
  unlock_index_today INTEGER
);

CREATE TABLE IF NOT EXISTS daily_stats (
  day TEXT PRIMARY KEY,
  unlock_attempts INTEGER DEFAULT 0,
  unlocks_granted INTEGER DEFAULT 0,
  unlocks_declined INTEGER DEFAULT 0,
  total_reps INTEGER DEFAULT 0,
  exercises_completed INTEGER DEFAULT 0
);
"""


@dataclass
class DailySummary:
    day: str
    unlock_attempts: int = 0
    unlocks_granted: int = 0
    unlocks_declined: int = 0
    total_reps: int = 0
    exercises_completed: int = 0


@dataclass
class PeriodReport:
    days: list[DailySummary]
    total_reps: int
    exercises_completed: int
    unlocks_granted: int
    top_challenges: list[tuple[str, int]]


def local_today() -> str:
    return date.today().isoformat()


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    p = db_path or paths.stats_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def init_db(db_path: Path | None = None) -> None:
    conn = _connect(db_path)
    conn.close()


def _ensure_day(conn: sqlite3.Connection, day: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO daily_stats (day) VALUES (?)",
        (day,),
    )


def log_event(
    event_type: str,
    *,
    challenge_id: str | None = None,
    reps: int | None = None,
    duration_seconds: int | None = None,
    unlock_index_today: int | None = None,
    ts: datetime | None = None,
    db_path: Path | None = None,
) -> None:
    when = ts or datetime.now(timezone.utc)
    day = date.today().isoformat()
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO events (ts, event_type, challenge_id, reps, duration_seconds, unlock_index_today)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                when.isoformat(),
                event_type,
                challenge_id,
                reps,
                duration_seconds,
                unlock_index_today,
            ),
        )
        _ensure_day(conn, day)
        if event_type == "unlock_attempt":
            conn.execute(
                "UPDATE daily_stats SET unlock_attempts = unlock_attempts + 1 WHERE day = ?",
                (day,),
            )
        elif event_type == "unlock_granted":
            conn.execute(
                """
                UPDATE daily_stats SET
                  unlocks_granted = unlocks_granted + 1,
                  total_reps = total_reps + ?,
                  exercises_completed = exercises_completed + 1
                WHERE day = ?
                """,
                (reps or 0, day),
            )
        elif event_type == "unlock_declined":
            conn.execute(
                "UPDATE daily_stats SET unlocks_declined = unlocks_declined + 1 WHERE day = ?",
                (day,),
            )
        conn.commit()
    finally:
        conn.close()


def today_unlock_count(db_path: Path | None = None) -> int:
    day = local_today()
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT unlocks_granted FROM daily_stats WHERE day = ?",
            (day,),
        ).fetchone()
        return int(row["unlocks_granted"]) if row else 0
    finally:
        conn.close()


def today_summary(db_path: Path | None = None) -> DailySummary:
    day = local_today()
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT * FROM daily_stats WHERE day = ?", (day,)).fetchone()
        if not row:
            return DailySummary(day=day)
        return DailySummary(
            day=day,
            unlock_attempts=row["unlock_attempts"],
            unlocks_granted=row["unlocks_granted"],
            unlocks_declined=row["unlocks_declined"],
            total_reps=row["total_reps"],
            exercises_completed=row["exercises_completed"],
        )
    finally:
        conn.close()


def report(period: str, db_path: Path | None = None) -> PeriodReport:
    days_back = 7 if period == "week" else 30
    start = date.today() - timedelta(days=days_back - 1)
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM daily_stats WHERE day >= ? ORDER BY day",
            (start.isoformat(),),
        ).fetchall()
        summaries = [
            DailySummary(
                day=r["day"],
                unlock_attempts=r["unlock_attempts"],
                unlocks_granted=r["unlocks_granted"],
                unlocks_declined=r["unlocks_declined"],
                total_reps=r["total_reps"],
                exercises_completed=r["exercises_completed"],
            )
            for r in rows
        ]
        total_reps = sum(s.total_reps for s in summaries)
        exercises = sum(s.exercises_completed for s in summaries)
        granted = sum(s.unlocks_granted for s in summaries)
        top = conn.execute(
            """
            SELECT challenge_id, COUNT(*) AS cnt
            FROM events
            WHERE event_type = 'unlock_granted'
              AND ts >= ?
              AND challenge_id IS NOT NULL
            GROUP BY challenge_id
            ORDER BY cnt DESC
            LIMIT 5
            """,
            (datetime.combine(start, datetime.min.time()).isoformat(),),
        ).fetchall()
        top_challenges = [(r["challenge_id"], r["cnt"]) for r in top]
        return PeriodReport(
            days=summaries,
            total_reps=total_reps,
            exercises_completed=exercises,
            unlocks_granted=granted,
            top_challenges=top_challenges,
        )
    finally:
        conn.close()


def report_to_dict(rep: PeriodReport) -> dict[str, Any]:
    return {
        "total_reps": rep.total_reps,
        "exercises_completed": rep.exercises_completed,
        "unlocks_granted": rep.unlocks_granted,
        "top_challenges": rep.top_challenges,
        "days": [
            {
                "day": d.day,
                "unlock_attempts": d.unlock_attempts,
                "unlocks_granted": d.unlocks_granted,
                "unlocks_declined": d.unlocks_declined,
                "total_reps": d.total_reps,
                "exercises_completed": d.exercises_completed,
            }
            for d in rep.days
        ],
    }
