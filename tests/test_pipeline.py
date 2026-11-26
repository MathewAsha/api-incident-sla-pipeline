"""Unit tests for the end-to-end CLI pipeline orchestrator."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.pipeline import run_pipeline


class PipelineTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    @patch("src.pipeline.fetch_incidents")
    def test_run_pipeline_executes_all_stages(self, mock_fetch) -> None:
        mock_fetch.return_value = [
            {
                "incident_id": 901,
                "title": "Critical API outage",
                "state": "closed",
                "severity": "P1",
                "sla_target_hours": 4.0,
                "resolution_hours": 6.5,
                "sla_breached": True,
                "reporter": "asha",
                "comments_count": 2,
                "created_at": "2026-11-01T00:00:00Z",
                "closed_at": "2026-11-01T06:30:00Z",
                "html_url": "https://example.com/901",
            }
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "test.db"
            reports_dir = Path(tmp_dir) / "reports"
            result = run_pipeline(
                repo="example/repo",
                max_pages=1,
                per_page=10,
                db_path=db_path,
                reports_dir=reports_dir,
            )

            self.assertEqual(result["fetched_count"], 1)
            self.assertEqual(result["saved_count"], 1)
            self.assertEqual(result["breach_count"], 1)
            self.assertEqual(result["webhook_status"], "dry_run")
            self.assertTrue(db_path.exists())
            self.assertEqual(len(result["csv_files"]), 4)


if __name__ == "__main__":
    unittest.main()
