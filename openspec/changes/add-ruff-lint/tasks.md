## 1. Configuration

- [ ] 1.1 Add `[tool.ruff]` (`line-length = 120`, `target-version = "py314"`) and `[tool.ruff.lint]` `select` /
  `per-file-ignores` to `pyproject.toml`
- [ ] 1.2 Record the finding counts per rule with the pinned config (`uv run ruff check . --statistics`)

## 2. Fixes, one commit per rule

- [ ] 2.1 Safe auto-fixes: I001, F401, RUF100 (`--fix`); run `uv run pytest -n auto`
- [ ] 2.2 RUF059: `_`-prefix unused unpacked names; review; tests
- [ ] 2.3 SIM115: `with` blocks, or `# noqa: SIM115` with a reason for the fight log and atomic-save temp files; tests
- [ ] 2.4 F841, SIM102, BLE001, C408, RUF046 by hand; tests
- [ ] 2.5 RUF012 / ASYNC230: per-file ignores for Textual classes and async tests, or `ClassVar`
- [ ] 2.6 `uv run ruff check .` exits 0

## 3. Formatter

- [ ] 3.1 Decide: adopt `ruff format` (recommended) or check only
- [ ] 3.2 If adopted: `[tool.ruff.format]` with `line-ending = "auto"`, one formatting commit, its hash in
  `.git-blame-ignore-revs`
- [ ] 3.3 Check a CRLF file stays CRLF and `git diff --stat` shows no newline churn; tests green

## 4. Docs

- [ ] 4.1 `CLAUDE.md`: replace "not configured or enforced yet" with the commands (`uv run ruff check .`,
  `uv run ruff format .`)
