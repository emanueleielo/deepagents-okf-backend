import os
from pathlib import Path

import pytest

from deepagents_okf_backend import OKFBackend


@pytest.fixture()
def backend(tmp_path: Path) -> OKFBackend:
    return OKFBackend(tmp_path / "bundle")


def test_path_traversal_blocked(backend: OKFBackend) -> None:
    assert backend.read("/../../etc/passwd").error is not None
    assert backend.write("/../escape.md", "---\ntype: X\n---\n").error is not None
    assert backend.ls("/..").error is not None


def test_nul_byte_path_rejected(backend: OKFBackend) -> None:
    assert backend.read("/a\x00b.md").error is not None


def test_symlink_escaping_root_is_not_leaked(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET")
    bundle = tmp_path / "bundle"
    be = OKFBackend(bundle)
    os.symlink(secret, bundle / "leak.txt")  # symlink inside root -> outside

    # ls must skip the escaping symlink
    ls = be.ls("/")
    assert ls.error is None
    assert all(e["path"] != "/leak.txt" for e in (ls.entries or []))

    # glob must not return it
    assert all("leak" not in m["path"] for m in (be.glob("*").matches or []))

    # grep must never read its contents
    assert (be.grep("TOPSECRET").matches or []) == []


def test_symlink_inside_root_is_allowed(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    be = OKFBackend(bundle)
    (bundle / "real").mkdir()
    (bundle / "real" / "a.txt").write_text("hello inside")
    os.symlink(bundle / "real", bundle / "link")  # contained symlink

    assert be.grep("hello inside").matches  # content still reachable


@pytest.mark.parametrize(
    "path", ["/.git/hooks/pre-commit", "/.git/config", "/sub/.git/config", "/.GIT/config"]
)
def test_vcs_metadata_cannot_be_written(backend: OKFBackend, path: str) -> None:
    (backend.root / ".git" / "hooks").mkdir(parents=True)
    res = backend.write(path, "#!/bin/sh\necho pwned\n")
    assert res.error is not None
    assert backend.upload_files([(path, b"x")])[0].error == "permission_denied"
    assert not (backend.root / ".git" / "hooks" / "pre-commit").exists()


def test_vcs_metadata_is_hidden_and_unreadable(backend: OKFBackend) -> None:
    git = backend.root / ".git"
    git.mkdir()
    (git / "config").write_text("[core]\n\tsecret = TOPSECRET\n")
    (backend.root / "doc.md").write_text("---\ntype: X\n---\n")

    assert backend.read("/.git/config").error is not None
    assert backend.edit("/.git/config", "secret", "x").error is not None
    assert backend.download_files(["/.git/config"])[0].error == "permission_denied"
    assert backend.ls("/.git").error is not None
    assert all(e["path"] != "/.git" for e in backend.ls("/").entries or [])
    assert all(".git" not in m["path"] for m in backend.glob("*").matches or [])
    assert backend.grep("TOPSECRET").matches == []


def test_symlink_to_vcs_metadata_is_blocked(backend: OKFBackend) -> None:
    (backend.root / ".git").mkdir()
    os.symlink(backend.root / ".git", backend.root / "meta")
    assert backend.write("/meta/config", "x").error is not None
