"""Webhook alert sender for SLA-breached incidents.

Demonstrates outbound REST integration (HTTP POST with JSON payloads)
with a safe dry-run mode when WEBHOOK_URL is not configured.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import requests

from src.reporting import run_analytics_reports
from src.storage import DEFAULT_DB_PATH, get_connection

logger = logging.getLogger(__name__)


class WebhookError(RuntimeError):
    """Raised when sending an outbound webhook fails."""


def build_breach_alert_payload(
    breached_records: list[dict[str, Any]],
    source: str = "api-incident-sla-pipeline",
) -> dict[str, Any]:
    """Format breached incident rows into a clean JSON webhook alert."""
    return {
        "event": "sla_breach_alert",
        "source": source,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "breach_count": len(breached_records),
        "incidents": [
            {
                "incident_id": int(row["incident_id"]),
                "severity": row["severity"],
                "state": row["state"],
                "resolution_hours": row["resolution_hours"],
                "sla_target_hours": row["sla_target_hours"],
                "hours_over_sla": row["hours_over_sla"],
                "reporter": row["reporter"],
                "title": row["title"],
            }
            for row in breached_records
        ],
    }


def send_webhook_alert(
    payload: dict[str, Any],
    webhook_url: str | None = None,
    session: requests.Session | None = None,
    timeout_seconds: float = 10.0,
) -> dict[str, Any]:
    """POST the SLA breach payload to a webhook URL, or dry-run if unconfigured."""
    if payload.get("breach_count", 0) == 0:
        logger.info("No SLA breaches detected; skipping webhook alert.")
        return {"status": "skipped", "reason": "no_breaches"}

    target_url = webhook_url if webhook_url is not None else os.getenv("WEBHOOK_URL")
    if not target_url:
        logger.info("WEBHOOK_URL not set; running in safe dry-run mode.")
        return {"status": "dry_run", "payload": payload}

    own_session = session is None
    active_session = session or requests.Session()
    try:
        response = active_session.post(
            target_url,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=timeout_seconds,
        )
    except requests.RequestException as exc:
        raise WebhookError(f"Network error sending webhook to {target_url}: {exc}") from exc
    finally:
        if own_session:
            active_session.close()

    if not (200 <= response.status_code < 300):
        raise WebhookError(
            f"Webhook failed with HTTP {response.status_code}: {response.text[:200]}"
        )

    return {"status": "sent", "status_code": response.status_code}


def main() -> None:
    """Read breached incidents from SQLite and send (or preview) a webhook alert."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    if not DEFAULT_DB_PATH.exists():
        raise SystemExit(
            f"Database not found at {DEFAULT_DB_PATH}. Run `python -m src.storage` first."
        )

    conn = get_connection(DEFAULT_DB_PATH)
    try:
        reports = run_analytics_reports(conn)
    finally:
        conn.close()

    breached_records = reports["breached_incidents_detail"].to_dict(orient="records")
    payload = build_breach_alert_payload(breached_records)
    result = send_webhook_alert(payload)

    print(f"Webhook status: {result['status']}")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
