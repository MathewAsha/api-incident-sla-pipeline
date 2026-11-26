"""REST API client for fetching and normalizing issue/incident payloads.

Demonstrates production API integration patterns:
- Custom HTTP headers & optional Bearer token authentication
- Pagination across multiple API pages
- Exponential backoff retries on rate limits (429) and transient 5xx errors
- Defensive JSON parsing and schema normalization
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from typing import Any

import requests

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.github.com"
DEFAULT_REPO = "pallets/flask"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
SEVERITY_SLA_HOURS = {"P1": 4.0, "P2": 24.0, "P3": 72.0}


class ApiClientError(RuntimeError):
    """Raised when an API request fails with a non-retryable error."""


def build_headers(api_token: str | None = None) -> dict[str, str]:
    """Build standard REST API headers with optional Bearer authentication."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "api-incident-sla-pipeline/1.0",
    }
    token = api_token if api_token is not None else os.getenv("API_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def request_with_retry(
    session: requests.Session,
    url: str,
    params: dict[str, Any],
    headers: dict[str, str],
    max_retries: int = 3,
    backoff_seconds: float = 1.0,
    timeout_seconds: float = 10.0,
) -> requests.Response:
    """Execute a GET request with exponential backoff for transient failures."""
    for attempt in range(max_retries + 1):
        try:
            response = session.get(
                url,
                params=params,
                headers=headers,
                timeout=timeout_seconds,
            )
        except requests.RequestException as exc:
            if attempt == max_retries:
                raise ApiClientError(f"Network error calling {url}: {exc}") from exc
            wait_time = backoff_seconds * (2**attempt)
            logger.warning("Request error (%s); retrying in %.1fs...", exc, wait_time)
            time.sleep(wait_time)
            continue

        if response.status_code == 200:
            return response

        if response.status_code in RETRYABLE_STATUS_CODES and attempt < max_retries:
            retry_after = response.headers.get("Retry-After")
            wait_time = (
                float(retry_after)
                if retry_after and retry_after.isdigit()
                else backoff_seconds * (2**attempt)
            )
            logger.warning(
                "HTTP %s from %s; retrying in %.1fs...",
                response.status_code,
                url,
                wait_time,
            )
            time.sleep(wait_time)
            continue

        raise ApiClientError(
            f"API request failed with HTTP {response.status_code}: {response.text[:200]}"
        )

    raise ApiClientError(f"Exhausted retries calling {url}")


def _parse_iso_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO-8601 UTC timestamp string (e.g. '2026-01-15T10:20:30Z')."""
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _infer_severity(labels: list[dict[str, Any]]) -> str:
    """Map issue labels to SaaS incident severity tiers (P1, P2, P3)."""
    label_names = " ".join(str(item.get("name", "")).lower() for item in labels)
    if any(keyword in label_names for keyword in ("critical", "security", "urgent", "blocker")):
        return "P1"
    if any(keyword in label_names for keyword in ("bug", "regression", "error")):
        return "P2"
    return "P3"


def normalize_incident(raw_issue: dict[str, Any], reference_time: datetime | None = None) -> dict[str, Any]:
    """Normalize a raw REST API issue payload into a structured SLA incident record."""
    created_dt = _parse_iso_timestamp(raw_issue.get("created_at"))
    closed_dt = _parse_iso_timestamp(raw_issue.get("closed_at"))
    now_dt = reference_time or datetime.now(timezone.utc)

    end_dt = closed_dt or now_dt
    resolution_hours = (
        round(max((end_dt - created_dt).total_seconds() / 3600.0, 0.0), 2)
        if created_dt
        else None
    )

    severity = _infer_severity(raw_issue.get("labels") or [])
    sla_target_hours = SEVERITY_SLA_HOURS[severity]
    sla_breached = bool(resolution_hours is not None and resolution_hours > sla_target_hours)

    user_obj = raw_issue.get("user") or {}
    return {
        "incident_id": raw_issue["number"],
        "title": str(raw_issue.get("title", "")).strip(),
        "state": raw_issue.get("state", "unknown"),
        "severity": severity,
        "sla_target_hours": sla_target_hours,
        "resolution_hours": resolution_hours,
        "sla_breached": sla_breached,
        "reporter": user_obj.get("login", "unknown"),
        "comments_count": int(raw_issue.get("comments", 0)),
        "created_at": raw_issue.get("created_at"),
        "closed_at": raw_issue.get("closed_at"),
        "html_url": raw_issue.get("html_url"),
    }


def fetch_incidents(
    repo: str = DEFAULT_REPO,
    max_pages: int = 2,
    per_page: int = 25,
    base_url: str = DEFAULT_BASE_URL,
    api_token: str | None = None,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """Fetch paginated issues from the REST API, skipping pull requests."""
    if max_pages < 1 or per_page < 1:
        raise ValueError("max_pages and per_page must be >= 1")

    own_session = session is None
    active_session = session or requests.Session()
    headers = build_headers(api_token)
    endpoint = f"{base_url.rstrip('/')}/repos/{repo}/issues"

    incidents: list[dict[str, Any]] = []
    try:
        for page in range(1, max_pages + 1):
            params = {"state": "all", "per_page": per_page, "page": page}
            response = request_with_retry(active_session, endpoint, params, headers)

            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining is not None:
                logger.info("Page %d fetched (rate-limit remaining: %s)", page, remaining)

            payload = response.json()
            if not payload:
                break

            for item in payload:
                # GitHub's /issues endpoint includes pull requests; skip them for true incidents.
                if "pull_request" in item:
                    continue
                incidents.append(normalize_incident(item))
    finally:
        if own_session:
            active_session.close()

    return incidents


def main() -> None:
    """Run a live Step 1 fetch and print a quick sample summary."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    incidents = fetch_incidents(max_pages=2, per_page=25)
    breached_count = sum(1 for item in incidents if item["sla_breached"])
    print(f"Fetched {len(incidents)} incidents | SLA breached: {breached_count}")
    for sample in incidents[:5]:
        print(
            f"  #{sample['incident_id']} [{sample['severity']}] "
            f"state={sample['state']} | hours={sample['resolution_hours']} | "
            f"{sample['title'][:60]}"
        )


if __name__ == "__main__":
    main()
