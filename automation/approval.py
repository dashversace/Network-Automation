"""Human approval gate and optional Slack/Teams notification."""

from __future__ import annotations

import json
import os
from urllib.request import Request, urlopen


def request_approval(summary: str, *, auto_approve: bool = False) -> bool:
    """Notify an optional webhook, then require CLI approval unless explicitly bypassed."""
    webhook_url = os.environ.get("APPROVAL_WEBHOOK_URL")
    if webhook_url:
        body = json.dumps({"text": f"Network change requires approval: {summary}"}).encode("utf-8")
        request = Request(
            webhook_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Approval webhook returned HTTP {response.status}")
    if auto_approve:
        return True
    answer = input(f"Approve network change ({summary})? [y/N]: ").strip().lower()
    return answer in {"y", "yes"}
