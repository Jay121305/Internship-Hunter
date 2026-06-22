"""Company research orchestration."""

from __future__ import annotations

import logging
import time
from collections import OrderedDict

from pipeline.config import ResearchSettings
from pipeline.models import InputContact, ResearchEvidence, SourceEvidence
from pipeline.research.cache import ResearchCache
from pipeline.research.extract import extract_signal_lists, html_to_text, select_relevant_snippets
from pipeline.research.fetch import FetchError, FetchedPage, fetch_url
from pipeline.research.web_search import search_company
from pipeline.utils.text import slugify_company_name, truncate

LOGGER = logging.getLogger(__name__)


class CompanyResearcher:
    """Collect and cache evidence from input notes and optional URLs."""

    def __init__(self, settings: ResearchSettings, *, dry_run: bool = False):
        self.settings = settings
        self.dry_run = dry_run
        self.cache = ResearchCache(settings.cache_path)

    def research(self, company_name: str, contacts: list[InputContact], *, refresh: bool = False) -> ResearchEvidence:
        """Research a single company and return structured evidence."""

        canonical = slugify_company_name(company_name)
        if not refresh:
            cached = self.cache.get(canonical)
            if cached:
                return cached

        snippets: list[SourceEvidence] = []
        source_urls: "OrderedDict[str, None]" = OrderedDict()
        self._add_input_evidence(company_name, contacts, snippets, source_urls)

        urls = list(source_urls.keys())
        if self.settings.fetch_web and not self.dry_run:
            self._add_search_evidence(company_name, snippets, source_urls)
            for url in urls[: self.settings.max_pages_per_company]:
                time.sleep(max(self.settings.rate_limit_seconds, 0.0))
                try:
                    page = self._fetch_with_retries(url)
                except FetchError as exc:
                    snippets.append(
                        SourceEvidence(
                            url=url,
                            source_type="fetch_error",
                            snippet=f"Unable to fetch provided URL after retries: {exc}",
                            confidence=0.1,
                        )
                    )
                    continue
                text, title = html_to_text(page.text)
                for snippet in select_relevant_snippets(text, company_name):
                    snippets.append(
                        SourceEvidence(
                            url=page.url,
                            title=title,
                            source_type="web_page",
                            snippet=snippet,
                            confidence=0.65,
                        )
                    )
                    source_urls[page.url] = None

        all_text = " ".join(item.snippet for item in snippets)
        hiring, remote, tech = extract_signal_lists(all_text)
        confidence = max((item.confidence for item in snippets), default=0.0)
        evidence = ResearchEvidence(
            company_name=company_name,
            canonical_name=canonical,
            source_urls=list(source_urls.keys()),
            snippets=snippets,
            hiring_signals=hiring,
            remote_signals=remote,
            tech_focus=tech,
            confidence=confidence,
        )
        self.cache.set(canonical, evidence)
        return evidence

    def _add_search_evidence(
        self,
        company_name: str,
        snippets: list[SourceEvidence],
        source_urls: "OrderedDict[str, None]",
    ) -> None:
        """Add best-effort public search snippets for a company."""

        time.sleep(max(self.settings.rate_limit_seconds, 0.0))
        results = search_company(
            company_name,
            timeout=self.settings.request_timeout_seconds,
            max_results=min(self.settings.max_pages_per_company, 3),
        )
        for result in results:
            if result.url:
                source_urls[result.url] = None
            snippets.append(
                SourceEvidence(
                    url=result.url,
                    title=result.title,
                    source_type="search_result",
                    snippet=f"{result.title}: {result.snippet}" if result.snippet else result.title,
                    confidence=0.45,
                )
            )
    def _fetch_with_retries(self, url: str) -> FetchedPage:
        """Fetch a URL with simple exponential backoff."""

        last_error: FetchError | None = None
        attempts = max(self.settings.max_retries, 1)
        for attempt in range(attempts):
            try:
                return fetch_url(
                    url,
                    timeout=self.settings.request_timeout_seconds,
                    user_agent=self.settings.user_agent,
                )
            except FetchError as exc:
                last_error = exc
                if attempt + 1 >= attempts:
                    break
                time.sleep(min(2**attempt, 8))
        raise FetchError(str(last_error or "unknown fetch error"))

    def _add_input_evidence(
        self,
        company_name: str,
        contacts: list[InputContact],
        snippets: list[SourceEvidence],
        source_urls: "OrderedDict[str, None]",
    ) -> None:
        for contact in contacts:
            for url in (contact.website, contact.careers_url, contact.linkedin):
                if url:
                    source_urls[url] = None
            note_parts = []
            if contact.notes:
                note_parts.append(contact.notes)
            if contact.title:
                note_parts.append(f"Contact title: {contact.title}")
            if contact.website:
                note_parts.append(f"Provided website: {contact.website}")
            if contact.careers_url:
                note_parts.append(f"Provided careers page: {contact.careers_url}")
            if contact.linkedin:
                note_parts.append(f"Provided LinkedIn: {contact.linkedin}")
            if note_parts:
                snippets.append(
                    SourceEvidence(
                        url=contact.website or contact.careers_url or contact.linkedin,
                        source_type="input_row",
                        snippet=truncate(f"{company_name}: " + " | ".join(note_parts), 700),
                        confidence=0.35,
                    )
                )

