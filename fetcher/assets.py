"""
Asset downloader using the EDGAR filing index manifest.

Every filing exposes an index.json that lists all files in the package
with their type. We use this as the authoritative asset manifest rather
than parsing the HTML, which gives us a clean, type-aware list without
needing an HTML parser or URL resolver.
"""

import logging
from pathlib import Path

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

# In index.json, EDGAR uses icon filenames as the type discriminator:
#   "image2.gif" → image files (JPG, PNG, GIF, SVG, …)
#   "text.gif"   → everything else (HTML, XML, CSS, JS, …)
# We want images + CSS files only.
_IMAGE_TYPE = "image2.gif"


class _IndexItem(BaseModel):
    name: str
    type: str = ""


class _IndexDirectory(BaseModel):
    item: list[_IndexItem]


class _FilingIndex(BaseModel):
    directory: _IndexDirectory


def _is_renderable(item: _IndexItem) -> bool:
    return item.type == _IMAGE_TYPE or item.name.endswith(".css")


def download_filing_assets(client, filing_dir_url: str, output_dir: Path) -> None:
    """
    Fetch the filing's index.json, filter for renderable assets (images + CSS),
    and download any that are not already on disk.

    filing_dir_url must end with '/', e.g.:
      https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/
    """
    index_url = f"{filing_dir_url}index.json"

    response = client.get(index_url)
    try:
        index = _FilingIndex.model_validate(response.json())
    except ValidationError as exc:
        raise RuntimeError(f"Filing index at {index_url} failed validation: {exc}") from exc

    items = index.directory.item
    assets = [item for item in items if _is_renderable(item)]

    logger.info(
        "Filing index: %d total files, %d assets to ensure local (%s skipped)",
        len(items),
        len(assets),
        len(items) - len(assets),
    )

    for item in assets:
        dest = output_dir / item.name
        if dest.exists():
            logger.debug("Asset already on disk: %s", item.name)
            continue
        try:
            client.stream_to_file(f"{filing_dir_url}{item.name}", dest)
            logger.info("Downloaded asset: %s (%s)", item.name, item.type or "css")
        except Exception as exc:
            logger.warning("Could not download asset %s — %s", item.name, exc)
