## Context

`pyproject.toml` lists `ruff>=0.17.0` in the dev group but has no `[tool.ruff]` section; the rules ruff applies come
from a configuration outside the repo. As of 2026-10-15, `uv run ruff check . --statistics` finds 106 problems:

| Rule                                          | Count  | Fixable    |
|-----------------------------------------------|--------|------------|
| RUF059 unused-unpacked-variable               | 45     | unsafe fix |
| SIM115 open-file-with-context-handler         | 15     | no         |
| I001 unsorted-imports                         | 13     | yes        |
| RUF012 mutable-class-default                  | 8      | no         |
| F401 unused-import                            | 8      | yes        |
| SIM102 collapsible-if                         | 4      | no         |
| F841 unused-variable                          | 4      | no         |
| BLE001 blind-except                           | 3      | no         |
| ASYNC230 blocking-open-call-in-async-function | 3      | no         |
| RUF046, C408, RUF100                          | 1 each | partly     |

`uv run ruff format --check .` would reformat 27 files and leave 38. Some files are CRLF in the working tree (git
`autocrlf`), and tests run with `uv run pytest -n auto`.

## Goals / Non-Goals

**Goals:**

- The same lint result on every machine, from configuration in the repo.
- `uv run ruff check .` clean, without behaviour changes.

**Non-Goals:**

- A CI pipeline or pre-commit hook (can come later).
- Type checking.

## Decisions

- **Rules:** `select = ["E", "F", "I", "B", "SIM", "RUF", "UP", "BLE", "ASYNC", "C4"]` — the families the current
  findings come from plus pyflakes/pycodestyle/bugbear basics; `line-length = 120`; `target-version = "py314"`.
  Alternative: `ALL` with a long ignore list — too noisy for a hobby codebase.
- **Per-file ignores, not rewrites, for noise:** `RUF012` on Textual apps and screens (`BINDINGS`, `CSS`) in
  `fight.py` / `editor.py`; `ASYNC230` in tests that read files inside `run_test()` coroutines.
- **SIM115 by hand:** the fight log (`FightApp.on_mount` opens it for the app's life) and atomic-save temp files
  keep their `open`; add `# noqa: SIM115` with the reason. Other cases become `with` blocks.
- **RUF059:** prefix unused unpacked names with `_` (the unsafe fix does exactly that); review the diff.
- **Formatter: adopt `ruff format` in one dedicated commit**, recorded in `.git-blame-ignore-revs`, with
  `quote-style = "double"` and `line-ending = "auto"` so CRLF files stay CRLF. Alternative: check only — keeps
  today's style drift (some files already black-formatted at 88 columns, others at ~120), which is what makes
  diffs noisy. Decision can be revisited before applying; the lint part doesn't depend on it.
- **Commits by rule**, so each is easy to review and revert.

## Risks / Trade-offs

- [The formatter reflows most files, making blame noisier] → one commit, ignored via `.git-blame-ignore-revs`.
- [An auto-fix changes behaviour (e.g. removing an import used for side effects)] → run the full suite after each
  rule's commit; review unsafe fixes.
- [Line endings] → `line-ending = "auto"`; check `git diff --stat` shows no whole-file churn from newlines.

## Open Questions

- Adopt `ruff format` now or later? (Recommended: now, in its own commit.)
