from pipeline.models import InputContact
from pipeline.utils.dedupe import deduplicate_contacts
from pipeline.utils.text import slugify_company_name


def test_slugify_removes_common_suffixes():
    assert slugify_company_name("Acme Technologies Pvt. Ltd.") == "acme"


def test_deduplicate_contacts_groups_company_aliases():
    contacts = [
        InputContact(company_name="Acme Technologies Pvt Ltd", hr_email="a@example.com"),
        InputContact(company_name="Acme", hr_email="b@example.com"),
    ]

    grouped = deduplicate_contacts(contacts)

    assert list(grouped) == ["acme"]
    assert len(grouped["acme"]) == 2
