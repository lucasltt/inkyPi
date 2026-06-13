from __future__ import annotations

from inky_dashboard.scheduler import MIN_INTERVAL_SECONDS, normalize_policy


def test_normalize_policy_clamps_interval_and_refresh_mode():
    policy = normalize_policy({"enabled": True, "interval_seconds": 5, "refresh_mode": "banana"})

    assert policy["enabled"] is True
    assert policy["interval_seconds"] == MIN_INTERVAL_SECONDS
    assert policy["refresh_mode"] == "full"


def test_normalize_policy_keeps_valid_modes():
    policy = normalize_policy({"interval_seconds": 120, "refresh_mode": "partial", "rotate_plugins": True})

    assert policy["interval_seconds"] == 120
    assert policy["refresh_mode"] == "partial"
    assert policy["rotate_plugins"] is True
