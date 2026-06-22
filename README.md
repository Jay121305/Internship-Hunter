# Company Outreach Intelligence Pipeline

A production-oriented Python application that ingests an HR/company list, researches each company from provided evidence and URLs, classifies and filters companies, scores outreach priority, maps each company to the best resume version, and exports personalized email drafts.

The LLM layer is model-agnostic. The pipeline can run offline with the deterministic fallback provider, or call OpenAI-compatible endpoints such as NVIDIA NIM, Groq, Together, Azure OpenAI, or any provider that exposes chat completions. Anthropic is supported through a separate adapter.

## What It Produces

A full run writes these files to the output directory:

- `companies_enriched.xlsx`
- `companies_enriched.csv`
- `tier1_companies.xlsx`
- `tier2_companies.xlsx`
- `tier3_companies.xlsx`
- `filtered_out_companies.xlsx`
- `generated_emails.xlsx`
- `summary_report.md`

The master workbook includes separate sheets for all companies, tier views, filtered rows, and generated emails. Header rows are frozen, filters are enabled, columns are sized, and tier rows are color formatted.

## Architecture

```text
pipeline/
  cli.py                  # argparse CLI
  app.py                  # end-to-end orchestration
  config.py               # YAML/JSON/env config
  models.py               # strict Pydantic schemas
  io/                     # CSV/XLSX ingestion and exports
  research/               # URL fetching, evidence extraction, JSON cache
  llm/                    # provider-neutral client and prompts
  scoring/                # classification, resume matching, scoring, tiering
  email/                  # email generation and fallback templates
  utils/                  # text normalization, dedupe, validation
```

The business flow is:

1. Load CSV/XLSX HR rows.
2. Normalize columns and canonicalize company names.
3. Deduplicate companies while preserving every HR contact row.
4. Collect evidence from input notes and optional website, careers, and LinkedIn URLs.
5. Cache research evidence by canonical company name.
6. Classify each company and enforce primary filtering rules.
7. Match the best resume version: `SDE`, `AI-ML`, or `Data`.
8. Score with the required weighted formula.
9. Assign `Tier 1`, `Tier 2`, `Tier 3`, or `Filtered`.
10. Generate a cold outreach email for each non-filtered contact.
11. Merge company-level intelligence back to contact rows and export spreadsheets.

## Setup

Python 3.11+ is required.

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -U pip
python -m pip install -e .[dev]
```

Copy `.env.example` to `.env` for local secrets. Never commit `.env` or API keys.

## Quick Start With Dummy Data

This runs fully offline, skips web fetching, and uses the deterministic fallback provider:

```bash
python -m pipeline run --input samples/hr_list.csv --resumes samples/resumes --output out/sample --dry-run
```

Run tests:

```bash
python -m pytest
```

## Input Format

Supported input files: `.csv`, `.xlsx`, `.xls`.

Expected columns are auto-mapped from common variants:

- `HR Name`
- `HR Email`
- `Company Name`
- `Title`
- Optional: `LinkedIn`, `Website`, `Careers URL`, `Notes`, `URL`

See `samples/hr_list_template.csv`.

## CLI

Full run:

```bash
python -m pipeline run --input hr_list.xlsx --resumes resumes/ --output out/
```

Classify and score without email drafts:

```bash
python -m pipeline classify --input hr_list.csv --resumes resumes/ --output out/classified --dry-run
```

Generate email-focused output:

```bash
python -m pipeline generate-emails --input hr_list.csv --resumes resumes/ --output out/emails
```

Research only:

```bash
python -m pipeline run --input hr_list.csv --output out/research --research-only --no-fetch-web
```

Re-export an enriched CSV/XLSX into the standard workbook set:

```bash
python -m pipeline export --input out/sample/companies_enriched.csv --output out/reexported
```

Useful options:

- `--provider nvidia|openai-compatible|groq|together|azure|anthropic|fallback`
- `--model provider/model-name`
- `--base-url https://provider.example/v1`
- `--max-companies-per-batch 25`
- `--concurrency 4`
- `--dry-run`
- `--research-only`
- `--resume-only`
- `--email-only`
- `--no-fetch-web`
- `--refresh-cache`
- `--fast-mode`
- `--no-checkpoint`
- `--checkpoint-path path/to/company_checkpoint.jsonl`

Retries and throttling are configurable with `research.max_retries`, `research.rate_limit_seconds`, and `llm.rate_limit_seconds` in YAML or the matching environment variables.

## Heavy Dataset Runs

For a large dataset, use fast mode. It makes one LLM call per unique company for classification, then uses local deterministic rules for resume matching, the required weighted score, tiering, and template emails. A JSONL checkpoint is written as each company finishes, so reruns can resume.

```bash
python -m pipeline run --input heavy_hr_list.xlsx --resumes samples/resumes --output out/heavy_nvidia --fast-mode --concurrency 3 --no-fetch-web
```

If your input has reliable websites/career pages and you want web enrichment, remove `--no-fetch-web`. For very large runs, start with a small batch:

```bash
python -m pipeline run --input heavy_hr_list.xlsx --resumes samples/resumes --output out/heavy_test --fast-mode --max-companies-per-batch 25 --concurrency 2 --no-fetch-web
```

If the run stops, rerun the same command and it will reuse `out/heavy_nvidia/company_checkpoint.jsonl`. Use `--refresh-cache` to force fresh research/classification.
## LLM Provider Configuration

The application reads YAML/JSON config and then applies environment variable overrides.

Common environment variables:

```bash
LLM_PROVIDER=nvidia
LLM_BASE_URL=https://integrate.api.nvidia.com/v1
LLM_API_KEY=your_local_key
LLM_MODEL=meta/llama-3.1-70b-instruct
LLM_COMPLETIONS_PATH=/chat/completions
LLM_ALLOW_FALLBACK=true
LLM_RATE_LIMIT_SECONDS=0
RESEARCH_MAX_RETRIES=2
```

NVIDIA NIM example:

```bash
set LLM_PROVIDER=nvidia
set LLM_BASE_URL=https://integrate.api.nvidia.com/v1
set LLM_API_KEY=your_key
set LLM_MODEL=meta/llama-3.1-70b-instruct
python -m pipeline run --input hr_list.csv --resumes resumes --output out/nvidia
```

Any OpenAI-compatible endpoint:

```bash
set LLM_PROVIDER=openai-compatible
set LLM_BASE_URL=https://api.your-provider.com/v1
set LLM_API_KEY=your_key
set LLM_MODEL=provider-model
python -m pipeline run --input hr_list.csv --resumes resumes --output out/provider
```

Azure OpenAI can be configured by setting `LLM_PROVIDER=azure`, `LLM_BASE_URL` to your deployment base URL, `LLM_COMPLETIONS_PATH` to the deployment chat completions path if needed, and `LLM_API_VERSION` to your Azure API version.

## Scoring

The final score is recomputed locally from component scores using the required formula:

- Internship Availability: 40%
- Relevance to Resume: 25%
- Remote/Hybrid: 15%
- Company Reputation: 10%
- Freshers Hired Previously: 10%

Default tier thresholds are configurable in `config/default.yaml`:

- Tier 1: score >= 75
- Tier 2: score >= 50 and < 75
- Tier 3: score < 50

Filtered companies are marked `Filtered` and receive no generated email.

## Evidence Safety

The prompts instruct the model to use only the evidence payload. If a provider does not support strict JSON mode, the client extracts and validates the first JSON object from the response. Invalid JSON falls back gracefully where possible.

The pipeline does not claim that a company hires interns, freshers, remote workers, or hybrid workers unless evidence exists. Weak or missing evidence remains `Unknown` and lowers the score.

## Extending Providers

Add a provider by subclassing `pipeline.llm.base.LLMClient` and implementing:

```python
def generate_text(self, prompt: str, system: str | None = None, temperature: float = 0.2) -> str: ...
def generate_json(self, prompt: str, schema: dict, system: str | None = None) -> dict: ...
```

Then register it in `pipeline/llm/providers/__init__.py`.


