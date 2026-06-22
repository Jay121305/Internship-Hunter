"""Command-line interface for the outreach pipeline."""

from __future__ import annotations

import argparse
from pathlib import Path

from pipeline.app import PipelineRunner, RunOptions
from pipeline.config import load_config, load_dotenv_if_available
from pipeline.io.exporter import export_frame
from pipeline.logging_utils import configure_logging


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""

    parser = argparse.ArgumentParser(prog="python -m pipeline", description="Company Outreach Intelligence Pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("run", "classify", "generate-emails"):
        add_run_parser(subparsers.add_parser(command, help=f"{command} workflow"))
    export_parser = subparsers.add_parser("export", help="Export an already enriched CSV/XLSX")
    export_parser.add_argument("--input", required=True, help="Enriched CSV/XLSX input")
    export_parser.add_argument("--output", required=True, help="Output folder")
    export_parser.add_argument("--config", default="", help="Optional YAML/JSON config")
    export_parser.add_argument("--verbose", action="store_true")
    return parser


def add_run_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--input", required=True, help="HR/company CSV or XLSX")
    parser.add_argument("--resumes", default="", help="Folder with SDE, AI/ML, and Data resume files")
    parser.add_argument("--output", required=True, help="Output folder")
    parser.add_argument("--config", default="", help="Optional YAML/JSON config")
    parser.add_argument("--provider", default="", help="Override LLM provider")
    parser.add_argument("--model", default="", help="Override LLM model")
    parser.add_argument("--base-url", default="", help="Override OpenAI-compatible base URL")
    parser.add_argument("--max-companies-per-batch", type=int, default=0)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true", help="Use fallback LLM and do not fetch web pages")
    parser.add_argument("--refresh-cache", action="store_true")
    parser.add_argument("--research-only", action="store_true")
    parser.add_argument("--resume-only", action="store_true")
    parser.add_argument("--email-only", action="store_true")
    parser.add_argument("--fast-mode", action="store_true", help="Use LLM only for classification; local scoring/resume/template emails for large datasets")
    parser.add_argument("--no-fetch-web", action="store_true")
    parser.add_argument("--no-checkpoint", action="store_true", help="Do not read/write company_checkpoint.jsonl")
    parser.add_argument("--checkpoint-path", default="", help="Optional checkpoint JSONL path for long runs")
    parser.add_argument("--verbose", action="store_true")


def config_overrides_from_args(args: argparse.Namespace) -> dict:
    """Translate CLI flags into config overrides."""

    overrides: dict = {}
    llm: dict = {}
    research: dict = {}
    if args.provider:
        llm["provider"] = args.provider
    if args.model:
        llm["model"] = args.model
    if args.base_url:
        llm["base_url"] = args.base_url
    if args.dry_run:
        llm["provider"] = "fallback"
        research["fetch_web"] = False
    if args.no_fetch_web:
        research["fetch_web"] = False
    if llm:
        overrides["llm"] = llm
    if research:
        overrides["research"] = research
    return overrides


def run_workflow(args: argparse.Namespace) -> dict[str, Path]:
    """Run a full or partial workflow."""

    config = load_config(args.config or None, overrides=config_overrides_from_args(args))
    options = RunOptions(
        input_path=Path(args.input),
        resumes_dir=Path(args.resumes) if args.resumes else None,
        output_dir=Path(args.output),
        max_companies=args.max_companies_per_batch or None,
        concurrency=args.concurrency,
        dry_run=args.dry_run,
        refresh_cache=args.refresh_cache,
        research_only=args.research_only,
        resume_only=args.resume_only or args.command == "classify",
        email_only=args.email_only or args.command == "generate-emails",
        fast_mode=args.fast_mode or args.command == "classify",
        checkpoint_enabled=not args.no_checkpoint,
        checkpoint_path=Path(args.checkpoint_path) if args.checkpoint_path else None,
    )
    return PipelineRunner(config, options).run()


def export_existing(args: argparse.Namespace) -> dict[str, Path]:
    """Export an enriched CSV/XLSX into the standard workbook set."""

    try:
        import pandas as pd  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("pandas is required for export command. Install project dependencies.") from exc
    path = Path(args.input)
    if path.suffix.lower() == ".csv":
        frame = pd.read_csv(path)
    elif path.suffix.lower() in {".xlsx", ".xls"}:
        frame = pd.read_excel(path)
    else:
        raise ValueError("Export input must be CSV or XLSX")
    config = load_config(args.config or None)
    return export_frame(frame, Path(args.output), config.output)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""

    load_dotenv_if_available()
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.verbose)
    outputs = export_existing(args) if args.command == "export" else run_workflow(args)
    for name, path in outputs.items():
        print(f"{name}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


