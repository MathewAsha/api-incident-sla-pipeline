# Enterprise SaaS API Incident & SLA Analytics Pipeline

![Unit Tests](https://github.com/MathewAsha/api-incident-sla-pipeline/actions/workflows/tests.yml/badge.svg)

An end-to-end API integration and data analytics pipeline that ingests paginated REST API incident payloads, normalizes SLA compliance metrics, persists records to SQLite using idempotent UPSERTs, executes analytical SQL queries (JOINs, CTEs, Window Functions) via Pandas, and dispatches JSON webhook alerts for SLA breaches.

## Tech Stack
- **API Integration & Contracts:** Python (`requests`), REST (`GET`/`POST`), Bearer Auth, Pagination, Exponential Backoff Retries (`429`/`5xx`), OpenAPI 3.0 (`openapi.yaml`), Postman Collection with JS Test Assertions
- **Data & Analytics:** SQL (SQLite / PostgreSQL-compatible `LEFT JOIN`, CTEs, `ROW_NUMBER` / `DENSE_RANK` / `AVG OVER` Window Functions), Python (`pandas`), CSV Reporting
- **Quality & CI:** Python `unittest` (mocked HTTP sessions + in-memory SQLite) & GitHub Actions CI

## Project Structure
```text
api-incident-sla-pipeline/
├── .github/workflows/
│   └── tests.yml         # Automated GitHub Actions CI workflow
├── postman/
│   └── api-incident-sla-pipeline.postman_collection.json
├── sql/
│   └── analytics_queries.sql
├── src/
│   ├── __init__.py
│   ├── api_client.py     # Step 1: Paginated REST client, retries & SLA normalization
│   ├── storage.py        # Step 2A: SQLite schema (sla_policies + incidents) & UPSERTs
│   ├── reporting.py      # Step 2B: Pandas SQL runner & CSV report exporter
│   ├── notifier.py       # Step 3: Outbound JSON webhook alerts (with safe dry-run)
│   └── pipeline.py       # One-command CLI orchestrator (Extract -> Load -> Analyze -> Alert)
├── tests/
│   ├── test_api_client.py
│   ├── test_storage.py
│   ├── test_reporting.py
│   ├── test_notifier.py
│   └── test_pipeline.py
├── openapi.yaml          # OpenAPI 3.0 contract for the SLA breach webhook payload
├── requirements.txt
└── README.md
```

## Quick Start
```powershell
pip install -r requirements.txt

# 1. Run all unit tests (offline, mocked HTTP + in-memory SQLite)
python -m unittest discover -s tests -v

# 2. Run the full end-to-end pipeline in one command
python -m src.pipeline --repo pallets/flask --pages 2 --per-page 25
```

### Sample Output (`python -m src.pipeline`)
```text
Pipeline complete for pallets/flask
  Fetched & saved : 25 incidents
  SLA breaches    : 1
  Webhook status  : dry_run

SLA Summary by Severity:
severity               policy_description  sla_target_hours  total_incidents  breached_count  breach_rate_pct  avg_resolution_hours
      P1 Critical security or service outage              4.0                0               0              NaN                   NaN
      P2        Product bug or regression                 24.0                0               0              NaN                   NaN
      P3   General issue or minor defect                  72.0               25               1              4.0                 85.55
```

### Optional Environment Variables
- `API_TOKEN`: GitHub Personal Access Token sent as `Authorization: Bearer <token>` (increases rate limit from 60 to 5,000 req/hr).
- `WEBHOOK_URL`: Target webhook endpoint (e.g., Slack/Teams or `https://httpbin.org/post`) for live `POST` alerts.
