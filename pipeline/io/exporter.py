"""Spreadsheet and report exports."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from pipeline.config import OutputSettings
from pipeline.constants import EXPORT_COLUMNS
from pipeline.models import CompanyResult


def _import_pandas():
    try:
        import pandas as pd  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("pandas is required for exports. Install project dependencies.") from exc
    return pd


def _import_openpyxl_bits():
    try:
        from openpyxl import load_workbook  # type: ignore[import-not-found]
        from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore[import-not-found]
        from openpyxl.utils import get_column_letter  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for XLSX formatting. Install project dependencies.") from exc
    return load_workbook, Alignment, Font, PatternFill, get_column_letter


def result_to_row(result: CompanyResult) -> dict[str, object]:
    """Flatten a result into the requested export columns."""

    classification = result.classification
    score = result.score_breakdown
    email = result.email
    return {
        "Company Name": result.contact.company_name,
        "HR Name": result.contact.hr_name,
        "HR Email": result.contact.hr_email,
        "Title": result.contact.title,
        "Category": classification.category,
        "Filtered Out?": "Yes" if classification.filtered_out else "No",
        "Filter Reason": classification.filter_reason,
        "Hires Interns?": classification.interns_hired,
        "Hires Freshers?": classification.freshers_hired,
        "Remote?": classification.remote,
        "Hybrid?": classification.hybrid,
        "Company Reputation Score": round(classification.reputation_score, 1),
        "Resume Match": result.resume_decision.resume_match,
        "Internship Availability Score": round(score.internship_availability_score, 1),
        "Relevance Score": round(score.relevance_score, 1),
        "Remote/Hybrid Score": round(score.remote_hybrid_score, 1),
        "Reputation Score": round(score.reputation_score, 1),
        "Fresher Score": round(score.fresher_score, 1),
        "Final Weighted Score": round(score.final_weighted_score, 1),
        "Tier": result.tier_assignment.tier,
        "Evidence Summary": classification.evidence_summary,
        "Source URLs": "\n".join(classification.source_urls),
        "Suggested Subject Line": email.email_subject if email else "",
        "Generated Email": email.email_body if email else "",
    }


def results_to_rows(results: Iterable[CompanyResult]) -> list[dict[str, object]]:
    """Flatten and sort results so Tier 1 appears first."""

    order = {"Tier 1": 0, "Tier 2": 1, "Tier 3": 2, "Filtered": 3}
    rows = [result_to_row(result) for result in results]
    rows.sort(key=lambda row: (order.get(str(row["Tier"]), 9), -float(row["Final Weighted Score"] or 0), str(row["Company Name"])))
    return rows


def _frame_from_rows(rows: list[dict[str, object]]):
    pd = _import_pandas()
    return pd.DataFrame(rows, columns=EXPORT_COLUMNS)


def _apply_workbook_formatting(path: Path, settings: OutputSettings) -> None:
    load_workbook, Alignment, Font, PatternFill, get_column_letter = _import_openpyxl_bits()
    workbook = load_workbook(path)
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    tier_fills = {
        "Tier 1": PatternFill("solid", fgColor="C6EFCE"),
        "Tier 2": PatternFill("solid", fgColor="FFEB9C"),
        "Tier 3": PatternFill("solid", fgColor="FCE4D6"),
        "Filtered": PatternFill("solid", fgColor="D9EAD3"),
    }
    for sheet in workbook.worksheets:
        if sheet.max_row == 0:
            continue
        if settings.freeze_header:
            sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        tier_col = None
        email_col = None
        source_col = None
        for idx, cell in enumerate(sheet[1], start=1):
            if cell.value == "Tier":
                tier_col = idx
            elif cell.value == "Generated Email":
                email_col = idx
            elif cell.value == "Source URLs":
                source_col = idx
        wrap_cols = {idx for idx in (email_col, source_col) if idx}
        for row in sheet.iter_rows(min_row=2):
            tier_value = row[tier_col - 1].value if tier_col else None
            fill = tier_fills.get(str(tier_value))
            if fill:
                for cell in row:
                    cell.fill = fill
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=cell.column in wrap_cols)
        if settings.autosize_columns:
            for column_cells in sheet.columns:
                letter = get_column_letter(column_cells[0].column)
                max_len = max(len(str(cell.value or "")) for cell in column_cells)
                if column_cells[0].value in {"Generated Email", "Evidence Summary", "Source URLs"}:
                    width = min(max(max_len / 2, 24), 60)
                else:
                    width = min(max(max_len + 2, 12), 38)
                sheet.column_dimensions[letter].width = width
    workbook.save(path)


def _write_xlsx(path: Path, sheets: dict[str, object], settings: OutputSettings) -> None:
    pd = _import_pandas()
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, frame in sheets.items():
            safe_name = sheet_name[:31]
            frame.to_excel(writer, sheet_name=safe_name, index=False)
    _apply_workbook_formatting(path, settings)


def export_results(results: list[CompanyResult], output_dir: str | Path, settings: OutputSettings | None = None) -> dict[str, Path]:
    """Write all requested CSV/XLSX outputs and return their paths."""

    settings = settings or OutputSettings()
    rows = results_to_rows(results)
    frame = _frame_from_rows(rows)
    return export_frame(frame, output_dir, settings)


def export_frame(frame, output_dir: str | Path, settings: OutputSettings | None = None) -> dict[str, Path]:
    """Write requested exports from an already flattened DataFrame."""

    pd = _import_pandas()
    settings = settings or OutputSettings()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for column in EXPORT_COLUMNS:
        if column not in frame.columns:
            frame[column] = ""
    frame = frame[EXPORT_COLUMNS].copy()
    if len(frame):
        tier_order = {"Tier 1": 0, "Tier 2": 1, "Tier 3": 2, "Filtered": 3}
        frame["_tier_order"] = frame["Tier"].map(lambda value: tier_order.get(str(value), 9))
        numeric_scores = pd.to_numeric(frame["Final Weighted Score"], errors="coerce").fillna(0)
        frame["_score_sort"] = numeric_scores * -1
        frame = frame.sort_values(["_tier_order", "_score_sort", "Company Name"]).drop(columns=["_tier_order", "_score_sort"])

    tier1 = frame[frame["Tier"] == "Tier 1"].copy()
    tier2 = frame[frame["Tier"] == "Tier 2"].copy()
    tier3 = frame[frame["Tier"] == "Tier 3"].copy()
    filtered = frame[frame["Filtered Out?"] == "Yes"].copy()
    emails = frame[frame["Generated Email"].astype(str).str.len() > 0].copy()

    outputs = {
        "master_xlsx": output_dir / "companies_enriched.xlsx",
        "master_csv": output_dir / "companies_enriched.csv",
        "tier1_xlsx": output_dir / "tier1_companies.xlsx",
        "tier2_xlsx": output_dir / "tier2_companies.xlsx",
        "tier3_xlsx": output_dir / "tier3_companies.xlsx",
        "filtered_xlsx": output_dir / "filtered_out_companies.xlsx",
        "emails_xlsx": output_dir / "generated_emails.xlsx",
    }

    frame.to_csv(outputs["master_csv"], index=False, encoding="utf-8-sig")
    _write_xlsx(
        outputs["master_xlsx"],
        {
            "All Companies": frame,
            "Tier 1": tier1,
            "Tier 2": tier2,
            "Tier 3": tier3,
            "Filtered Out": filtered,
            "Generated Emails": emails,
        },
        settings,
    )
    _write_xlsx(outputs["tier1_xlsx"], {"Tier 1": tier1}, settings)
    _write_xlsx(outputs["tier2_xlsx"], {"Tier 2": tier2}, settings)
    _write_xlsx(outputs["tier3_xlsx"], {"Tier 3": tier3}, settings)
    _write_xlsx(outputs["filtered_xlsx"], {"Filtered Out": filtered}, settings)
    _write_xlsx(outputs["emails_xlsx"], {"Generated Emails": emails}, settings)

    if settings.include_summary_report:
        outputs["summary_md"] = write_summary_report(frame, output_dir)
    return outputs


def write_summary_report(frame, output_dir: Path) -> Path:
    """Write a compact Markdown summary for the run."""

    total = len(frame)
    filtered = int((frame["Filtered Out?"] == "Yes").sum()) if total else 0
    tier_counts = frame["Tier"].value_counts().to_dict() if total else {}
    top_rows = frame.head(10)
    lines = [
        "# Company Outreach Pipeline Summary",
        "",
        f"- Total contact rows processed: {total}",
        f"- Filtered out rows: {filtered}",
        f"- Tier 1 rows: {tier_counts.get('Tier 1', 0)}",
        f"- Tier 2 rows: {tier_counts.get('Tier 2', 0)}",
        f"- Tier 3 rows: {tier_counts.get('Tier 3', 0)}",
        "",
        "## Top Companies",
        "",
        "| Company | Tier | Score | Resume | Category |",
        "|---|---:|---:|---|---|",
    ]
    for _, row in top_rows.iterrows():
        lines.append(
            f"| {row['Company Name']} | {row['Tier']} | {row['Final Weighted Score']} | "
            f"{row['Resume Match']} | {row['Category']} |"
        )
    path = output_dir / "summary_report.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
