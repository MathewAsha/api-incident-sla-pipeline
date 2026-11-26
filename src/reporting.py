"""Pandas reporting module powered by named SQL queries in sql/analytics_queries.sql."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from src.storage import DEFAULT_DB_PATH, get_connection

DEFAULT_SQL_PATH = Path("sql/analytics_queries.sql")
DEFAULT_REPORTS_DIR = Path("reports")


def load_named_queries(sql_path: str | Path = DEFAULT_SQL_PATH) -> dict[str, str]:
    """Parse `-- name: <query_name>` sections from a .sql file into a dict."""
    text = Path(sql_path).read_text(encoding="utf-8")
    queries: dict[str, str] = {}
    current_name: str | None = None
    buffer: list[str] = []

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("-- name:"):
            if current_name and buffer:
                queries[current_name] = "\n".join(buffer).strip()
            current_name = stripped.split(":", 1)[1].strip()
            buffer = []
        elif current_name is not None:
            buffer.append(line)

    if current_name and buffer:
        queries[current_name] = "\n".join(buffer).strip()

    return queries


def run_analytics_reports(
    conn: sqlite3.Connection,
    sql_path: str | Path = DEFAULT_SQL_PATH,
) -> dict[str, pd.DataFrame]:
    """Execute every named SQL query and return DataFrames keyed by query name."""
    queries = load_named_queries(sql_path)
    return {
        name: pd.read_sql_query(query, conn)
        for name, query in queries.items()
    }


def export_reports_to_csv(
    reports: dict[str, pd.DataFrame],
    output_dir: str | Path = DEFAULT_REPORTS_DIR,
) -> list[Path]:
    """Write each DataFrame report to a CSV file inside output_dir."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, df in reports.items():
        file_path = out_path / f"{name}.csv"
        df.to_csv(file_path, index=False)
        written.append(file_path)
    return written


def main() -> None:
    """Run all analytics SQL queries against the local DB and print/export reports."""
    if not DEFAULT_DB_PATH.exists():
        raise SystemExit(
            f"Database not found at {DEFAULT_DB_PATH}. Run `python -m src.storage` first."
        )

    conn = get_connection(DEFAULT_DB_PATH)
    try:
        reports = run_analytics_reports(conn)
    finally:
        conn.close()

    csv_files = export_reports_to_csv(reports)

    print("=== 1. SLA Summary by Severity (JOIN + GROUP BY) ===")
    print(reports["sla_summary_by_severity"].to_string(index=False))

    print("\n=== 2. Breached Incidents Detail (CTE) ===")
    breached_df = reports["breached_incidents_detail"]
    if breached_df.empty:
        print("No SLA breaches found.")
    else:
        print(breached_df.to_string(index=False))

    print("\n=== 3. Top 5 Slowest Incidents Ranked Within Tier (Window Function) ===")
    print(reports["ranked_incidents_by_severity"].head(5).to_string(index=False))

    print("\n=== 4. Top 5 Reporters by Volume (DENSE_RANK Window Function) ===")
    print(reports["reporter_workload"].head(5).to_string(index=False))

    print("\nExported CSV reports:")
    for path in csv_files:
        print(f"  - {path}")


if __name__ == "__main__":
    main()
