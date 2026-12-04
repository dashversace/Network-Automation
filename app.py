"""Streamlit dashboard for reviewing and operating network automation workflows."""

from __future__ import annotations

import streamlit as st

from automation.common import load_hosts, load_intent, render_config
from drift.detect import detect
from drift.inject import inject
from metrics.report import compute_metrics, read_events
from metrics.event_log import EVENTS_FILE


def _metric_text(value: float | None, suffix: str = "") -> str:
    """Format an optional metric value for a Streamlit metric card."""
    return f"{value:.3f}{suffix}" if value is not None else "—"


def _recent_events() -> list[dict[str, object]]:
    """Return a compact view of recent structured event records."""
    fields = ("timestamp", "event", "host", "mode", "success", "kind")
    return [
        {field: event.get(field) for field in fields}
        for event in read_events(EVENTS_FILE)[-20:][::-1]
    ]


def main() -> None:
    """Render the network intent, deployment, drift, and metrics dashboard."""
    st.set_page_config(
        page_title="Intent Network Automation",
        page_icon="🌐",
        layout="wide",
    )
    st.title("Intent Network Automation")
    st.caption("Review intent, explore drift experiments, and inspect operational metrics.")

    intent = load_intent()
    hosts = load_hosts()
    config = render_config(intent)
    latest_assessment = {}
    for event in read_events(EVENTS_FILE):
        if event.get("event") == "drift_assessment" and event.get("host"):
            latest_assessment[event["host"]] = event

    overview_tab, intent_tab, drift_tab, metrics_tab = st.tabs(
        ["Overview", "Intent preview", "Drift lab", "Metrics & events"]
    )

    with overview_tab:
        st.subheader("Project status")
        status_columns = st.columns(2)
        status_columns[0].metric("Devices in inventory", len(hosts))
        status_columns[1].metric("Network deploy controls", "Not available in dashboard")
        device_status = []
        for host in hosts:
            assessment = latest_assessment.get(host["name"])
            device_status.append(
                {
                    "device": host["name"],
                    "address": host["hostname"],
                    "latest scan": (
                        "Drift detected"
                        if assessment and assessment.get("detected")
                        else "Clean" if assessment else "Not scanned"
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
            "This dashboard does not push configurations to devices. Use GitHub to "
            "publish and deploy the dashboard app; network changes remain in the "
            "separate, approval-gated command-line workflow."
        )

    with intent_tab:
        st.subheader("YAML source of truth")
        st.json(intent, expanded=True)
        st.subheader("Rendered candidate configuration")
        st.code(config, language="text")

    with drift_tab:
        st.subheader("Drift detection")
        strict_descriptions = st.checkbox(
            "Treat interface description changes as drift",
            value=False,
        )
        if st.button("Run drift scan"):
            st.session_state["drift_results"] = detect(
                strict_descriptions=strict_descriptions
            )
        if "drift_results" in st.session_state:
            st.json(st.session_state["drift_results"], expanded=True)

        st.divider()
        st.subheader("Mock drift experiment")
        drift_kind = st.selectbox(
            "Change to inject",
            ("ip-address", "benign-description"),
            format_func=lambda value: {
                "ip-address": "Unexpected interface IP address",
                "benign-description": "Benign interface description change",
            }[value],
        )
        if st.button("Inject mock drift"):
            inject(drift_kind)
            st.success(f"Injected {drift_kind} drift into mock state.")

    with metrics_tab:
        st.subheader("Operational metrics")
        metrics = compute_metrics(read_events(EVENTS_FILE))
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
        st.json(metrics["detection"], expanded=True)
        st.subheader("Recent events")
        recent_events = _recent_events()
        if recent_events:
            st.dataframe(recent_events, width="stretch", hide_index=True)
        else:
            st.caption("No events have been recorded yet.")


if __name__ == "__main__":
    main()
