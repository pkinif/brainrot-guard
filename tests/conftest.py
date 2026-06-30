import pytest

from brainrot_guard.config import Config, ChallengeTemplate


@pytest.fixture
def sample_config() -> Config:
    return Config(
        blocked_sites=["facebook.com", "reddit.com"],
        block_ip="0.0.0.0",
        block_ipv6=True,
        block_ip_v6="::1",
        include_www_variants=True,
        challenge_pool=[
            ChallengeTemplate("squats", "squats", "reps", 15, 45),
        ],
        multipliers=[1.0, 1.67, 2.67, 4.0],
        fallback_multiplier_per_step=1.5,
    )
