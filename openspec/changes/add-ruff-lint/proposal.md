## Why

`ruff` is already a dev dependency, but nothing configures it in the repo, so its rules come from outside the
project and differ by machine, and nobody runs it: today `uv run ruff check .` reports 106 findings and
`uv run ruff format --check .` would reformat 27 of 65 files. Pinning the rules and getting to a clean check gives
every session the same, enforceable baseline.

## What Changes

- Add `[tool.ruff]` to `pyproject.toml`: line length matching the code (about 120), `target-version = "py314"`, an
  explicit rule selection, and per-file ignores where a rule is noise (Textual class attributes).
- Fix the findings rule by rule; deliberate cases (the fight log file kept open for the app's life) get a reasoned
  `noqa` instead of a rewrite.
- Decide on `ruff format`: adopt it in one dedicated commit listed in `.git-blame-ignore-revs`, or keep `ruff check`
  only (see design).
- Document the commands in `CLAUDE.md` (it still says the linter is not configured).

## Capabilities

### New Capabilities

- `dev-tooling`: the project's lint (and possibly format) rules are pinned in the repo and the code passes them.

### Modified Capabilities

None

## Impact

- `pyproject.toml`; possibly `.git-blame-ignore-revs`.
- Most `.py` files get small edits (unused unpacked variables, import order, unused imports, collapsible ifs); no
  behaviour change, `uv run pytest -n auto` must stay green.
- `CLAUDE.md`.
