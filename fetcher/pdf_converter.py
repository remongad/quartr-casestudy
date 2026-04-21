import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def html_to_pdf(html_path: Path, base_url: str) -> Path:
    """
    Render a downloaded HTML filing to PDF using WeasyPrint.

    base_url must be the EDGAR filing directory URL (e.g.
    https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/).
    WeasyPrint resolves relative asset paths (images, CSS) against this URL,
    so they are fetched from SEC's servers rather than the local filesystem.

    - Idempotent: skips if the PDF already exists alongside the HTML.
    - Atomic write: renders to .tmp then renames on success.
    - Returns the path of the written (or already-existing) PDF.
    """
    import weasyprint  # lazy import — heavy module, only load when task runs

    pdf_path = html_path.with_suffix(".pdf")

    if pdf_path.exists():
        logger.info("PDF already exists at %s — skipping render", pdf_path)
        return pdf_path

    logger.info("Rendering %s -> %s (base_url=%s)", html_path.name, pdf_path.name, base_url)

    tmp = pdf_path.with_suffix(".tmp")
    try:
        weasyprint.HTML(filename=str(html_path), base_url=base_url).write_pdf(str(tmp))
        tmp.rename(pdf_path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise

    logger.info("PDF written: %.1f KB", pdf_path.stat().st_size / 1024)
    return pdf_path
