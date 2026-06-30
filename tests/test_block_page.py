"""Tests for block page HTTP server."""

import urllib.request

import pytest

from brainrot_guard.block_page import BlockPageServer


@pytest.fixture
def block_server():
    server = BlockPageServer(port=18765, api_port=9876)
    server.start()
    yield "http://127.0.0.1:18765"
    server.stop()


def test_blocked_page_served(block_server):
    url = f"{block_server}/blocked?site=facebook.com"
    with urllib.request.urlopen(url, timeout=2) as resp:
        html = resp.read().decode("utf-8")
    assert resp.status == 200
    assert "brainrot-guard" in html
    assert "Do the reps" in html
    assert "9876" in html
