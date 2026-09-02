# Contributing

Thanks for helping improve `deepagents-okf-backend`!

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Checks (must pass before a PR)

```bash
ruff check .
mypy src
pytest
```

## Guidelines

- **Never raise from backend methods.** Return the appropriate result type with `error` set
  (this is the `BackendProtocol` contract).
- Keep `frontmatter.py` and `okf.py` free of `deepagents` imports — they are pure helpers and
  the bulk of the test coverage lives there.
- Add/extend tests under `tests/` for any behavior change; keep the sample bundle in
  `tests/fixtures/sample_bundle/` a **valid** OKF bundle.
- Match the existing code style; imports go at the top of the file.

## Releasing

1. Bump `version` in `pyproject.toml` and `__version__` in
   `src/deepagents_okf_backend/__init__.py` (keep them equal).
2. Tag `vX.Y.Z` and push the tag: the `Release` workflow builds the package and
   publishes it to PyPI via Trusted Publishing.
3. Create a GitHub release for the tag.
4. Open a PR to the LangChain docs repo adding a row to the `integrations/backends` table.
