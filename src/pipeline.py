"""End-to-end CLI pipeline orchestrator: Extract -> Load -> Analyze -> Alert."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any

from src.api_client import DEFAULT_REPO, fetch_incidents
from src.notifier import build_breach_alert_payload, send_webhook_alert
from src.reporting import DEFAULT_REPORTS_DIR, export_reports_to_csv, run_analytics_reports
from src.storage import DEFAULT_DB_PATH, get_connection, init_db, upsert_incidents


def run_pipeline(
    repo: str = DEFAULT_REPO,
    max_pages: int = 2,
    per_page: int = 25,
    db_path: str | Path = DEFAULT_DB_PATH,
    reports_dir: str | Path = DEFAULT_REPORTS_DIR,
    webhook_url: str | None = None,
) -> dict[str, Any]:
    """Run all stages of the incident SLA pipeline and return a summary dict."""
    incidents = fetch_incidents(repo=repo, max_pages=max_pages, per_page=per_page)

    conn = get_connection(db_path)
    try:
        init_db(conn)
        saved_count = upsert_incidents(conn, incidents)
        reports = run_analytics_reports(conn)
    finally:
        conn.close()

    csv_paths = export_reports_to_csv(reports, output_dir=reports_dir)
    breached_records = reports["breached_incidents_detail"].to_dict(orient="records")
    payload = build_breach_alert_payload(breached_records)
    webhook_result = send_webhook_alert(payload, webhook_url=webhook_url)

    return {
        "repo": repo,
        "fetched_count": len(incidents),
        "saved_count": saved_count,
        "breach_count": len(breached_records),
        "csv_files": [str(p) for p in csv_paths],
        "webhook_status": webhook_result["status"],
        "summary_df": reports["sla_summary_by_severity"],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the REST API Incident & SLA Analytics Pipeline end-to-end."
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"GitHub owner/repo to ingest (default: {DEFAULT_REPO})",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=2,
        help="Number of API pages to fetch (default: 2)",
    )
    parser.add_argument(
        "--per-page",
        type=int,
        default=25,
        help="Items per API page (default: 25)",
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help=f"SQLite database path (default: {DEFAULT_DB_PATH})",
    )
    parser.add_argument(
        "--reports-dir",
        default=str(DEFAULT_REPORTS_DIR),
        help=f"Directory for exported CSV reports (default: {DEFAULT_REPORTS_DIR})",
    )
    return parser


def main() -> None:
    """Parse CLI arguments and run the full pipeline."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = _build_parser().parse_args()
    result = run_pipeline(
        repo=args.repo,
        max_pages=args.pages,
        per_page=args.per_page,
        db_path=args.db,
        reports_dir=args.reports_dir,
    )

    print(f"\nPipeline complete for {result['repo']}")
    print(f"  Fetched & saved : {result['saved_count']} incidents")
    print(f"  SLA breaches    : {result['breach_count']}")
    print(f"  Webhook status  : {result['webhook_status']}")
    print("\nSLA Summary by Severity:")
    print(result["summary_df"].to_string(index=False))


if __name__ == "__main__":
    main()
