"""Unit tests for SQLite storage and idempotent UPSERT behavior."""

from __future__ import annotations

import unittest

from src.storage import get_connection, init_db, upsert_incidents


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = get_connection(":memory:")
        init_db(self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def test_init_db_seeds_sla_policies(self) -> None:
        rows = self.conn.execute(
            "SELECT severity, sla_target_hours FROM sla_policies ORDER BY severity"
        ).fetchall()
        result = {row["severity"]: row["sla_target_hours"] for row in rows}
        self.assertEqual(result, {"P1": 4.0, "P2": 24.0, "P3": 72.0})

    def test_upsert_incidents_updates_without_creating_duplicates(self) -> None:
        sample = [
            {
                "incident_id": 500,
                "title": "API timeout",
                "state": "open",
                "severity": "P1",
                "sla_target_hours": 4.0,
                "resolution_hours": 2.5,
                "sla_breached": False,
                "reporter": "asha",
                "comments_count": 1,
                "created_at": "2026-11-01T00:00:00Z",
                "closed_at": None,
                "html_url": "https://example.com/500",
            }
        ]
        upsert_incidents(self.conn, sample)

        # Update the same incident_id as closed and breached.
        sample[0]["state"] = "closed"
        sample[0]["resolution_hours"] = 6.0
        sample[0]["sla_breached"] = True
        upsert_incidents(self.conn, sample)

        count = self.conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        row = self.conn.execute(
            "SELECT state, resolution_hours, sla_breached FROM incidents WHERE incident_id = 500"
        ).fetchone()
        self.assertEqual(count, 1)
        self.assertEqual(row["state"], "closed")
        self.assertEqual(row["resolution_hours"], 6.0)
        self.assertEqual(row["sla_breached"], 1)


if __name__ == "__main__":
    unittest.main()
