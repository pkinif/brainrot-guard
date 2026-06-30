"""Tests for action-type challenges."""

from brainrot_guard.challenges import challenge_prompt, pick_challenge
from brainrot_guard.config import ChallengeTemplate, Config


def test_action_challenge_prompt() -> None:
    cfg = Config(
        challenge_pool=[
            ChallengeTemplate("kiss_wife", "Go kiss your wife", "action", 1, 30),
        ],
        multipliers=[1.0],
    )
    ch = pick_challenge(cfg, 0)
    assert ch.type == "action"
    assert ch.duration_seconds == 30
    assert challenge_prompt(ch) == "Go kiss your wife. Timer starts now."


def test_default_pool_has_no_burpees(tmp_path, monkeypatch) -> None:
    from brainrot_guard.config import load_config

    monkeypatch.setattr("brainrot_guard.paths.config_path", lambda: tmp_path / "new.toml")
    cfg = load_config()
    ids = {c.id for c in cfg.challenge_pool}
    assert "burpees" not in ids
    assert "plank" not in ids
    assert {"squats", "pushups", "kiss_wife"}.issubset(ids)
