"""
SEC 10-K fetcher.

Resolves the latest 10-K filing for each company via EDGAR submissions API,
downloads the primary HTML document, and persists it to disk.

Idempotency: files are named by accession number — re-runs skip already-saved reports.
"""

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from .assets import download_filing_assets
from .config import COMPANIES, SEC_ARCHIVES_URL, SEC_BASE_URL, USER_AGENT, RATE_LIMIT_DELAY_SECONDS, Company
from .models import SubmissionsResponse
from .sec_client import SECClient

logger = logging.getLogger(__name__)


@dataclass
class FilingMeta:
    company: Company
    accession_number: str   # e.g. "0000320193-24-000123"
    filing_date: str
    primary_document: str   # e.g. "aapl-20240928.htm"

    @property
    def accession_no_dashes(self) -> str:
        return self.accession_number.replace("-", "")


def _get_latest_10k(client: SECClient, company: Company) -> Optional[FilingMeta]:
    """
    Fetch submission history from EDGAR and return metadata for the latest 10-K.

    Validates the response shape with Pydantic before touching any data —
    raises ValidationError early if EDGAR changes its schema.
    """
    cik_numeric = company.cik.lstrip("0")
    cik_padded = cik_numeric.zfill(10)
    url = f"{SEC_BASE_URL}/submissions/CIK{cik_padded}.json"

    response = client.get(url)

    try:
        submissions = SubmissionsResponse.model_validate(response.json())
    except ValidationError as exc:
        raise RuntimeError(
            f"EDGAR submissions response for {company.name} failed validation: {exc}"
        ) from exc

    for record in submissions.filings.recent.to_records():
        if record.form == "10-K":
            return FilingMeta(
                company=company,
                accession_number=record.accession_number,
                filing_date=record.filing_date,
                primary_document=record.primary_document,
            )

    # EDGAR keeps only ~1000 recent filings inline; older ones are paginated in
    # filings.files — unlikely for these large-cap companies but worth noting.
    logger.warning("%s: no 10-K found in recent submissions", company.name)
    return None


def fetch_company(client: SECClient, company: Company, output_dir: Path) -> dict[str, str]:
    """
    Fetch and save the latest 10-K HTML for a single company.

    Returns {"html_path": ..., "base_url": ...}.
    base_url is the EDGAR filing directory URL — needed by the PDF renderer
    so WeasyPrint can resolve relative asset paths (images, CSS) against
    SEC's servers rather than the local filesystem.
    """
    filing = _get_latest_10k(client, company)
    if not filing:
        raise RuntimeError(f"No 10-K filing found for {company.name}")

    logger.info(
        "%s: latest 10-K filed %s (accession: %s)",
        company.name,
        filing.filing_date,
        filing.accession_number,
    )

    cik_numeric = filing.company.cik.lstrip("0")
    filing_dir_url = f"{SEC_ARCHIVES_URL}/{cik_numeric}/{filing.accession_no_dashes}/"

    safe_name = company.name.lower().replace(" ", "_")
    filename = f"{safe_name}_{filing.accession_number}.html"
    file_path = output_dir / filename

    if file_path.exists():
        logger.info("%s: already on disk at %s — skipping download", company.name, file_path)
    else:
        doc_url = f"{filing_dir_url}{filing.primary_document}"
        bytes_written = client.stream_to_file(doc_url, file_path)
        logger.info("%s: saved %.1f KB to %s", company.name, bytes_written / 1024, file_path)

    # Download assets (images, CSS) from the filing index so WeasyPrint renders offline.
    # Run even on skip — a previous interrupted run may have left assets missing.
    download_filing_assets(client, filing_dir_url, output_dir)

    # base_url points to the local output directory so WeasyPrint resolves
    # all relative asset paths against the filesystem, not the network.
    return {"html_path": str(file_path), "base_url": output_dir.as_uri() + "/"}


def run(output_dir: str) -> dict[str, dict | str]:
    """
    Fetch all companies. Returns {company_name: {"html_path": ..., "base_url": ...} | "ERROR: ..."}.
    Failures are isolated per-company — one bad filing does not abort the batch.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    client = SECClient(user_agent=USER_AGENT, rate_limit_delay=RATE_LIMIT_DELAY_SECONDS)
    results: dict[str, dict | str] = {}

    for company in COMPANIES:
        try:
            results[company.name] = fetch_company(client, company, out)
        except Exception as exc:
            logger.error("%s: failed — %s", company.name, exc)
            results[company.name] = f"ERROR: {exc}"

    return results


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    )
    output_dir = os.environ.get("OUTPUT_DIR", "./output")
    results = run(output_dir)

    print("\n=== Results ===")
    for name, result in results.items():
        if isinstance(result, dict):
            print(f"  [OK]   {name}: {result['html_path']}")
        else:
            print(f"  [FAIL] {name}: {result}")
