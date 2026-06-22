"""Company deduplication helpers."""

from __future__ import annotations

from collections import OrderedDict

from pipeline.models import InputContact
from pipeline.utils.text import slugify_company_name


def deduplicate_contacts(contacts: list[InputContact]) -> dict[str, list[InputContact]]:
    """Group contacts by canonical company name while preserving input order."""

    grouped: "OrderedDict[str, list[InputContact]]" = OrderedDict()
    for contact in contacts:
        key = slugify_company_name(contact.company_name)
        if not key:
            key = contact.company_name.strip().lower()
        grouped.setdefault(key, []).append(contact)
    return dict(grouped)


def representative_company_name(contacts: list[InputContact]) -> str:
    """Pick the most readable company name from a grouped set of rows."""

    names = [contact.company_name.strip() for contact in contacts if contact.company_name.strip()]
    if not names:
        return ""
    return sorted(names, key=lambda item: (-len(item), item.lower()))[0]
