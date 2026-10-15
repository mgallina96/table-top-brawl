# 12. Linting and formatting (ruff)

## Current state

`ruff` is already a dev dependency in `pyproject.toml`, but there is no `[tool.ruff]` section, it isn't run by
anyone, and `CLAUDE.md` says there is no linter. As of 2026-10-15, `uv run ruff check .` reports 95 findings
(mostly `RUF059` unused unpacked variables, `SIM115` open without a context manager, `I001` import order,
`RUF012` mutable class defaults) and `uv run ruff format --check .` would reformat 24 of 41 files. The rule set
it uses comes from outside the repo (not from `pyproject.toml`), so results depend on the machine.

## Approach

1. Add `[tool.ruff]` to `pyproject.toml`: `line-length` matching the code (lines run to ~120),
   `target-version = "py314"`, and an explicit `select` (e.g. `E`, `F`, `I`, `B`, `SIM`, `RUF`, `UP`), so every
   machine gets the same result.
2. Fix the findings in small commits by rule. Review `SIM115` by hand: some `open()` calls are deliberate (the
   fight log file opened in `on_mount` stays open for the app's life).
3. Decide on `ruff format`: it would reflow most files. Either adopt it in one dedicated commit (and add that
   commit to `.git-blame-ignore-revs`), or keep only `ruff check`.
4. Update `CLAUDE.md` ("There is no linter or build step") with the commands.

## Pitfalls

- Some files are CRLF in the working tree (see `09_polish.md`); make sure the formatter keeps line endings
  consistent with git's `autocrlf`.
- `RUF012` on Textual classes (`BINDINGS`, `CSS`) is usually noise; ignore it per file or annotate `ClassVar`.

## Tests

`uv run ruff check .` clean, and `uv run pytest` still green after the fixes.
