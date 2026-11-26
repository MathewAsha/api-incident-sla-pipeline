"""Unit tests for outbound SLA breach webhook notifications."""

from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

import requests

from src.notifier import WebhookError, build_breach_alert_payload, send_webhook_alert


class NotifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_breaches = [
            {
                "incident_id": 6146,
                "severity": "P3",
                "state": "open",
                "resolution_hours": 2091.33,
                "sla_target_hours": 72.0,
                "hours_over_sla": 2019.33,
                "reporter": "hoodmane",
                "title": "Add Cloudflare to Flask Hosting Platforms docs?",
            }
        ]

    def test_build_breach_alert_payload_formats_fields(self) -> None:
        payload = build_breach_alert_payload(self.sample_breaches)
        self.assertEqual(payload["event"], "sla_breach_alert")
        self.assertEqual(payload["breach_count"], 1)
        self.assertEqual(payload["incidents"][0]["incident_id"], 6146)

    def test_send_webhook_skips_when_zero_breaches(self) -> None:
        payload = build_breach_alert_payload([])
        result = send_webhook_alert(payload, webhook_url="https://hooks.example.com/test")
        self.assertEqual(result["status"], "skipped")

    @patch.dict(os.environ, {}, clear=True)
    def test_send_webhook_dry_run_without_url(self) -> None:
        payload = build_breach_alert_payload(self.sample_breaches)
        result = send_webhook_alert(payload)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(result["payload"]["breach_count"], 1)

    def test_send_webhook_posts_json_and_returns_sent(self) -> None:
        payload = build_breach_alert_payload(self.sample_breaches)
        session = MagicMock(spec=requests.Session)
        mock_resp = MagicMock(spec=requests.Response)
        mock_resp.status_code = 200
        session.post.return_value = mock_resp

        result = send_webhook_alert(
            payload,
            webhook_url="https://hooks.example.com/sla",
            session=session,
        )
        self.assertEqual(result, {"status": "sent", "status_code": 200})
        session.post.assert_called_once()

    def test_send_webhook_raises_on_http_error(self) -> None:
        payload = build_breach_alert_payload(self.sample_breaches)
        session = MagicMock(spec=requests.Session)
        mock_resp = MagicMock(spec=requests.Response)
        mock_resp.status_code = 500
        mock_resp.text = "Internal Server Error"
        session.post.return_value = mock_resp

        with self.assertRaises(WebhookError):
            send_webhook_alert(
                payload,
                webhook_url="https://hooks.example.com/sla",
                session=session,
            )


if __name__ == "__main__":
    unittest.main()
