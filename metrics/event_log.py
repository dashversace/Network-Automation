"""Append-only structured UTC JSONL event logging."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

EVENTS_FILE = Path(__file__).resolve().parent / "events.jsonl"


def write_event(event: str, **fields: Any) -> None:
    """Append one timestamped event; caller-supplied fields cannot replace its type/time."""
    record = dict(fields)
    record["event"] = event
    record["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with EVENTS_FILE.open("a", encoding="utf-8") as destination:
        destination.write(json.dumps(record, sort_keys=True, default=str) + "\n")
