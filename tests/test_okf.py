from deepagents_okf_backend.okf import is_okf_document, validate_metadata


def test_valid_minimal_document() -> None:
    assert validate_metadata({"type": "Metric"}) == []


def test_missing_type_is_an_error() -> None:
    errors = validate_metadata({"title": "Orders"})
    assert any("type" in e for e in errors)


def test_empty_type_is_an_error() -> None:
    assert validate_metadata({"type": ""}) != []


def test_tags_must_be_list_of_strings() -> None:
    assert validate_metadata({"type": "X", "tags": "sales"}) != []
    assert validate_metadata({"type": "X", "tags": [1, 2]}) != []
    assert validate_metadata({"type": "X", "tags": ["sales"]}) == []


def test_string_fields_reject_non_strings() -> None:
    assert validate_metadata({"type": "X", "title": 123}) != []


def test_is_okf_document() -> None:
    assert is_okf_document("/tables/orders.md")
    assert not is_okf_document("/data/orders.csv")


def test_unquoted_yaml_timestamps_are_valid() -> None:
    from deepagents_okf_backend import parse_frontmatter

    for raw in ("2025-01-02", "2025-01-02T03:04:05Z", "'2025-01-02T03:04:05+00:00'"):
        metadata, _ = parse_frontmatter(f"---\ntype: X\ntimestamp: {raw}\n---\n")
        assert validate_metadata(metadata) == [], raw


def test_non_temporal_timestamp_is_invalid() -> None:
    assert validate_metadata({"type": "X", "timestamp": 12})
