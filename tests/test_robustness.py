import os
from pathlib import Path

import pytest

from deepagents_okf_backend import OKFBackend

VALID = "---\ntype: Metric\ntitle: X\n---\nbody\n"


@pytest.fixture()
def backend(tmp_path: Path) -> OKFBackend:
    return OKFBackend(tmp_path)


def test_read_non_utf8_returns_error_not_crash(backend: OKFBackend) -> None:
    (backend.root / "bad.bin").write_bytes(b"\xff\xfe\x00\x01")
    res = backend.read("/bad.bin")
    assert res.error is not None
    assert res.file_data is None


def test_read_negative_offset_reads_from_first_line(backend: OKFBackend) -> None:
    # BackendProtocol: degenerate windows are clamped, not rejected.
    backend.write("/m.md", VALID)
    res = backend.read("/m.md", offset=-1, limit=1)
    assert res.error is None
    assert res.file_data is not None and res.file_data["content"] == "---\n"
    assert res.start_line == 1


def test_read_zero_limit_reads_nothing(backend: OKFBackend) -> None:
    backend.write("/m.md", VALID)
    res = backend.read("/m.md", limit=0)
    assert res.error is None
    assert res.no_lines_requested is True
    assert res.file_data is not None and res.file_data["content"] == ""


def test_read_reports_pagination(tmp_path: Path) -> None:
    be = OKFBackend(tmp_path, auto_timestamp=False)
    be.write("/m.md", VALID)  # 5 lines
    res = be.read("/m.md", offset=1, limit=2)
    assert res.file_data is not None and res.file_data["content"] == "type: Metric\ntitle: X\n"
    assert (res.start_line, res.end_line, res.total_lines, res.next_offset) == (2, 3, 5, 3)
    last = be.read("/m.md", offset=3, limit=10)
    assert (last.start_line, last.end_line, last.next_offset) == (4, 5, None)


def test_read_offset_past_eof_errors(backend: OKFBackend) -> None:
    backend.write("/m.md", VALID)
    assert backend.read("/m.md", offset=1000).error is not None


def test_write_when_parent_is_a_file_returns_error(backend: OKFBackend) -> None:
    backend.upload_files([("/notes", b"x")])  # /notes is now a regular file
    res = backend.write("/notes/a.md", VALID)  # parent is a file -> NotADirectoryError
    assert res.error is not None  # returned, not raised


def test_edit_does_not_rewrite_frontmatter(tmp_path: Path) -> None:
    be = OKFBackend(tmp_path, validate=False, auto_timestamp=False)
    doc = "---\ntype: Metric\ntags: [a, b]\n---\nhello\n"
    be.write("/d.md", doc)
    assert be.read("/d.md").file_data["content"] == doc  # written verbatim

    be.edit("/d.md", "hello", "world")
    after = be.read("/d.md").file_data["content"]
    assert after == "---\ntype: Metric\ntags: [a, b]\n---\nworld\n"  # frontmatter untouched


def test_edit_making_doc_invalid_has_distinct_error(backend: OKFBackend) -> None:
    backend.write("/m.md", VALID)
    res = backend.edit("/m.md", "type: Metric", "category: Metric")
    assert res.error is not None and "invalid OKF" in res.error
    assert res.occurrences is None
    assert "type: Metric" in backend.read("/m.md").file_data["content"]  # disk untouched


def test_dangling_symlink_is_skipped_by_ls(tmp_path: Path) -> None:
    bundle = tmp_path / "b"
    be = OKFBackend(bundle)
    os.symlink(bundle / "missing.txt", bundle / "dangling.txt")  # contained but broken
    res = be.ls("/")
    assert res.error is None  # stat failure on the dangling link must not crash ls
    assert all(e["path"] != "/dangling.txt" for e in (res.entries or []))


def test_grep_glob_filter_is_recursive(backend: OKFBackend) -> None:
    backend.write("/a/b/deep.md", VALID)
    # grep with a name filter must still find matches in nested dirs
    assert backend.grep("body", glob="*.md").matches


def test_edit_rejects_empty_old_string(tmp_path: Path) -> None:
    be = OKFBackend(tmp_path, validate=False)
    (tmp_path / "notes.txt").write_text("abc")
    for replace_all in (False, True):
        res = be.edit("/notes.txt", "", "X", replace_all=replace_all)
        assert res.error is not None
    assert (tmp_path / "notes.txt").read_text() == "abc"


MALFORMED = "---\ntype: [unclosed\n---\nbody\n"


def test_write_malformed_yaml_returns_error(backend: OKFBackend) -> None:
    res = backend.write("/bad.md", MALFORMED)
    assert res.error is not None and "YAML" in res.error
    assert not (backend.root / "bad.md").exists()


def test_write_malformed_yaml_without_validation_is_stored_verbatim(tmp_path: Path) -> None:
    be = OKFBackend(tmp_path, validate=False)
    assert be.write("/bad.md", MALFORMED).error is None
    assert (tmp_path / "bad.md").read_text() == MALFORMED


def test_edit_into_malformed_yaml_returns_error(backend: OKFBackend) -> None:
    backend.write("/m.md", VALID)
    res = backend.edit("/m.md", "type: Metric", "type: [Metric")
    assert res.error is not None and "YAML" in res.error


def test_query_skips_malformed_documents(backend: OKFBackend) -> None:
    from deepagents_okf_backend import query_bundle

    backend.write("/good.md", VALID)
    (backend.root / "bad.md").write_text(MALFORMED)
    hits = query_bundle(backend, type="Metric")
    assert [h.path for h in hits] == ["/good.md"]


def test_edit_doc_with_unquoted_date_timestamp(tmp_path: Path) -> None:
    be = OKFBackend(tmp_path)
    (tmp_path / "d.md").write_text("---\ntype: X\ntimestamp: 2025-01-01\n---\nbody\n")
    res = be.edit("/d.md", "body", "new body")
    assert res.error is None
