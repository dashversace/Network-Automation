"""Streamlit dashboard for reviewing and operating network automation workflows."""

from __future__ import annotations

import json
from typing import Any

import streamlit as st

from automation.common import (
    INTENT_DIR,
    ROOT,
    STATE_FILE,
    load_hosts,
    load_intent,
    load_mock_state,
    render_config,
)
from drift.detect import detect
from drift.inject import inject
from metrics.event_log import EVENTS_FILE
from metrics.report import compute_metrics, read_events


def _metric_text(value: float | None, suffix: str = "") -> str:
    """Format an optional metric value for a Streamlit metric card."""
    return f"{value:.3f}{suffix}" if value is not None else "—"


def _event_row(event: dict[str, Any]) -> dict[str, Any]:
    """Make every event field visible in a table, serializing nested values."""
    return {
        key: json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else value
        for key, value in event.items()
    }


def _difference_rows(
    results: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Flatten host-keyed structured diffs into rows suitable for inspection."""
    return [
        {"host": host, **difference}
        for host, differences in results.items()
        for difference in differences
    ]


def _latest_assessments(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Find the most recently recorded drift assessment for each host."""
    latest = {}
    for event in events:
        if event.get("event") == "drift_assessment" and event.get("host"):
            latest[event["host"]] = event
    return latest


def _render_event_table(events: list[dict[str, Any]]) -> None:
    """Show filtered complete events and the selected event's full JSON record."""
    event_types = sorted({str(event.get("event", "unknown")) for event in events})
    selected_type = st.selectbox("Filter by event type", ["All"] + event_types)
    search_text = st.text_input("Search event contents")
    filtered = []
    for index, event in enumerate(events):
        if selected_type != "All" and event.get("event") != selected_type:
            continue
        if search_text and search_text.casefold() not in json.dumps(event, sort_keys=True).casefold():
            continue
        filtered.append((index, event))

    st.caption(f"{len(filtered)} of {len(events)} event records")
    if not filtered:
        st.info("No events match these filters.")
        return

    newest_first = filtered[::-1]
    st.dataframe(
        [_event_row(event) for _, event in newest_first],
        width="stretch",
        hide_index=True,
    )
    labels = [
        f"{index}: {event.get('timestamp', 'no timestamp')} | "
        f"{event.get('event', 'unknown')} | {event.get('host', event.get('deployment_id', ''))}"
        for index, event in newest_first
    ]
    selected_label = st.selectbox("Inspect complete event record", labels)
    selected_index = labels.index(selected_label)
    st.json(newest_first[selected_index][1], expanded=True)


def _show_yaml_file(filename: str) -> None:
    """Display an intent or template file as it exists in the workspace."""
    path = INTENT_DIR / filename
    with st.expander(filename):
        st.code(path.read_text(encoding="utf-8"), language="yaml")


def main() -> None:
    """Render intent, inventory, drift, event, metrics, and telemetry details."""
    st.set_page_config(
        page_title="Intent Network Automation",
        page_icon="🌐",
        layout="wide",
    )
    st.title("Intent Network Automation")
    st.caption(
        "Inspect source intent, simulated device state, drift findings, event history, "
        "and operational metrics."
    )

    intent = load_intent()
    hosts = load_hosts()
    config = render_config(intent)
    events = read_events(EVENTS_FILE)
    latest_assessment = _latest_assessments(events)

    overview_tab, intent_tab, drift_tab, metrics_tab, events_tab, telemetry_tab = st.tabs(
        [
            "Overview",
            "Intent & config",
            "Drift & device state",
            "Metrics",
            "Event log",
            "Telemetry",
        ]
    )

    with overview_tab:
        st.subheader("Inventory and latest observed status")
        status_columns = st.columns(4)
        status_columns[0].metric("Devices in inventory", len(hosts))
        drifted_hosts = sum(
            bool(assessment.get("detected")) for assessment in latest_assessment.values()
        )
        status_columns[1].metric("Hosts with latest detected drift", drifted_hosts)
        status_columns[2].metric("Recorded events", len(events))
        status_columns[3].metric(
            "Last event",
            events[-1].get("timestamp", "—") if events else "—",
        )
        device_status = []
        for host in hosts:
            assessment = latest_assessment.get(host["name"])
            device_status.append(
                {
                    "device": host["name"],
                    "address": host["hostname"],
                    "platform": host["platform"],
                    "port": host.get("port", 22),
                    "latest scan": (
                        "Drift detected"
                        if assessment and assessment.get("detected")
                        else "Clean" if assessment else "Not scanned"
                    ),
                    "difference count": (
                        len(assessment.get("differences", [])) if assessment else None
                    ),
                    "scan time": (
                        assessment.get("detected_at", assessment.get("timestamp"))
                        if assessment
                        else None
                    ),
                }
            )
        st.dataframe(device_status, width="stretch", hide_index=True)
        st.info(
            "Device deployment controls are intentionally absent. This dashboard "
            "displays the checked-in intent and records local mock drift experiments."
        )
        st.warning(
            "The dashboard displays inventory, intent, state, and diffs. Keep real "
            "credentials and sensitive topology data out of public deployments."
        )
        st.subheader("Recent activity")
        if events:
            st.dataframe(
                [_event_row(event) for event in events[-10:][::-1]],
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("No events recorded yet. Run a drift scan to start the audit trail.")

    with intent_tab:
        st.subheader("Intent source files")
        for filename in (
            "hosts.yaml",
            "interfaces.yaml",
            "vlans.yaml",
            "routing.yaml",
            "acls.yaml",
        ):
            _show_yaml_file(filename)
        st.subheader("Combined structured intent")
        st.json({"hosts": hosts, **intent}, expanded=True)
        st.subheader("Rendered IOS candidate configuration")
        st.code(config, language="text")
        with st.expander("Jinja2 template source"):
            st.code(
                (ROOT / "templates" / "ios.j2").read_text(encoding="utf-8"),
                language="jinja2",
            )

    with drift_tab:
        st.subheader("Intent-to-state comparison")
        strict_descriptions = st.checkbox(
            "Treat interface description changes as drift",
            value=False,
        )
        if st.button("Run drift scan"):
            detect(strict_descriptions=strict_descriptions)

        assessments = _latest_assessments(read_events(EVENTS_FILE))
        if assessments:
            assessment_rows = [
                {
                    "host": host,
                    "detected": assessment.get("detected"),
                    "ground truth drift": assessment.get("ground_truth_drift"),
                    "differences": len(assessment.get("differences") or []),
                    "assessed at": assessment.get("detected_at", assessment.get("timestamp")),
                }
                for host, assessment in sorted(assessments.items())
            ]
            st.caption("Latest saved assessments, including scans run from the terminal.")
            st.dataframe(assessment_rows, width="stretch", hide_index=True)
            results = {
                host: assessment.get("differences") or []
                for host, assessment in assessments.items()
            }
            rows = _difference_rows(results)
            if rows:
                st.error(f"Drift found: {len(rows)} difference(s)")
                st.dataframe(rows, width="stretch", hide_index=True)
                with st.expander("Complete structured scan result"):
                    st.json(results, expanded=True)
            else:
                st.success("The latest saved assessments found no drift.")
        else:
            st.info("No drift assessment has been saved yet. Run a drift scan to create one.")

        st.divider()
        st.subheader("Mock drift experiment")
        st.caption("Injection changes simulated state only; it does not contact a device.")
        experiment_host = st.selectbox(
            "Target mock device",
            [host["name"] for host in hosts],
            key="drift_experiment_host",
        )
        drift_kind = st.selectbox(
            "Change to inject",
            ("ip-address", "benign-description"),
            format_func=lambda value: {
                "ip-address": "Unexpected interface IP address",
                "benign-description": "Benign interface description change",
            }[value],
        )
        if st.button("Inject mock drift"):
            inject(drift_kind, experiment_host)
            st.success(
                f"Injected {drift_kind} drift on {experiment_host}. Run a drift scan to view the diff."
            )

        st.subheader("Current mock device state")
        if STATE_FILE.exists():
            mock_state = load_mock_state(intent)
            st.caption(f"State file: {STATE_FILE}")
            state_host = st.selectbox("Inspect device state", list(mock_state["devices"]))
            st.json(mock_state["devices"][state_host], expanded=True)
            drift_started = mock_state["metadata"]["drift_started_at"].get(state_host)
            detected_at = mock_state["metadata"]["detected_at"].get(state_host)
            state_columns = st.columns(2)
            state_columns[0].metric("Known drift start", drift_started or "—")
            state_columns[1].metric("First detected at", detected_at or "—")
        else:
            st.info("Mock state has not been initialized. Run a scan or inject a mock change.")

    with metrics_tab:
        st.subheader("Closed-loop performance")
        current_events = read_events(EVENTS_FILE)
        metrics = compute_metrics(current_events)
        metric_columns = st.columns(4)
        metric_columns[0].metric("MTTD", _metric_text(metrics["mttd_seconds"], " s"))
        metric_columns[1].metric(
            "MTTR with approval",
            _metric_text(metrics["mttr_with_approval_seconds"], " s"),
        )
        metric_columns[2].metric(
            "MTTR without approval",
            _metric_text(metrics["mttr_without_approval_seconds"], " s"),
        )
        coverage = metrics["automation_coverage"]
        metric_columns[3].metric(
            "Automation coverage",
            _metric_text(coverage * 100, "%") if coverage is not None else "—",
        )
        detection = metrics["detection"]
        detection_columns = st.columns(4)
        detection_columns[0].metric("True positives", detection["true_positive"])
        detection_columns[1].metric("False positives", detection["false_positive"])
        detection_columns[2].metric("False negatives", detection["false_negative"])
        detection_columns[3].metric("True negatives", detection["true_negative"])
        score_columns = st.columns(3)
        score_columns[0].metric(
            "Precision",
            _metric_text(detection["precision"]),
        )
        score_columns[1].metric("Recall", _metric_text(detection["recall"]))
        score_columns[2].metric("Accuracy", _metric_text(detection["accuracy"]))
        st.caption(f"Labeled drift assessments: {detection['labeled_assessments']}")
        with st.expander("Metric definitions and data requirements"):
            st.markdown(
                """
                - **MTTD** is mean detection time minus an annotated drift-start time.
                - **MTTR with approval** is mean drift start to successful remediation completion.
                - **MTTR without approval** subtracts approval-request-to-grant delay.
                - **Precision, recall, and accuracy** use labeled `drift_assessment` events.
                - **Automation coverage** is automated changes divided by eligible changes
                  from successful remediation events.

                Missing event timestamps or labels are not inferred; unavailable metrics
                appear as `—`. Mock drift injection provides known labels for experiments.
                """
            )

    with events_tab:
        st.subheader("Complete structured event history")
        st.caption(f"JSONL audit file: {EVENTS_FILE}")
        _render_event_table(read_events(EVENTS_FILE))

    with telemetry_tab:
        st.subheader("Telemetry pipeline")
        st.markdown(
            """
            **Automation event logger → Telegraf → InfluxDB → Grafana**

            The dashboard reports local JSONL events. The Docker Compose stack is
            separately started and is not assumed to be running by this page.
            """
        )
        telemetry_paths = (
            ROOT / "telemetry" / "docker-compose.yml",
            ROOT / "telemetry" / "telegraf.conf",
            ROOT / "telemetry" / "grafana" / "provisioning" / "datasources" / "influxdb.yml",
        )
        for path in telemetry_paths:
            with st.expander(path.relative_to(ROOT).as_posix()):
                st.code(path.read_text(encoding="utf-8"), language="yaml")
        st.code(
            "New-Item -ItemType File -Force metrics\\events.jsonl\n"
            "docker compose -f telemetry\\docker-compose.yml up -d",
            language="powershell",
        )
        st.caption(
            "Local Grafana: http://localhost:3000 | InfluxDB: http://localhost:8086. "
            "Use the Compose environment variables for local credentials."
        )


if __name__ == "__main__":
    main()
