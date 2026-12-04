"""Structured recursive comparison for desired and observed network state."""

from __future__ import annotations

from typing import Any


def diff_states(
    expected: Any,
    actual: Any,
    *,
    ignore_descriptions: bool = True,
    path: str = "",
) -> list[dict[str, Any]]:
    """Return path-addressed differences, optionally treating descriptions as benign."""
    if expected == actual:
        return []
    if isinstance(expected, dict) and isinstance(actual, dict):
        differences = []
        for key in sorted(expected.keys() | actual.keys()):
            child_path = f"{path}.{key}" if path else str(key)
            if ignore_descriptions and str(key).lower() == "description":
                continue
            if key not in expected:
                differences.append({"path": child_path, "expected": None, "actual": actual[key]})
            elif key not in actual:
                differences.append({"path": child_path, "expected": expected[key], "actual": None})
            else:
                differences.extend(
                    diff_states(
                        expected[key],
                        actual[key],
                        ignore_descriptions=ignore_descriptions,
                        path=child_path,
                    )
                )
        return differences
    if isinstance(expected, list) and isinstance(actual, list):
        differences = []
        for index in range(max(len(expected), len(actual))):
            child_path = f"{path}[{index}]"
            if index >= len(expected):
                differences.append({"path": child_path, "expected": None, "actual": actual[index]})
            elif index >= len(actual):
                differences.append({"path": child_path, "expected": expected[index], "actual": None})
            else:
                differences.extend(
                    diff_states(
                        expected[index],
                        actual[index],
                        ignore_descriptions=ignore_descriptions,
                        path=child_path,
                    )
                )
        return differences
    return [{"path": path or "$", "expected": expected, "actual": actual}]
