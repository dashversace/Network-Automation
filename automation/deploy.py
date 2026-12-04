"""Approval-gated configuration deployment using mock state or Nornir/NAPALM."""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import os
from typing import Any

from automation.approval import request_approval
from automation.common import load_hosts, load_intent, load_mock_state, render_config, save_mock_state
from automation.verify import verify_mock_state, verify_running_config
from metrics.event_log import write_event


def now() -> str:
    """Return a UTC ISO-8601 timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _nornir_inventory() -> Any:
    """Build a Nornir inventory from YAML and credentials supplied by the environment."""
    from nornir.core import Nornir
    from nornir.core.inventory import Defaults, Host, Inventory
    from nornir.plugins.runners import ThreadedRunner

    username = os.environ.get("NAPALM_USERNAME")
    password = os.environ.get("NAPALM_PASSWORD")
    if not username or not password:
        raise ValueError("Set NAPALM_USERNAME and NAPALM_PASSWORD for NAPALM mode")
    hosts = {}
    for item in load_hosts():
        hosts[item["name"]] = Host(
            name=item["name"],
            hostname=item["hostname"],
            port=item.get("port", 22),
            platform=item["platform"],
            username=username,
            password=password,
        )
    return Nornir(
        inventory=Inventory(hosts=hosts, groups={}, defaults=Defaults()),
        runner=ThreadedRunner(num_workers=min(10, len(hosts))),
    )


def _deploy_napalm(configs: dict[str, str]) -> None:
    """Push each rendered candidate and verify it through NAPALM getters."""
    from nornir_napalm.plugins.tasks import napalm_configure, napalm_get

    nornir = _nornir_inventory()

    def push(task: Any) -> Any:
        return napalm_configure(task, configuration=configs[task.host.name])

    pushed = nornir.run(task=push)
    failures = [name for name, result in pushed.items() if result.failed]
    if failures:
        raise RuntimeError(f"NAPALM configuration push failed for: {', '.join(failures)}")

    def verify(task: Any) -> Any:
        return napalm_get(task, getters=["get_config"])

    verified = nornir.run(task=verify)
    for name, result in verified.items():
        if result.failed:
            raise RuntimeError(f"NAPALM configuration retrieval failed for {name}")
        running = result[0].result["get_config"]["running"]
        verify_running_config(configs[name], running)


def deploy(mode: str, *, auto_approve: bool = False) -> None:
    """Render, approve, apply, verify, and record a deployment attempt."""
    intent = load_intent()
    hosts = load_hosts()
    configs = {host["name"]: render_config(intent) for host in hosts}
    state = load_mock_state(intent) if mode == "mock" else None
    drift_starts = state["metadata"]["drift_started_at"] if state else {}
    drift_started_at = min(drift_starts.values()) if drift_starts else None
    deployment_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    started_at = now()
    write_event(
        "deployment_started",
        deployment_id=deployment_id,
        mode=mode,
        hosts=list(configs),
        started_at=started_at,
    )
    approval_requested_at = now()
    write_event("approval_requested", deployment_id=deployment_id, timestamp=approval_requested_at)
    approved = request_approval(", ".join(configs), auto_approve=auto_approve)
    approval_granted_at = now() if approved else None
    write_event(
        "approval_granted" if approved else "approval_denied",
        deployment_id=deployment_id,
        timestamp=approval_granted_at or now(),
    )
    success = False
    try:
        if not approved:
            raise PermissionError("Deployment was not approved")
        if mode == "mock":
            assert state is not None
            for name in configs:
                state["devices"][name] = copy.deepcopy(intent)
                state["metadata"]["drift_started_at"].pop(name, None)
                state["metadata"]["detected_at"].pop(name, None)
            save_mock_state(state)
            for name in configs:
                verify_mock_state(intent, state["devices"][name])
        else:
            _deploy_napalm(configs)
        success = True
    finally:
        completed_at = now()
        write_event(
            "remediation_completed",
            deployment_id=deployment_id,
            success=success,
            mode=mode,
            started_at=started_at,
            completed_at=completed_at,
            approval_requested_at=approval_requested_at,
            approval_granted_at=approval_granted_at,
            drift_started_at=drift_started_at,
            eligible_changes=len(configs),
            automated_changes=len(configs) if success else 0,
        )


def main() -> None:
    """Parse command-line options and run a deployment."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("mock", "napalm"), default="mock")
    parser.add_argument("--yes", action="store_true", help="explicitly bypass the CLI approval prompt")
    args = parser.parse_args()
    deploy(args.mode, auto_approve=args.yes)


if __name__ == "__main__":
    main()
