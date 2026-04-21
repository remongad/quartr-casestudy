# SEC 10-K Ingestion Service — Quartr Data Automation Assignment

Fetches the latest annual 10-K report for six companies from the SEC EDGAR API, downloads all filing assets (images, CSS), and renders each report to PDF. Built as the foundation for a service that fetches documents and exposes them to other teams at Quartr.

**Companies covered:** Apple · Meta · Alphabet · Amazon · Netflix · Goldman Sachs

---

## Architecture

```
[Airflow daily schedule]
        │
        ▼
  fetch_{ticker}                       (one task per company)
  ├── EDGAR submissions API  →  latest 10-K accession number
  ├── Stream HTML to disk              (idempotent by accession number)
  ├── EDGAR index.json       →  image + CSS asset manifest
  └── Download assets locally          (idempotent, flat layout)
        │
        ▼
  render_pdf_{ticker}                  (downstream of fetch)
  └── WeasyPrint HTML → PDF            (resolves assets from local disk)
```

Each company runs as an independent Airflow task pair — a failure for one ticker does not affect the others. Both tasks are idempotent: re-runs skip files already on disk (keyed by accession number).

### Key components

| Path | Role |
|---|---|
| `fetcher/config.py` | Company registry (CIK, ticker) and SEC client settings |
| `fetcher/sec_client.py` | HTTP client: User-Agent enforcement, rate limiting (≤10 req/s), retry with backoff |
| `fetcher/models.py` | Pydantic models for EDGAR submissions API response validation |
| `fetcher/fetcher.py` | Core fetch logic: EDGAR lookup → HTML stream → asset download |
| `fetcher/assets.py` | Asset downloader using the filing's `index.json` manifest |
| `fetcher/pdf_converter.py` | WeasyPrint HTML→PDF renderer with atomic write |
| `dags/sec_10k_dag.py` | Airflow DAG: one fetch + one PDF task per company |
| `Dockerfile` | Custom Airflow image with WeasyPrint system dependencies |
| `docker-compose.yml` | Airflow 2.9 stack: LocalExecutor + Postgres metadata DB |

---

## Prerequisites

- Docker Desktop (Mac/Windows) or Docker Engine + Compose plugin (Linux)
- 4 GB RAM allocated to Docker (WeasyPrint is memory-intensive for large 10-Ks)
- Ports `8080` (Airflow UI) and `5432` (Postgres) available

---

## Running with Docker Compose

### 1. Clone and enter the repo

```bash
git clone <repo-url>
cd quartr-casestudy
```

### 2. Build the image and start the stack

The custom image installs WeasyPrint and its system dependencies (Pango, Cairo).

```bash
docker compose up -d
```

This runs the one-time DB init (`airflow-init`) automatically before starting the webserver and scheduler.

### 3. Open the Airflow UI

```
http://localhost:8080
```

Login: `admin` / `admin`

### 4. Enable and trigger the DAG

1. Find `sec_10k_ingestion` in the DAG list
2. Toggle it **on** (paused by default)
3. Click **Trigger DAG** to run immediately, or wait for the daily schedule

Output files land in `./output/` on the host (mounted volume):

```
output/
  apple_0000320193-25-000079.html
  apple_0000320193-25-000079.pdf
  aapl-20250927_g1.jpg
  aapl-20250927_g2.jpg
  report.css
  ...
```

### 5. Tear down

```bash
docker compose down -v   # -v removes the Postgres volume (clears Airflow metadata)
```

---

## Running the fetcher standalone (no Docker)

Useful for local testing or one-off backfills.

```bash
pip install -r requirements.txt
OUTPUT_DIR=./output python -m fetcher.fetcher
```

This fetches all six companies and prints a result summary. PDF rendering is not included in the standalone mode — it requires WeasyPrint's system dependencies.

---

## SEC API rate limits

The SEC enforces a maximum of **10 requests per second** and requires a descriptive `User-Agent` header identifying the application and a contact email. The `SECClient` class handles both automatically. The `User-Agent` is set in `fetcher/config.py`.

Reference: [SEC EDGAR API documentation](https://www.sec.gov/developer)

---

## Development notes

**Adding a company:** add a `Company` entry to `COMPANIES` in `fetcher/config.py`. The CIK can be found via the [EDGAR company search](https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany).

**Idempotency key:** files are named `{company}_{accession_number}.html/pdf`. The accession number is SEC's own unique identifier per filing — re-running never re-downloads an existing report.

**Asset discovery:** rather than parsing the HTML for `<img>` tags, the service fetches each filing's `index.json` manifest and filters for `image2.gif`-typed entries (EDGAR's type discriminator for graphics) plus `.css` files. This gives an authoritative asset list without HTML parsing.
