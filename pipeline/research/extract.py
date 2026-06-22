"""HTML and text extraction helpers for research evidence."""

from __future__ import annotations

import re
from html.parser import HTMLParser

from pipeline.utils.text import normalize_whitespace, truncate

RELEVANT_KEYWORDS = (
    "intern",
    "internship",
    "fresher",
    "graduate",
    "entry level",
    "remote",
    "hybrid",
    "careers",
    "jobs",
    "hiring",
    "software",
    "engineer",
    "developer",
    "data",
    "analytics",
    "machine learning",
    "artificial intelligence",
    "ai",
    "saas",
    "platform",
    "product",
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip_depth = 0
        self.title_parts: list[str] = []
        self.in_title = False

    def handle_starttag(self, tag: str, attrs) -> None:  # type: ignore[override]
        tag = tag.lower()
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip_depth += 1
        if tag == "title":
            self.in_title = True

    def handle_endtag(self, tag: str) -> None:  # type: ignore[override]
        tag = tag.lower()
        if tag in {"script", "style", "noscript", "svg"} and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title":
            self.in_title = False
        if tag in {"p", "div", "li", "br", "h1", "h2", "h3"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:  # type: ignore[override]
        if self.skip_depth:
            return
        if self.in_title:
            self.title_parts.append(data)
        self.parts.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    """Extract visible text and page title from HTML."""

    parser = _TextExtractor()
    parser.feed(html or "")
    title = normalize_whitespace(" ".join(parser.title_parts))
    text = normalize_whitespace(" ".join(parser.parts))
    return text, title


def select_relevant_snippets(text: str, company_name: str, *, max_snippets: int = 5) -> list[str]:
    """Select compact snippets around hiring and company-fit signals."""

    text = normalize_whitespace(text)
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text)
    selected: list[str] = []
    company_tokens = {token for token in re.split(r"\W+", company_name.lower()) if len(token) > 2}
    for sentence in sentences:
        lower = sentence.lower()
        has_keyword = any(keyword in lower for keyword in RELEVANT_KEYWORDS)
        has_company = any(token in lower for token in company_tokens)
        if has_keyword or has_company:
            selected.append(truncate(sentence, 500))
        if len(selected) >= max_snippets:
            break
    if not selected:
        selected.append(truncate(text, 500))
    return selected


def extract_signal_lists(text: str) -> tuple[list[str], list[str], list[str]]:
    """Extract high-level hiring, remote, and tech focus signal phrases."""

    lower = text.lower()
    hiring: list[str] = []
    remote: list[str] = []
    tech: list[str] = []
    for keyword in ("intern", "internship", "fresher", "graduate", "entry level", "hiring", "careers"):
        if keyword in lower:
            hiring.append(keyword)
    for keyword in ("remote", "hybrid", "work from home", "distributed"):
        if keyword in lower:
            remote.append(keyword)
    for keyword in (
        "software",
        "developer",
        "data",
        "analytics",
        "machine learning",
        "artificial intelligence",
        "ai",
        "saas",
        "cloud",
        "platform",
        "api",
    ):
        if keyword in lower:
            tech.append(keyword)
    return sorted(set(hiring)), sorted(set(remote)), sorted(set(tech))
