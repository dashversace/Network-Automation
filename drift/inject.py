"""Inject a labeled mock drift event for detection and remediation experiments."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from automation.common import load_hosts, load_intent, load_mock_state, save_mock_state
from metrics.event_log import write_event


def inject(kind: str, host_name: str | None = None) -> None:
    """Modify one simulated interface and record the known drift start time."""
    intent = load_intent()
    state = load_mock_state(intent)
    host_name = host_name or load_hosts()[0]["name"]
    if host_name not in state["devices"]:
        raise ValueError(f"Unknown mock host: {host_name}")
    interfaces = state["devices"][host_name]["interfaces"]
    if not interfaces:
        raise ValueError("Cannot inject drift because intent has no interfaces")
    interface = interfaces[0]
    if kind == "benign-description":
        interface["description"] = f"{interface['description']} (lab note)"
    else:
        interface["ip_address"] = "198.51.100.99"
    started_at = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    state["metadata"]["detected_at"].pop(host_name, None)
    if kind == "benign-description":
        state["metadata"]["drift_started_at"].pop(host_name, None)
    else:
        state["metadata"]["drift_started_at"][host_name] = started_at
    save_mock_state(state)
    write_event(
        "drift_injected",
        host=host_name,
        kind=kind,
        drift_started_at=started_at,
        ground_truth_drift=kind != "benign-description",
    )
    print(f"Injected {kind} drift on {host_name}:{interface['name']}")


def main() -> None:
    """Parse drift experiment options and modify mock device state."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("benign-description", "ip-address"), default="ip-address")
    parser.add_argument("--host", help="inventory hostname; defaults to the first host")
    args = parser.parse_args()
    inject(args.kind, args.host)


if __name__ == "__main__":
    main()
