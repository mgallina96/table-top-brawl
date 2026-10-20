## 1. Before

- [x] 1.1 Record the baselines in the design's Results section:
  - `uv run ruff check . --statistics` and `uv run ruff format --check .` counts;
  - pyscn's functions above 19 (`uv run pyscn analyze --json --no-open --output .pyscn/reports/before.json engine ui
    fight.py editor.py`);
  - `uv run python -m engine.rating data/fighters/*.json --creature wolf --creature cyclops -n 30` levels;
  - `uv run python tests/bench_grid.py --check` timings.

## 2. Move and package

- [x] 2.1 `git mv` `fight.py`, `editor.py`, `engine/` and `ui/` into `src/fights/`; add `src/fights/__init__.py`.
- [x] 2.2 Rewrite every import in `src/`, `tests/`, `docs/manual/*.py`, the benches and the skill script:
  `from fights.engine import resolve as R`, `from fights.ui import mapview as MV`, `from fights import fight as F`,
  `from fights import editor as E`.
- [x] 2.3 `paths.ROOT` from `parents[3]`, with the guard for a missing `data/`. Check every default location still
  resolves under `data/`.
- [x] 2.4 `pyproject.toml`: the `uv_build` build system (`module-name`, `module-root`), and `[project.scripts]` for
  `fight`, `editor`, `fights-resolve`, `fights-rating`, `fights-balance`. Each module gets a `main()` if it has
  none. Drop pytest's `pythonpath`; run `uv lock`.
- [x] 2.5 Run `uv sync`, then `uv run pytest -n auto` green with no other change.

## 3. Commands everywhere

- [x] 3.1 Rewrite every runnable command:
  - `CLAUDE.md`, `README.md`, `docs/dev/*.md`, `docs/manual/*.md` (keys and field references through
    `uv run python docs/manual/generate.py`);
  - `openspec/config.yaml`, `.claude/agents/change-implementer.md`, the skill's `SKILL.md`;
  - the open changes' tasks and designs (paths and commands).
- [x] 3.2 `tests/test_manual.py`: check the flags after `fight`, `editor`, `fights-resolve`, `fights-rating` and
  `fights-balance` (and `-m fights.…`).
- [x] 3.3 `tests/test_layout.py`, updated for the new layout:
  - no `.py` at the root;
  - `src/fights/` holds the apps, `engine/` and `ui/`;
  - `fights.engine` imports no Textual;
  - defaults under `data/`, none under `src/`.

## 4. Ruff

- [x] 4.1 `ruff.toml`: `line-length = 120`, `target-version = "py314"`, `src = ["src", "tests"]`, and the
  convention ignores with comments (N812; T201 per file for the CLI modules and docs scripts).
- [x] 4.2 `uv run ruff format .` as one commit (`style: ruff format`) and add its hash to `.git-blame-ignore-revs`.
  Run the suite.
- [x] 4.3 `uv run ruff check --fix .` (safe fixes), reviewed. Run the suite.
- [x] 4.4 Fix by hand, one commit per family, with the suite green after each:
  - B, ARG, BLE, S, PLW, RUF;
  - RET, SIM, C4;
  - PTH;
  - EM, TRY;
  - FBT (keyword-only, or a reasoned `noqa` for Textual signatures);
  - PLR2004 (named constants);
  - A, N, PIE, UP, TC, TD and the rest.
- [x] 4.5 The size rules (PLR0911/0912/0913/0915/0917) together with section 5. Keyword-only parameters on the API
  functions; fix positional callers.
- [x] 4.6 ANN: annotate every function and method in `src/` and the scripts. `Any` only for raw JSON values.
- [x] 4.7 D: Google-style docstrings on every public module, class, function and method. Reshape the existing
  docstrings (summary line, blank line, sections) rather than rewrite them.
- [x] 4.8 `uv run ruff format --check .` and `uv run ruff check .` both clean.

## 5. pyscn

- [x] 5.1 Split every function above complexity 19 into helpers with the same statements in the same order (34 at the
  start; see the baseline). In `resolve`, keep every `rng` draw where it was. `tests/test_frozen_ai.py` must pass
  against the unchanged `tests/frozen_ai.json` after each AI function.
- [x] 5.2 Fix pyscn's easy clone groups and any dead code it reports.
- [x] 5.3 Rerun `pyscn analyze` on `src/`. Record the after figures, including the coupling of the Textual classes
  left as is, in the design.
- [x] 5.4 A test in `tests/test_layout.py`: pyscn's complexity of `src/` is at most 19 for every function (skipped
  when pyscn isn't installed).

## 6. CI

- [x] 6.1 `.github/workflows/tests.yml`: a `lint` job (`uv sync --locked`, `uv run ruff format --check .`,
  `uv run ruff check .`) beside `pytest`.

## 7. Tests and checks

- [x] 7.1 New tests:
  - the entry points run (`fights-resolve --help`, `fights-rating --level 5 -n 2`, `fight --help`, `editor --help`);
  - `python -m fights.engine.resolve` gives the same output as the entry point;
  - the old `python -m engine.resolve` fails;
  - a rating with `jobs=2` equals `jobs=1`.
- [x] 7.2 (`uv run pytest -n 4` green: 2474 passed. `tests/stress.sh 5` not run: it hardcodes `-n 16`, above the user's parallelism limit. The separate frozen-AI run and the `frozen_ai.json` diff: skipped at the user's request; `test_frozen_ai.py` passes inside the suite and the file is untouched.) `uv run pytest -n auto` green. `tests/stress.sh 5` clean. `tests/test_frozen_ai.py` passes with
  `frozen_ai.json` untouched (`git diff --exit-code tests/frozen_ai.json`).
- [x] 7.3 (ratings identical to the baseline; `bench_grid.py --check`: skipped at the user's request.) Rerun the roster ratings (`uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n
  30`): identical to the baseline. Rerun `uv run python tests/bench_grid.py --check`: no new miss against the
  baseline.
- [x] 7.4 `git diff --exit-code origin/main -- data/`: shipped data untouched.

## 8. Docs

- [x] 8.1 `docs/dev/` and `CLAUDE.md`:
  - the layout (`src/fights/`), the entry points and the editable install;
  - ruff and pyscn as house rules (the CI lint job, the complexity bound, `.git-blame-ignore-revs`);
  - CLAUDE.md's "Rules that bite": new code must pass ruff, and stay at complexity 19 or less.
- [x] 8.2 The manual: `docs/manual/getting-started.md` and `command-line.md` with the new commands, the README's
  quick start, and a line on running `uv sync` after updating.
