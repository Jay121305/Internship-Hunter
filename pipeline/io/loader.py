"""Input loading and column normalization for HR/company lists."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from pipeline.models import InputContact
from pipeline.utils.text import normalize_whitespace
from pipeline.utils.validation import ensure_http_url


def _import_pandas():
    try:
        import pandas as pd  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("pandas is required for CSV/XLSX input. Install project dependencies.") from exc
    return pd


COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "hr_name": (
        "hr name",
        "hiring manager",
        "recruiter name",
        "contact name",
        "person name",
        "name",
        "hr",
    ),
    "hr_email": (
        "hr email",
        "email",
        "email id",
        "email address",
        "mail",
        "contact email",
        "recruiter email",
    ),
    "company_name": (
        "company name",
        "company",
        "organization",
        "organisation",
        "employer",
        "company/organization",
        "company organisation",
    ),
    "title": (
        "title",
        "designation",
        "job title",
        "role",
        "position",
    ),
    "linkedin": (
        "linkedin",
        "linkedin url",
        "linkedin profile",
        "company linkedin",
    ),
    "website": (
        "website",
        "company website",
        "site",
        "url",
        "company url",
        "web",
    ),
    "careers_url": (
        "careers",
        "career page",
        "careers page",
        "careers url",
        "jobs page",
        "jobs url",
    ),
    "notes": (
        "notes",
        "note",
        "remarks",
        "comments",
        "description",
        "source notes",
    ),
}


def normalize_column_name(name: str) -> str:
    """Normalize a spreadsheet column name for alias matching."""

    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in str(name)).split())


def build_column_mapping(columns: Iterable[str]) -> dict[str, str]:
    """Map canonical field names to source columns using common variants."""

    normalized_to_original = {normalize_column_name(col): col for col in columns}
    mapping: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            normalized_alias = normalize_column_name(alias)
            if normalized_alias in normalized_to_original:
                mapping[canonical] = normalized_to_original[normalized_alias]
                break
    return mapping


def load_contacts(path: str | Path) -> list[InputContact]:
    """Load HR contacts from a CSV or XLSX file."""

    pd = _import_pandas()
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        frame = pd.read_csv(path, dtype=str).fillna("")
    elif suffix in {".xlsx", ".xls"}:
        frame = pd.read_excel(path, dtype=str).fillna("")
    else:
        raise ValueError(f"Unsupported input file type: {path.suffix}. Use CSV or XLSX.")

    mapping = build_column_mapping(frame.columns)
    if "company_name" not in mapping:
        raise ValueError(
            "Missing required company column. Expected one of: "
            + ", ".join(COLUMN_ALIASES["company_name"])
        )

    contacts: list[InputContact] = []
    for row_index, row in frame.iterrows():
        values: dict[str, str] = {}
        for field in COLUMN_ALIASES:
            source_col = mapping.get(field)
            raw_value = row[source_col] if source_col else ""
            values[field] = normalize_whitespace(str(raw_value))
        if not values["company_name"]:
            continue
        values["linkedin"] = ensure_http_url(values["linkedin"])
        values["website"] = ensure_http_url(values["website"])
        values["careers_url"] = ensure_http_url(values["careers_url"])
        contacts.append(InputContact(**values, source_row=int(row_index) + 2))
    if not contacts:
        raise ValueError("No rows with a company name were found in the input.")
    return contacts
