"""Approval-gated restoration from a mock-state snapshot or NAPALM config file."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from automation.approval import request_approval
from automation.common import load_hosts, load_mock_state, save_mock_state
from automation.deploy import _nornir_inventory, now
from metrics.event_log import write_event


def restore(mode: str, backup_path: Path, *, auto_approve: bool = False) -> None:
    """Restore a provided backup after approval, then record the outcome."""
    hosts = load_hosts()
    backup_path = backup_path.resolve()
    if not backup_path.is_file():
        raise FileNotFoundError(f"Backup file does not exist: {backup_path}")
    prior_state = None
    drift_started_at = None
    if mode == "mock":
        prior_state = load_mock_state()
        drift_starts = prior_state["metadata"]["drift_started_at"]
        drift_started_at = min(drift_starts.values()) if drift_starts else None
    restore_id = f"restore-{now()}"
    started_at = now()
    approval_requested_at = now()
    write_event("approval_requested", deployment_id=restore_id, timestamp=approval_requested_at)
    approved = request_approval(f"restore {backup_path.name} to {len(hosts)} device(s)", auto_approve=auto_approve)
    approval_granted_at = now() if approved else None
    write_event(
        "approval_granted" if approved else "approval_denied",
        deployment_id=restore_id,
        timestamp=approval_granted_at or now(),
    )
    success = False
    try:
        if not approved:
            raise PermissionError("Restore was not approved")
        if mode == "mock":
            with backup_path.open(encoding="utf-8") as source:
                snapshot = json.load(source)
            if not isinstance(snapshot, dict) or not isinstance(snapshot.get("devices"), dict):
                raise ValueError("Mock backup must contain a 'devices' mapping")
            expected_hosts = {host["name"] for host in hosts}
            if not expected_hosts <= snapshot["devices"].keys():
                raise ValueError("Mock backup is missing one or more inventory hosts")
            snapshot.setdefault("metadata", {}).setdefault("drift_started_at", {})
            snapshot["metadata"].setdefault("detected_at", {})
            save_mock_state(snapshot)
        else:
            from nornir_napalm.plugins.tasks import napalm_configure

            configuration = backup_path.read_text(encoding="utf-8")
            nornir = _nornir_inventory()
            results = nornir.run(
                task=napalm_configure,
                configuration=configuration,
                replace=True,
            )
            failures = [name for name, result in results.items() if result.failed]
            if failures:
                raise RuntimeError(f"NAPALM restore failed for: {', '.join(failures)}")
        success = True
    finally:
        write_event(
            "remediation_completed",
            deployment_id=restore_id,
            success=success,
            mode=mode,
            started_at=started_at,
            completed_at=now(),
            approval_requested_at=approval_requested_at,
            approval_granted_at=approval_granted_at,
            drift_started_at=drift_started_at,
            eligible_changes=len(hosts),
            automated_changes=len(hosts) if success else 0,
            operation="restore",
        )


def main() -> None:
    """Parse restore options and execute the restore workflow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("mock", "napalm"), default="mock")
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--yes", action="store_true", help="explicitly bypass the CLI approval prompt")
    args = parser.parse_args()
    restore(args.mode, args.backup, auto_approve=args.yes)


if __name__ == "__main__":
    main()
