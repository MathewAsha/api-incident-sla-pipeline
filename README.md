# Enterprise SaaS API Incident & SLA Analytics Pipeline

A hands-on API integration and data analytics pipeline that ingests paginated REST API incident payloads, normalizes SLA compliance metrics, persists records to SQLite using idempotent UPSERTs, executes analytical SQL queries (JOINs, CTEs, Window Functions) via Pandas, and dispatches JSON webhook alerts for SLA breaches.

## Tech Stack
- **API Integration:** Python (`requests`), REST APIs, Bearer Auth, Pagination, Exponential Backoff Retries, Outbound Webhooks, Postman
- **Data & Analytics:** SQL (SQLite / PostgreSQL-compatible JOINs, CTEs, Window Functions), Python (`pandas`), CSV Reporting
- **Testing:** Python `unittest` with mocked HTTP sessions and in-memory SQLite

## Project Structure
```text
api-incident-sla-pipeline/
├── postman/
│   └── api-incident-sla-pipeline.postman_collection.json
├── sql/
│   └── analytics_queries.sql
├── src/
│   ├── __init__.py
│   ├── api_client.py   # Step 1: Paginated REST client, retries & SLA normalization
│   ├── storage.py      # Step 2A: SQLite schema (sla_policies + incidents) & UPSERTs
│   ├── reporting.py    # Step 2B: Pandas SQL runner & CSV report exporter
│   └── notifier.py     # Step 3: Outbound JSON webhook alerts (with safe dry-run)
├── tests/
│   ├── test_api_client.py
│   ├── test_storage.py
│   ├── test_reporting.py
│   └── test_notifier.py
├── requirements.txt
└── README.md
```

## Quick Start
```powershell
pip install -r requirements.txt

# 1. Run all unit tests (offline, mocked HTTP + in-memory SQLite)
python -m unittest discover -s tests -v

# 2. Fetch live incidents and save/update SQLite database (data/incidents.db)
python -m src.storage

# 3. Run SQL analytics (JOINs, CTEs, Window Functions) and export CSV reports
python -m src.reporting

# 4. Preview or send SLA breach webhook alerts (dry-run if WEBHOOK_URL is unset)
python -m src.notifier
```

### Optional Environment Variables
- `API_TOKEN`: GitHub Personal Access Token sent as `Authorization: Bearer <token>` (increases rate limit from 60 to 5,000 req/hr).
- `WEBHOOK_URL`: Target webhook endpoint (e.g., Slack/Teams or `https://httpbin.org/post`) for live `POST` alerts.
