"""Compare mock device state against YAML intent and log structured findings."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
import time

from automation.common import load_hosts, load_intent, load_mock_state, save_mock_state
from drift.detector import diff_states
from metrics.event_log import write_event


def detect(*, strict_descriptions: bool = False) -> dict[str, list[dict[str, object]]]:
    """Compare every simulated host with intent; return differences by hostname."""
    intent = load_intent()
    state = load_mock_state(intent)
    results = {}
    detected_at = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    drift_starts = state["metadata"]["drift_started_at"]
    prior_detections = state["metadata"]["detected_at"]
    for host in load_hosts():
        name = host["name"]
        actual = state["devices"].get(name, {})
        differences = diff_states(
            intent,
            actual,
            ignore_descriptions=not strict_descriptions,
        )
        results[name] = differences
        ground_truth = bool(drift_starts.get(name)) or bool(differences)
        write_event(
            "drift_assessment",
            host=name,
            detected=bool(differences),
            ground_truth_drift=ground_truth,
            differences=differences,
            detected_at=detected_at,
        )
        if differences and name not in prior_detections:
            write_event(
                "drift_detected",
                host=name,
                differences=differences,
                detected_at=detected_at,
                drift_started_at=drift_starts.get(name),
            )
            prior_detections[name] = detected_at
    save_mock_state(state)
    print(json.dumps(results, indent=2, sort_keys=True))
    return results


def main() -> None:
    """Run one drift scan or repeat at a configured polling interval."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict-descriptions",
        action="store_true",
        help="treat interface description changes as drift",
    )
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=0,
        help="repeat scans at this interval; zero performs one scan",
    )
    args = parser.parse_args()
    if args.interval_seconds < 0:
        parser.error("--interval-seconds must be zero or greater")
    while True:
        detect(strict_descriptions=args.strict_descriptions)
        if args.interval_seconds == 0:
            break
        time.sleep(args.interval_seconds)


if __name__ == "__main__":
    main()
