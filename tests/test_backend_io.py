from pathlib import Path

import pytest

from deepagents_okf_backend import OKFBackend

VALID_DOC = """---
type: BigQuery Table
title: Orders
tags: [sales, revenue]
---
# Schema
order_id STRING
"""


@pytest.fixture()
def backend(tmp_path: Path) -> OKFBackend:
    return OKFBackend(tmp_path)


def test_write_then_read_roundtrip(backend: OKFBackend) -> None:
    w = backend.write("/tables/orders.md", VALID_DOC)
    assert w.error is None
    assert w.path == "/tables/orders.md"

    r = backend.read("/tables/orders.md")
    assert r.error is None
    assert "order_id STRING" in r.file_data["content"]


def test_write_rejects_invalid_okf(backend: OKFBackend) -> None:
    w = backend.write("/tables/broken.md", "# no frontmatter")
    assert w.error is not None
    assert not (backend.root / "tables/broken.md").exists()  # nothing written


def test_validation_can_be_disabled(tmp_path: Path) -> None:
    be = OKFBackend(tmp_path, validate=False)
    assert be.write("/notes.md", "# free form").error is None


def test_auto_timestamp_is_stamped(backend: OKFBackend) -> None:
    backend.write("/m.md", "---\ntype: Metric\n---\nbody\n")
    content = backend.read("/m.md").file_data["content"]
    assert "timestamp:" in content


def test_ls_lists_entries(backend: OKFBackend) -> None:
    backend.write("/tables/orders.md", VALID_DOC)
    result = backend.ls("/tables")
    assert result.error is None
    assert any(e["path"] == "/tables/orders.md" for e in result.entries)


def test_glob_matches(backend: OKFBackend) -> None:
    backend.write("/tables/orders.md", VALID_DOC)
    result = backend.glob("**/*.md")
    assert any(m["path"] == "/tables/orders.md" for m in result.matches)


def test_grep_finds_literal(backend: OKFBackend) -> None:
    backend.write("/tables/orders.md", VALID_DOC)
    result = backend.grep("revenue")
    assert result.error is None
    assert result.matches and result.matches[0]["path"] == "/tables/orders.md"


def test_edit_replaces(backend: OKFBackend) -> None:
    backend.write("/tables/orders.md", VALID_DOC)
    e = backend.edit("/tables/orders.md", "order_id STRING", "order_id INT64")
    assert e.error is None
    assert e.occurrences == 1
    assert "INT64" in backend.read("/tables/orders.md").file_data["content"]


def test_edit_missing_string_errors(backend: OKFBackend) -> None:
    backend.write("/tables/orders.md", VALID_DOC)
    e = backend.edit("/tables/orders.md", "nonexistent", "x")
    assert e.error is not None
    assert e.occurrences == 0


def test_path_escape_is_blocked(backend: OKFBackend) -> None:
    assert backend.read("/../../etc/passwd").error is not None
    assert backend.write("/../escape.md", VALID_DOC).error is not None


def test_grep_max_count_truncates(backend: OKFBackend) -> None:
    backend.write("/a.md", "---\ntype: X\n---\nhit\nhit\nhit\n")
    res = backend.grep("hit", max_count=2)
    assert res.error is None
    assert len(res.matches or []) == 2
    assert res.truncated is True


def test_grep_max_count_exact_is_not_truncated(backend: OKFBackend) -> None:
    backend.write("/a.md", "---\ntype: X\n---\nhit\nhit\n")
    res = backend.grep("hit", max_count=2)
    assert len(res.matches or []) == 2
    assert res.truncated is False


async def test_agrep_forwards_max_count(backend: OKFBackend) -> None:
    backend.write("/a.md", "---\ntype: X\n---\nhit\nhit\nhit\n")
    res = await backend.agrep("hit", max_count=1)
    assert len(res.matches or []) == 1
    assert res.truncated is True


def test_glob_bare_pattern_matches_at_any_depth(backend: OKFBackend) -> None:
    backend.write("/top.md", VALID_DOC)
    backend.write("/tables/orders.md", VALID_DOC)
    paths = [m["path"] for m in backend.glob("*.md").matches or []]
    assert paths == ["/tables/orders.md", "/top.md"]


def test_glob_leading_slash_anchors_to_search_root(backend: OKFBackend) -> None:
    backend.write("/top.md", VALID_DOC)
    backend.write("/tables/orders.md", VALID_DOC)
    res = backend.glob("/*.md")
    assert res.error is None
    assert [m["path"] for m in res.matches or []] == ["/top.md"]


def test_glob_relative_to_path(backend: OKFBackend) -> None:
    backend.write("/tables/orders.md", VALID_DOC)
    backend.write("/metrics/wau.md", VALID_DOC)
    res = backend.glob("*.md", path="/tables")
    assert [m["path"] for m in res.matches or []] == ["/tables/orders.md"]


@pytest.mark.parametrize("pattern", ["../*", "a/../../*"])
def test_glob_rejects_traversal_patterns(backend: OKFBackend, pattern: str) -> None:
    res = backend.glob(pattern)
    assert res.error is not None
    assert res.matches is None


def test_glob_odd_patterns_do_not_raise(backend: OKFBackend) -> None:
    for pattern in ["", "[", "/"]:
        assert backend.glob(pattern).matches == []


def test_grep_glob_filter_with_directory_pattern(backend: OKFBackend) -> None:
    backend.write("/tables/orders.md", VALID_DOC)
    backend.write("/metrics/wau.md", VALID_DOC)
    res = backend.grep("order_id", glob="tables/**/*.md")
    assert [m["path"] for m in res.matches or []] == ["/tables/orders.md"]


def test_grep_absolute_glob_does_not_raise(backend: OKFBackend) -> None:
    backend.write("/a.md", VALID_DOC)
    res = backend.grep("order_id", glob="/etc/*")
    assert res.error is None
    assert res.matches == []


def test_grep_rejects_traversal_glob(backend: OKFBackend) -> None:
    assert backend.grep("x", glob="../*").error is not None


def test_grep_path_may_be_a_file(backend: OKFBackend) -> None:
    backend.write("/a.md", VALID_DOC)
    backend.write("/b.md", VALID_DOC)
    res = backend.grep("order_id", path="/a.md")
    assert [m["path"] for m in res.matches or []] == ["/a.md"]
    assert backend.grep("order_id", path="/a.md", glob="*.md").matches
    assert backend.grep("order_id", path="/a.md", glob="*.txt").matches == []
