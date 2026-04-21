import time
import logging
from pathlib import Path
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class SECClient:
    """
    HTTP client for SEC EDGAR with:
    - Mandatory User-Agent header (SEC requirement)
    - Rate limiting to stay under 10 req/s
    - Automatic retry with exponential backoff on transient errors
    """

    def __init__(self, user_agent: str, rate_limit_delay: float = 0.15):
        self.rate_limit_delay = rate_limit_delay
        self._last_request_time = 0.0
        self.session = self._build_session(user_agent)

    def _build_session(self, user_agent: str) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=1.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip"})
        return session

    def get(self, url: str) -> requests.Response:
        self._throttle()
        logger.debug("GET %s", url)
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        return response

    def stream_to_file(self, url: str, dest: Path, chunk_size: int = 65_536) -> int:
        """
        Stream response bytes directly to disk without buffering in memory.
        Writes to a .tmp file first, then atomically renames to dest on success.
        This prevents a partial download from passing the idempotency check.
        Returns total bytes written.
        """
        self._throttle()
        logger.debug("STREAM %s -> %s", url, dest)
        tmp = dest.with_suffix(".tmp")
        try:
            with self.session.get(url, stream=True, timeout=60) as response:
                response.raise_for_status()
                total = 0
                with tmp.open("wb") as fh:
                    for chunk in response.iter_content(chunk_size=chunk_size):
                        fh.write(chunk)
                        total += len(chunk)
            tmp.rename(dest)
            return total
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        self._last_request_time = time.monotonic()
