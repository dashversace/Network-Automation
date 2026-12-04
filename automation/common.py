"""Shared intent, rendering, and mock-device state helpers."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parents[1]
INTENT_DIR = ROOT / "intent"
STATE_FILE = ROOT / "state" / "mock_devices.json"
SECTIONS = ("interfaces", "vlans", "routing", "acls")


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML mapping and reject empty or non-mapping documents."""
    with path.open(encoding="utf-8") as source:
        value = yaml.safe_load(source)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a YAML mapping")
    return value


def load_intent() -> dict[str, Any]:
    """Load the network configuration sections from their YAML source files."""
    intent: dict[str, Any] = {}
    for section in SECTIONS:
        data = load_yaml(INTENT_DIR / f"{section}.yaml")
        if section not in data:
            raise ValueError(f"{section}.yaml must define '{section}'")
        intent[section] = data[section]
    return intent


def load_hosts() -> list[dict[str, Any]]:
    """Load and minimally validate the device inventory."""
    data = load_yaml(INTENT_DIR / "hosts.yaml")
    hosts = data.get("hosts")
    if not isinstance(hosts, list) or not hosts:
        raise ValueError("hosts.yaml must define at least one host")
    for host in hosts:
        if not isinstance(host, dict) or not {"name", "hostname", "platform"} <= host.keys():
            raise ValueError("Each inventory host needs name, hostname, and platform")
    return hosts


def render_config(intent: dict[str, Any]) -> str:
    """Render the intent using the IOS Jinja2 template with strict variables."""
    environment = Environment(
        loader=FileSystemLoader(str(ROOT / "templates")),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    return environment.get_template("ios.j2").render(**intent)


def load_mock_state(intent: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read mock state, initializing a clean simulated device from intent once."""
    if STATE_FILE.exists():
        with STATE_FILE.open(encoding="utf-8") as source:
            state = json.load(source)
        if not isinstance(state, dict) or not isinstance(state.get("devices"), dict):
            raise ValueError(f"Invalid mock state file: {STATE_FILE}")
        metadata = state.setdefault("metadata", {})
        metadata.setdefault("drift_started_at", {})
        metadata.setdefault("detected_at", {})
        return state
    initial = intent if intent is not None else load_intent()
    state = {
        "devices": {host["name"]: copy.deepcopy(initial) for host in load_hosts()},
        "metadata": {"drift_started_at": {}, "detected_at": {}},
    }
    save_mock_state(state)
    return state


def save_mock_state(state: dict[str, Any]) -> None:
    """Persist simulated device state and its experiment metadata."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with STATE_FILE.open("w", encoding="utf-8") as destination:
        json.dump(state, destination, indent=2, sort_keys=True)
        destination.write("\n")
