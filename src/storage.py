"""SQLite storage layer for normalized SaaS incident and SLA records.

Creates two linked tables (`sla_policies` and `incidents`) and loads records
using idempotent UPSERTs so re-running the pipeline never creates duplicates.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.api_client import SEVERITY_SLA_HOURS, fetch_incidents

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path("data/incidents.db")

POLICY_DESCRIPTIONS = {
    "P1": "Critical security or service outage",
    "P2": "Product bug or regression",
    "P3": "General issue or minor defect",
}


def get_connection(db_path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with foreign-key enforcement enabled."""
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables if missing and seed the SLA policy lookup table."""
    with conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sla_policies (
                severity TEXT PRIMARY KEY,
                sla_target_hours REAL NOT NULL,
                description TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                state TEXT NOT NULL,
                severity TEXT NOT NULL,
                sla_target_hours REAL NOT NULL,
                resolution_hours REAL,
                sla_breached INTEGER NOT NULL,
                reporter TEXT NOT NULL,
                comments_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT,
                closed_at TEXT,
                html_url TEXT,
                ingested_at TEXT NOT NULL,
                FOREIGN KEY (severity) REFERENCES sla_policies (severity)
            );
            """
        )
        policy_rows = [
            (
                severity,
                target_hours,
                POLICY_DESCRIPTIONS.get(severity, "Standard incident SLA"),
            )
            for severity, target_hours in SEVERITY_SLA_HOURS.items()
        ]
        conn.executemany(
            """
            INSERT INTO sla_policies (severity, sla_target_hours, description)
            VALUES (?, ?, ?)
            ON CONFLICT(severity) DO UPDATE SET
                sla_target_hours = excluded.sla_target_hours,
                description = excluded.description;
            """,
            policy_rows,
        )


def upsert_incidents(conn: sqlite3.Connection, incidents: list[dict[str, Any]]) -> int:
    """Insert new incidents or update existing ones by incident_id."""
    if not incidents:
        return 0

    now_iso = datetime.now(timezone.utc).isoformat()
    rows = [
        (
            int(item["incident_id"]),
            str(item.get("title", "")),
            str(item.get("state", "unknown")),
            str(item.get("severity", "P3")),
            float(item["sla_target_hours"]),
            item.get("resolution_hours"),
            int(bool(item.get("sla_breached", False))),
            str(item.get("reporter", "unknown")),
            int(item.get("comments_count", 0)),
            item.get("created_at"),
            item.get("closed_at"),
            item.get("html_url"),
            now_iso,
        )
        for item in incidents
    ]

    with conn:
        conn.executemany(
            """
            INSERT INTO incidents (
                incident_id, title, state, severity, sla_target_hours,
                resolution_hours, sla_breached, reporter, comments_count,
                created_at, closed_at, html_url, ingested_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(incident_id) DO UPDATE SET
                title = excluded.title,
                state = excluded.state,
                severity = excluded.severity,
                sla_target_hours = excluded.sla_target_hours,
                resolution_hours = excluded.resolution_hours,
                sla_breached = excluded.sla_breached,
                reporter = excluded.reporter,
                comments_count = excluded.comments_count,
                created_at = excluded.created_at,
                closed_at = excluded.closed_at,
                html_url = excluded.html_url,
                ingested_at = excluded.ingested_at;
            """,
            rows,
        )
    return len(rows)


def main() -> None:
    """Fetch incidents from the API and store them in the local SQLite database."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    incidents = fetch_incidents(max_pages=2, per_page=25)
    conn = get_connection()
    try:
        init_db(conn)
        saved_count = upsert_incidents(conn, incidents)
        total_in_db = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
    finally:
        conn.close()

    print(f"Saved/updated {saved_count} incidents -> {DEFAULT_DB_PATH}")
    print(f"Total incidents currently in database: {total_in_db}")


if __name__ == "__main__":
    main()
