from pathlib import Path

import pytest

from brainrot_guard.config import Config
from brainrot_guard import hosts

FIXTURES = Path(__file__).parent / "fixtures"


def test_expand_domains(sample_config: Config) -> None:
    sample_config.include_companion_domains = True
    domains = hosts.expand_domains(sample_config)
    assert "facebook.com" in domains
    assert "www.facebook.com" in domains
    assert "reddit.com" in domains
    assert "www.reddit.com" in domains


def test_linkedin_companions(sample_config: Config) -> None:
    cfg = sample_config
    cfg.blocked_sites = ["linkedin.com"]
    cfg.include_companion_domains = True
    domains = hosts.expand_domains(cfg)
    assert "www.linkedin.com" in domains
    assert "static.licdn.com" in domains
    assert "media.licdn.com" in domains


def test_apply_and_remove_block(sample_config: Config) -> None:
    sample_config.block_ipv6 = True
    sample_config.block_ip_v6 = "::1"
    content = (FIXTURES / "sample_hosts").read_text(encoding="utf-8")
    blocked = hosts.apply_block_content(content, sample_config)
    assert hosts.HOSTS_BEGIN in blocked
    assert "127.0.0.1\tfacebook.com" in blocked or "0.0.0.0\tfacebook.com" in blocked
    assert "::1\tfacebook.com" in blocked
    assert hosts.has_block(blocked)

    cleaned = hosts.remove_block_content(blocked)
    assert not hosts.has_block(cleaned)
    assert "facebook.com" not in cleaned


def test_apply_idempotent(sample_config: Config) -> None:
    content = (FIXTURES / "sample_hosts").read_text(encoding="utf-8")
    once = hosts.apply_block_content(content, sample_config)
    twice = hosts.apply_block_content(once, sample_config)
    assert once.count(hosts.HOSTS_BEGIN) == 1
    assert twice.count(hosts.HOSTS_BEGIN) == 1


def test_malformed_raises() -> None:
    content = (FIXTURES / "malformed_hosts").read_text(encoding="utf-8")
    with pytest.raises(hosts.HostsError):
        hosts.split_hosts(content)
