"""Unit tests for the REST API incident client."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import requests

from src.api_client import (
    ApiClientError,
    build_headers,
    fetch_incidents,
    normalize_incident,
    request_with_retry,
)


def _mock_response(status_code: int, json_data=None, headers=None, text: str = "") -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data if json_data is not None else []
    resp.headers = headers or {}
    resp.text = text
    return resp


class ApiClientTests(unittest.TestCase):
    def test_build_headers_includes_bearer_when_token_provided(self) -> None:
        headers = build_headers(api_token="secret-token")
        self.assertEqual(headers["Authorization"], "Bearer secret-token")

    def test_normalize_incident_computes_severity_and_sla(self) -> None:
        raw = {
            "number": 101,
            "title": "  Payment webhook timeout  ",
            "state": "closed",
            "labels": [{"name": "bug"}],
            "user": {"login": "alice"},
            "comments": 3,
            "created_at": "2026-11-01T10:00:00Z",
            "closed_at": "2026-11-03T10:00:00Z",
            "html_url": "https://example.com/issues/101",
        }
        record = normalize_incident(raw)
        self.assertEqual(record["severity"], "P2")
        self.assertEqual(record["resolution_hours"], 48.0)
        self.assertTrue(record["sla_breached"])
        self.assertEqual(record["title"], "Payment webhook timeout")

    def test_normalize_open_incident_uses_reference_time(self) -> None:
        raw = {
            "number": 102,
            "title": "Critical auth outage",
            "state": "open",
            "labels": [{"name": "critical"}],
            "user": {"login": "bob"},
            "comments": 1,
            "created_at": "2026-11-01T10:00:00Z",
            "closed_at": None,
        }
        ref = datetime(2026, 11, 1, 12, 0, 0, tzinfo=timezone.utc)
        record = normalize_incident(raw, reference_time=ref)
        self.assertEqual(record["severity"], "P1")
        self.assertEqual(record["resolution_hours"], 2.0)
        self.assertFalse(record["sla_breached"])

    @patch("src.api_client.time.sleep", return_value=None)
    def test_request_with_retry_recovers_from_429(self, _mock_sleep: MagicMock) -> None:
        session = MagicMock(spec=requests.Session)
        session.get.side_effect = [
            _mock_response(429, headers={"Retry-After": "1"}, text="rate limited"),
            _mock_response(200, json_data=[{"ok": True}]),
        ]
        resp = request_with_retry(session, "https://api.example.com", {}, {})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(session.get.call_count, 2)

    def test_request_with_retry_raises_on_401(self) -> None:
        session = MagicMock(spec=requests.Session)
        session.get.return_value = _mock_response(401, text="Unauthorized")
        with self.assertRaises(ApiClientError):
            request_with_retry(session, "https://api.example.com", {}, {})

    def test_fetch_incidents_paginates_and_skips_pull_requests(self) -> None:
        session = MagicMock(spec=requests.Session)
        session.get.side_effect = [
            _mock_response(
                200,
                json_data=[
                    {
                        "number": 1,
                        "title": "Real issue",
                        "state": "open",
                        "labels": [],
                        "created_at": "2026-11-01T00:00:00Z",
                    },
                    {
                        "number": 2,
                        "title": "PR item",
                        "pull_request": {"url": "https://example.com/pr/2"},
                        "created_at": "2026-11-01T00:00:00Z",
                    },
                ],
            ),
            _mock_response(200, json_data=[]),
        ]
        incidents = fetch_incidents(max_pages=2, per_page=10, session=session)
        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["incident_id"], 1)


if __name__ == "__main__":
    unittest.main()
