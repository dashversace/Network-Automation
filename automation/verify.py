"""Post-change checks for mock devices and NAPALM running configuration."""

from __future__ import annotations

from typing import Any


def verify_mock_state(expected: dict[str, Any], actual: dict[str, Any]) -> None:
    """Require mock device state to exactly match the desired structured intent."""
    if expected != actual:
        raise RuntimeError(f"Mock state verification failed: expected {expected!r}, got {actual!r}")


def verify_running_config(expected_config: str, running_config: str) -> None:
    """Check that each non-empty rendered command is present in running config."""
    expected_lines = {
        line.strip()
        for line in expected_config.splitlines()
        if line.strip() and line.strip() != "!" and not line.lstrip().startswith("!")
    }
    actual_lines = {line.strip() for line in running_config.splitlines()}
    missing = sorted(expected_lines - actual_lines)
    if missing:
        raise RuntimeError(f"NAPALM post-change verification missing lines: {missing}")
