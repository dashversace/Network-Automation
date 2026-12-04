"""Calculate MTTD, MTTR, detection accuracy, and automation coverage."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
from typing import Any

from metrics.event_log import EVENTS_FILE


def _timestamp(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def read_events(path: Path) -> list[dict[str, Any]]:
    """Read JSONL events, reporting malformed lines with their line number."""
    events = []
    if not path.exists():
        return events
    with path.open(encoding="utf-8") as source:
        for number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSON event on line {number} of {path}") from error
            if not isinstance(event, dict):
                raise ValueError(f"Event on line {number} of {path} must be a JSON object")
            events.append(event)
    return events


def compute_metrics(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute durations and labeled classification metrics from event records."""
    mttd = []
    for event in events:
        if event.get("event") != "drift_detected":
            continue
        started, detected = _timestamp(event.get("drift_started_at")), _timestamp(event.get("detected_at"))
        if started and detected:
            mttd.append((detected - started).total_seconds())

    mttr_with_approval = []
    mttr_without_approval = []
    eligible = automated = 0
    for event in events:
        if event.get("event") != "remediation_completed" or not event.get("success"):
            continue
        started = _timestamp(event.get("drift_started_at") or event.get("started_at"))
        completed = _timestamp(event.get("completed_at"))
        if started and completed:
            duration = (completed - started).total_seconds()
            if duration < 0:
                raise ValueError("Remediation completion precedes its start")
            delay = 0.0
            requested = _timestamp(event.get("approval_requested_at"))
            granted = _timestamp(event.get("approval_granted_at"))
            if requested and granted:
                delay = (granted - requested).total_seconds()
                if delay < 0:
                    raise ValueError("Approval grant precedes its request")
            mttr_with_approval.append(duration)
            mttr_without_approval.append(max(0.0, duration - delay))
        eligible += int(event.get("eligible_changes", 0))
        automated += int(event.get("automated_changes", 0))

    assessments = [event for event in events if event.get("event") == "drift_assessment"]
    tp = sum(bool(event.get("detected")) and bool(event.get("ground_truth_drift")) for event in assessments)
    fp = sum(bool(event.get("detected")) and not bool(event.get("ground_truth_drift")) for event in assessments)
    fn = sum(not bool(event.get("detected")) and bool(event.get("ground_truth_drift")) for event in assessments)
    tn = sum(not bool(event.get("detected")) and not bool(event.get("ground_truth_drift")) for event in assessments)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    accuracy = (tp + tn) / len(assessments) if assessments else None
    coverage = automated / eligible if eligible else None
    return {
        "mttd_seconds": _mean(mttd),
        "mttr_with_approval_seconds": _mean(mttr_with_approval),
        "mttr_without_approval_seconds": _mean(mttr_without_approval),
        "detection": {
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "true_negative": tn,
            "precision": round(precision, 4) if precision is not None else None,
            "recall": round(recall, 4) if recall is not None else None,
            "accuracy": round(accuracy, 4) if accuracy is not None else None,
            "labeled_assessments": len(assessments),
        },
        "automation_coverage": round(coverage, 4) if coverage is not None else None,
    }


def main() -> None:
    """Print a JSON metrics report for the configured event log."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=EVENTS_FILE)
    args = parser.parse_args()
    print(json.dumps(compute_metrics(read_events(args.events)), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
