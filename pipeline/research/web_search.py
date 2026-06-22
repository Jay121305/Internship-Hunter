"""Best-effort public web search for company research snippets."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pipeline.utils.text import normalize_whitespace, truncate


@dataclass(frozen=True)
class SearchResult:
    """A compact public search result."""

    title: str
    url: str
    snippet: str


class _TagStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:  # type: ignore[override]
        self.parts.append(data)


def _strip_tags(value: str) -> str:
    parser = _TagStripper()
    parser.feed(value or "")
    return normalize_whitespace(html.unescape(" ".join(parser.parts)))


def search_company(company_name: str, *, timeout: float = 12.0, max_results: int = 3) -> list[SearchResult]:
    """Search Bing HTML results and return compact snippets.

    Public search can be rate-limited or change markup; failures return an empty list.
    """

    query = f'"{company_name}" company careers interns freshers remote hybrid software data AI recruitment staffing BPO'
    url = "https://www.bing.com/search?" + urlencode({"q": query, "count": str(max_results)})
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 CompanyOutreachPipeline/0.1",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:  # nosec B310 - public search endpoint.
            text = response.read(500_000).decode("utf-8", errors="replace")
    except Exception:
        return []
    return _parse_bing_results(text, max_results=max_results)


def _parse_bing_results(text: str, *, max_results: int) -> list[SearchResult]:
    blocks = re.findall(r'<li class="b_algo".*?</li>', text, flags=re.IGNORECASE | re.DOTALL)
    results: list[SearchResult] = []
    for block in blocks:
        title_match = re.search(r"<h2.*?<a[^>]+href=\"([^\"]+)\"[^>]*>(.*?)</a>.*?</h2>", block, flags=re.IGNORECASE | re.DOTALL)
        if not title_match:
            continue
        href = html.unescape(title_match.group(1))
        title = _strip_tags(title_match.group(2))
        caption_match = re.search(r'<p[^>]*>(.*?)</p>', block, flags=re.IGNORECASE | re.DOTALL)
        snippet = _strip_tags(caption_match.group(1)) if caption_match else ""
        if title or snippet:
            results.append(SearchResult(title=truncate(title, 180), url=href, snippet=truncate(snippet, 700)))
        if len(results) >= max_results:
            break
    return results
