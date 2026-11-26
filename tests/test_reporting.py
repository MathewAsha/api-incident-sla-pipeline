"""Unit tests for SQL analytics queries and Pandas reporting."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.reporting import export_reports_to_csv, load_named_queries, run_analytics_reports
from src.storage import get_connection, init_db, upsert_incidents


class ReportingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = get_connection(":memory:")
        init_db(self.conn)
        upsert_incidents(
            self.conn,
            [
                {
                    "incident_id": 1,
                    "title": "Critical login down",
                    "state": "closed",
                    "severity": "P1",
                    "sla_target_hours": 4.0,
                    "resolution_hours": 10.0,
                    "sla_breached": True,
                    "reporter": "asha",
                    "comments_count": 4,
                    "created_at": "2026-11-01T00:00:00Z",
                    "closed_at": "2026-11-01T10:00:00Z",
                    "html_url": "https://example.com/1",
                },
                {
                    "incident_id": 2,
                    "title": "Minor typo",
                    "state": "closed",
                    "severity": "P3",
                    "sla_target_hours": 72.0,
                    "resolution_hours": 2.0,
                    "sla_breached": False,
                    "reporter": "asha",
                    "comments_count": 0,
                    "created_at": "2026-11-02T00:00:00Z",
                    "closed_at": "2026-11-02T02:00:00Z",
                    "html_url": "https://example.com/2",
                },
                {
                    "incident_id": 3,
                    "title": "Dashboard glitch",
                    "state": "closed",
                    "severity": "P3",
                    "sla_target_hours": 72.0,
                    "resolution_hours": 8.0,
                    "sla_breached": False,
                    "reporter": "sam",
                    "comments_count": 1,
                    "created_at": "2026-11-03T00:00:00Z",
                    "closed_at": "2026-11-03T08:00:00Z",
                    "html_url": "https://example.com/3",
                },
            ],
        )

    def tearDown(self) -> None:
        self.conn.close()

    def test_load_named_queries_finds_all_four_queries(self) -> None:
        queries = load_named_queries()
        self.assertEqual(
            set(queries.keys()),
            {
                "sla_summary_by_severity",
                "breached_incidents_detail",
                "ranked_incidents_by_severity",
                "reporter_workload",
            },
        )

    def test_run_analytics_reports_computes_join_cte_and_window_metrics(self) -> None:
        reports = run_analytics_reports(self.conn)

        summary = reports["sla_summary_by_severity"].set_index("severity")
        self.assertEqual(summary.loc["P1", "total_incidents"], 1)
        self.assertEqual(summary.loc["P1", "breach_rate_pct"], 100.0)
        self.assertEqual(summary.loc["P2", "total_incidents"], 0)

        breached = reports["breached_incidents_detail"]
        self.assertEqual(len(breached), 1)
        self.assertEqual(breached.iloc[0]["hours_over_sla"], 6.0)

        ranked = reports["ranked_incidents_by_severity"]
        p3_top = ranked[ranked["severity"] == "P3"].iloc[0]
        self.assertEqual(p3_top["incident_id"], 3)
        self.assertEqual(p3_top["slowest_rank_in_tier"], 1)
        self.assertEqual(p3_top["severity_avg_hours"], 5.0)

    def test_export_reports_to_csv_creates_files(self) -> None:
        reports = run_analytics_reports(self.conn)
        with tempfile.TemporaryDirectory() as tmp_dir:
            written = export_reports_to_csv(reports, output_dir=tmp_dir)
            self.assertEqual(len(written), 4)
            for path in written:
                self.assertTrue(Path(path).exists())


if __name__ == "__main__":
    unittest.main()
