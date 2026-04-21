"""
DAG: sec_10k_ingestion

For each tracked company:
  fetch_{ticker}  →  render_pdf_{ticker}

fetch: checks SEC EDGAR for the latest 10-K and streams it to disk as HTML.
render_pdf: converts the HTML to PDF via WeasyPrint (runs only if fetch succeeds).

Both tasks are idempotent — re-runs skip already-completed files.
"""

import os
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.python import PythonOperator

# /opt/airflow/src is on PYTHONPATH via docker-compose
from fetcher.config import COMPANIES, USER_AGENT, RATE_LIMIT_DELAY_SECONDS
from fetcher.sec_client import SECClient
from fetcher.fetcher import fetch_company
from fetcher.pdf_converter import html_to_pdf

OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "/opt/airflow/output")

default_args = {
    "owner": "data-automation",
    "retries": 3,
    "retry_delay": timedelta(minutes=10),
    "retry_exponential_backoff": True,
    "email_on_failure": False,
}


def _fetch_task(company_name: str, **_context) -> dict:
    company = next(c for c in COMPANIES if c.name == company_name)
    client = SECClient(user_agent=USER_AGENT, rate_limit_delay=RATE_LIMIT_DELAY_SECONDS)
    return fetch_company(client, company, Path(OUTPUT_DIR))


def _render_pdf_task(company_name: str, fetch_task_id: str, **context) -> str:
    result = context["ti"].xcom_pull(task_ids=fetch_task_id)
    if not result:
        raise ValueError(f"fetch task '{fetch_task_id}' produced no output")
    return str(html_to_pdf(Path(result["html_path"]), base_url=result["base_url"]))


with DAG(
    dag_id="sec_10k_ingestion",
    default_args=default_args,
    description="Daily fetch + PDF render of latest SEC 10-K filings",
    schedule="@daily",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["sec", "10-k", "data-automation"],
) as dag:

    for company in COMPANIES:
        ticker = company.ticker.lower()

        fetch_task = PythonOperator(
            task_id=f"fetch_{ticker}",
            python_callable=_fetch_task,
            op_kwargs={"company_name": company.name},
        )

        pdf_task = PythonOperator(
            task_id=f"render_pdf_{ticker}",
            python_callable=_render_pdf_task,
            op_kwargs={
                "company_name": company.name,
                "fetch_task_id": f"fetch_{ticker}",
            },
        )

        fetch_task >> pdf_task
