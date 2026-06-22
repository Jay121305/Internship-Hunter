"""HTTP fetching for company-provided URLs."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pipeline.utils.validation import ensure_http_url

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class FetchedPage:
    """Fetched URL content."""

    url: str
    status_code: int
    text: str
    content_type: str = ""


class FetchError(RuntimeError):
    """Raised when a URL cannot be fetched."""


def fetch_url(url: str, *, timeout: float = 12.0, user_agent: str = "CompanyOutreachPipeline/0.1") -> FetchedPage:
    """Fetch a URL using httpx when installed, otherwise urllib."""

    normalized_url = ensure_http_url(url)
    if not normalized_url:
        raise FetchError(f"Malformed URL: {url}")
    try:
        import httpx  # type: ignore[import-not-found]

        with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": user_agent}) as client:
            response = client.get(normalized_url)
            response.raise_for_status()
            return FetchedPage(
                url=str(response.url),
                status_code=response.status_code,
                text=response.text,
                content_type=response.headers.get("content-type", ""),
            )
    except ImportError:
        request = Request(normalized_url, headers={"User-Agent": user_agent})
        try:
            with urlopen(request, timeout=timeout) as response:  # nosec B310 - user-provided public URLs are expected.
                body = response.read(2_000_000)
                content_type = response.headers.get("content-type", "")
                charset = response.headers.get_content_charset() or "utf-8"
                text = body.decode(charset, errors="replace")
                return FetchedPage(url=response.url, status_code=response.status, text=text, content_type=content_type)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise FetchError(str(exc)) from exc
    except Exception as exc:
        LOGGER.debug("Fetch failed for %s: %s", normalized_url, exc)
        raise FetchError(str(exc)) from exc
