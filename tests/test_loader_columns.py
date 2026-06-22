from pipeline.io.loader import build_column_mapping, normalize_column_name


def test_normalize_column_name_strips_punctuation():
    assert normalize_column_name("Company / Organization") == "company organization"


def test_build_column_mapping_common_variants():
    mapping = build_column_mapping(["Recruiter Email", "Company / Organization", "Designation", "Company Website"])

    assert mapping["hr_email"] == "Recruiter Email"
    assert mapping["company_name"] == "Company / Organization"
    assert mapping["title"] == "Designation"
    assert mapping["website"] == "Company Website"
