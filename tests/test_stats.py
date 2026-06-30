from pathlib import Path

from brainrot_guard import stats


def test_log_event_and_summary(tmp_path: Path) -> None:
    db = tmp_path / "stats.db"
    stats.init_db(db)
    stats.log_event("unlock_attempt", db_path=db)
    stats.log_event(
        "unlock_granted",
        challenge_id="squats",
        reps=25,
        duration_seconds=45,
        unlock_index_today=1,
        db_path=db,
    )
    summary = stats.today_summary(db)
    assert summary.unlock_attempts == 1
    assert summary.unlocks_granted == 1
    assert summary.total_reps == 25
    assert summary.exercises_completed == 1


def test_report_week(tmp_path: Path) -> None:
    db = tmp_path / "stats.db"
    stats.init_db(db)
    stats.log_event(
        "unlock_granted",
        challenge_id="squats",
        reps=15,
        db_path=db,
    )
    rep = stats.report("week", db_path=db)
    assert rep.total_reps >= 15
    assert rep.unlocks_granted >= 1
