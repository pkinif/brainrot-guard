from brainrot_guard.challenges import pick_challenge, scale_reps
from brainrot_guard.config import Config, ChallengeTemplate
from brainrot_guard.challenges import multiplier_for_index


def test_scale_reps_table() -> None:
    cfg = Config(
        multipliers=[1.0, 1.67, 2.67, 4.0],
        fallback_multiplier_per_step=1.5,
        challenge_pool=[ChallengeTemplate("squats", "squats", "reps", 15, 45)],
    )
    assert scale_reps(15, multiplier_for_index(cfg, 1)) == 15
    assert scale_reps(15, multiplier_for_index(cfg, 2)) == 25
    assert scale_reps(15, multiplier_for_index(cfg, 3)) == 40
    assert scale_reps(15, multiplier_for_index(cfg, 4)) == 60


def test_fallback_multiplier() -> None:
    cfg = Config(
        multipliers=[1.0, 1.67, 2.67, 4.0],
        fallback_multiplier_per_step=1.5,
        challenge_pool=[ChallengeTemplate("squats", "squats", "reps", 15, 45)],
    )
    m5 = multiplier_for_index(cfg, 5)
    assert scale_reps(15, m5) == 90


def test_pick_challenge() -> None:
    cfg = Config(
        challenge_pool=[
            ChallengeTemplate("squats", "squats", "reps", 15, 45),
            ChallengeTemplate("plank", "plank", "hold", 45, 45),
        ],
        multipliers=[1.0],
    )
    ch = pick_challenge(cfg, 0)
    assert ch.reps >= 1
    assert ch.duration_seconds == 45
