"""Application orchestration for the outreach pipeline."""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pipeline.config import PipelineConfig
from pipeline.email.generator import EmailGenerator
from pipeline.email.templates import fallback_email_body
from pipeline.io.exporter import export_results
from pipeline.io.loader import load_contacts
from pipeline.llm.providers import create_llm_client
from pipeline.models import (
    CompanyClassification,
    CompanyProfile,
    CompanyResult,
    EmailDraft,
    ResumeDecision,
    ScoreBreakdown,
    TierAssignment,
)
from pipeline.research.search import CompanyResearcher
from pipeline.scoring.classify import CompanyClassifier
from pipeline.scoring.resume_match import ResumeMatcher, deterministic_resume_match, load_resume_context
from pipeline.scoring.score import ScoreService, deterministic_score
from pipeline.scoring.tiering import assign_tier
from pipeline.utils.dedupe import deduplicate_contacts, representative_company_name

LOGGER = logging.getLogger(__name__)

CompanyOutput = tuple[CompanyClassification, ResumeDecision, ScoreBreakdown, TierAssignment]


@dataclass(frozen=True)
class RunOptions:
    """Runtime options that come from the CLI."""

    input_path: Path
    resumes_dir: Path | None
    output_dir: Path
    max_companies: int | None = None
    concurrency: int = 4
    dry_run: bool = False
    refresh_cache: bool = False
    research_only: bool = False
    resume_only: bool = False
    email_only: bool = False
    fast_mode: bool = False
    checkpoint_enabled: bool = True
    checkpoint_path: Path | None = None


class PipelineRunner:
    """End-to-end company outreach pipeline runner."""

    def __init__(self, config: PipelineConfig, options: RunOptions):
        self.config = config
        self.options = options
        self.llm = create_llm_client(config.llm)
        self.researcher = CompanyResearcher(config.research, dry_run=options.dry_run)
        self.classifier = CompanyClassifier(self.llm, allow_fallback=config.llm.allow_fallback)
        self.resume_matcher = ResumeMatcher(self.llm, load_resume_context(options.resumes_dir), allow_fallback=config.llm.allow_fallback)
        self.scorer = ScoreService(self.llm, config.scoring, allow_fallback=config.llm.allow_fallback)
        self.email_generator = EmailGenerator(self.llm, allow_fallback=config.llm.allow_fallback)
        self._checkpoint_lock = threading.Lock()

    def run(self) -> dict[str, Path]:
        """Run the selected pipeline workflow."""

        contacts = load_contacts(self.options.input_path)
        grouped = deduplicate_contacts(contacts)
        if self.options.max_companies:
            grouped = dict(list(grouped.items())[: self.options.max_companies])
        LOGGER.info("Loaded %d contact rows across %d unique companies", len(contacts), len(grouped))

        profiles = self._research_profiles(grouped)
        if self.options.research_only:
            return {"research_json": self._write_research_only(profiles)}

        company_outputs = self._process_companies(profiles)
        results = self._build_contact_results(grouped, company_outputs)
        return export_results(results, self.options.output_dir, self.config.output)

    def _research_profiles(self, grouped: dict[str, list]) -> dict[str, CompanyProfile]:
        profiles: dict[str, CompanyProfile] = {}
        workers = max(1, self.options.concurrency)
        if workers == 1:
            for canonical, contacts in grouped.items():
                profiles[canonical] = self._research_one(canonical, contacts)
            return profiles
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(self._research_one, canonical, contacts): canonical for canonical, contacts in grouped.items()}
            for future in as_completed(futures):
                canonical = futures[future]
                profiles[canonical] = future.result()
        return profiles

    def _research_one(self, canonical: str, contacts: list) -> CompanyProfile:
        company_name = representative_company_name(contacts)
        LOGGER.info("Researching %s", company_name)
        evidence = self.researcher.research(company_name, contacts, refresh=self.options.refresh_cache)
        return CompanyProfile(company_name=company_name, canonical_name=canonical, contacts=contacts, evidence=evidence)

    def _process_companies(self, profiles: dict[str, CompanyProfile]) -> dict[str, CompanyOutput]:
        checkpoint = {} if self.options.refresh_cache else self._load_company_checkpoint()
        company_outputs: dict[str, CompanyOutput] = {}
        pending: dict[str, CompanyProfile] = {}
        for canonical, profile in profiles.items():
            if canonical in checkpoint:
                company_outputs[canonical] = checkpoint[canonical]
                LOGGER.info("Using checkpoint for %s", profile.company_name)
            else:
                pending[canonical] = profile

        if not pending:
            return company_outputs

        workers = max(1, self.options.concurrency)
        LOGGER.info("Classifying/scoring %d companies with concurrency=%d", len(pending), workers)
        if workers == 1:
            for canonical, profile in pending.items():
                company_outputs[canonical] = self._process_company_with_checkpoint(canonical, profile)
            return company_outputs

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(self._process_company_with_checkpoint, canonical, profile): canonical for canonical, profile in pending.items()}
            for future in as_completed(futures):
                canonical = futures[future]
                company_outputs[canonical] = future.result()
        return company_outputs

    def _process_company_with_checkpoint(self, canonical: str, profile: CompanyProfile) -> CompanyOutput:
        output = self._process_company(profile)
        self._append_company_checkpoint(canonical, output)
        return output

    def _process_company(self, profile: CompanyProfile) -> CompanyOutput:
        classification = self.classifier.classify(profile)
        classification = self._complete_classification(classification, profile)
        if self.options.fast_mode:
            resume_decision = deterministic_resume_match(classification, profile.evidence.evidence_text())
            score = deterministic_score(classification, resume_decision, self.config.scoring)
        else:
            resume_decision = self.resume_matcher.match(classification, profile.evidence)
            score = self.scorer.score(classification, resume_decision)
        tier = assign_tier(score, self.config.scoring, filtered=classification.filtered_out)
        LOGGER.info("Processed %s as %s / %s / %.1f", profile.company_name, classification.category, tier.tier, score.final_weighted_score)
        return classification, resume_decision, score, tier

    def _build_contact_results(
        self,
        grouped: dict[str, list],
        company_outputs: dict[str, CompanyOutput],
    ) -> list[CompanyResult]:
        results: list[CompanyResult] = []
        for canonical, company_contacts in grouped.items():
            classification, resume_decision, score, tier = company_outputs[canonical]
            for contact in company_contacts:
                email = None
                if not self.options.resume_only:
                    if self.options.fast_mode:
                        email = self._template_email(contact, classification, resume_decision)
                    else:
                        email = self.email_generator.generate(contact, classification, resume_decision, score, tier)
                results.append(
                    CompanyResult(
                        contact=contact,
                        classification=classification,
                        resume_decision=resume_decision,
                        score_breakdown=score,
                        tier_assignment=tier,
                        email=email,
                    )
                )
        return results

    def _template_email(
        self,
        contact,
        classification: CompanyClassification,
        resume_decision: ResumeDecision,
    ) -> EmailDraft | None:
        """Generate a low-cost template email for heavy fast-mode runs."""

        if classification.filtered_out:
            return None
        return EmailDraft(
            company_name=contact.company_name,
            hr_name=contact.hr_name,
            email_subject=f"Internship interest for {contact.company_name}",
            email_body=fallback_email_body(
                hr_name=contact.hr_name,
                company_name=contact.company_name,
                resume_match=resume_decision.resume_match,
                evidence_summary=classification.evidence_summary,
            ),
            personalization_notes="Template email generated in fast mode from classified evidence.",
        )
    def _complete_classification(
        self, classification: CompanyClassification, profile: CompanyProfile
    ) -> CompanyClassification:
        evidence_summary = classification.evidence_summary
        if not evidence_summary:
            evidence_summary = profile.evidence.evidence_text(max_chars=700) or "No reliable evidence found."
        source_urls = classification.source_urls or profile.evidence.source_urls
        return classification.model_copy(
            update={
                "company_name": profile.company_name,
                "evidence_summary": evidence_summary,
                "source_urls": source_urls,
            }
        )

    def _checkpoint_path(self) -> Path:
        if self.options.checkpoint_path:
            return self.options.checkpoint_path
        return self.options.output_dir / "company_checkpoint.jsonl"

    def _load_company_checkpoint(self) -> dict[str, CompanyOutput]:
        if not self.options.checkpoint_enabled:
            return {}
        path = self._checkpoint_path()
        if not path.exists():
            return {}
        loaded: dict[str, CompanyOutput] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
                canonical = raw["canonical_name"]
                loaded[canonical] = (
                    CompanyClassification.model_validate(raw["classification"]),
                    ResumeDecision.model_validate(raw["resume_decision"]),
                    ScoreBreakdown.model_validate(raw["score_breakdown"]),
                    TierAssignment.model_validate(raw["tier_assignment"]),
                )
            except Exception as exc:
                LOGGER.warning("Skipping invalid checkpoint line: %s", exc)
        if loaded:
            LOGGER.info("Loaded %d checkpointed company results from %s", len(loaded), path)
        return loaded

    def _append_company_checkpoint(self, canonical: str, output: CompanyOutput) -> None:
        if not self.options.checkpoint_enabled:
            return
        path = self._checkpoint_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        classification, resume_decision, score, tier = output
        payload = {
            "canonical_name": canonical,
            "classification": classification.model_dump(),
            "resume_decision": resume_decision.model_dump(),
            "score_breakdown": score.model_dump(),
            "tier_assignment": tier.model_dump(),
        }
        with self._checkpoint_lock:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def _write_research_only(self, profiles: dict[str, CompanyProfile]) -> Path:
        self.options.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.options.output_dir / "research_evidence.json"
        payload = {canonical: profile.evidence.model_dump() for canonical, profile in profiles.items()}
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return path


