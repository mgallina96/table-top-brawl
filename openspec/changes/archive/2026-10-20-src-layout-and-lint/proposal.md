## Why

The Python code sits at the project root and in two loose packages:
- `fight.py` and `editor.py`;
- `engine/` and `ui/`.

This works only because pytest puts `.` on the path, and the commands are spelled as file paths or `-m engine.x`
modules. Nothing checks the code's quality either:
- **ruff** (configured in `ruff.toml`, with the default line length of 88) reports 8005 findings. 4120 of them are
  lines the code deliberately writes up to 120 columns. `ruff format` would rewrite 19 files.
- **pyscn** finds 34 functions above its high-risk complexity of 19, among them `ai.moves` (101),
  `resolve._resolve` (82), `fight.main` (70) and `ai.body` (58).

This change moves the code to the classic `src/` + `tests/` layout as one installed package, and does the first full
round of clean-up. Ruff ends at zero and stays there in CI. No function stays above complexity 19.

## What Changes

- **Layout.**
  - Every module moves with `git mv` into `src/fights/`:
    - `fight.py` → `src/fights/fight.py`;
    - `editor.py` → `src/fights/editor.py`;
    - `engine/` → `src/fights/engine/`;
    - `ui/` → `src/fights/ui/`.
  - Imports become package-qualified: `from fights.engine import resolve as R`, `from fights.ui import mapview as MV`,
    `from fights import fight as F`.
  - `data/`, `docs/`, `openspec/`, `tests/` and the skill stay where they are.
  - `docs/manual/generate.py`, `docs/manual/screenshots.py`, the benches in `tests/` and the skill's
    `build_character.py` stay scripts and import `fights`.
- **Packaging.**
  - `pyproject.toml` gets a build backend (`uv_build`) and entry points: `fight`, `editor`, `fights-resolve`,
    `fights-rating` and `fights-balance`.
  - `uv sync` installs the project in editable mode, and pytest drops `pythonpath = ["."]`.
  - `engine/paths.py` finds the project root from the package's location, two levels above `src/fights/`.
  - **BREAKING:** the commands are now `uv run fight ...`, `uv run editor ...` and `uv run fights-resolve ...`.
    `python -m fights.engine.resolve` still works. `uv run python fight.py` and `python -m engine.resolve` are gone.
- **Ruff to zero.**
  - `ruff.toml` gets `line-length = 120`, `target-version = "py314"` and `src = ["src", "tests"]`. A rule is ignored
    only where it contradicts a house convention, each with a comment. For example N812, for the short module
    aliases `R`, `AI`, `MV`, `B`.
  - One `ruff format` commit, listed in `.git-blame-ignore-revs`. Then the fixes, rule family by rule family: bugs,
    simplifications, returns, pathlib, exceptions, booleans, magic values, then annotations (ANN) and docstrings (D,
    Google style) on everything.
  - CI gets a lint job running `ruff format --check` and `ruff check`.
- **pyscn.**
  - Every function above complexity 19 is split into well-named helpers with identical behaviour. The easy clones
    and dead code go.
  - The high class coupling of the Textual app and screen classes (`EditorApp` 37, `FightApp` 23, ...) is accepted
    and recorded.
- **No behaviour change.**
  - The full suite passes, and `tests/frozen_ai.json` matches without a refreeze.
  - The `ScriptedRNG` draw order is unchanged and ratings are identical.
  - Shipped data is untouched.
- **Docs.** Every command and path is updated:
  - `CLAUDE.md`, `docs/dev/*`, the manual, `README.md` and `openspec/config.yaml`;
  - the change-implementer agent;
  - the skill's `SKILL.md`;
  - the open changes' paths, where they name files.
- `add-ruff-lint` is superseded and removed.

## Capabilities

### New Capabilities

- `dev-tooling`: the package installed by uv with its entry points, ruff clean in CI, the complexity bound, and the
  rule that the refactoring changes no behaviour.

### Modified Capabilities

- `resolve-cli`: the commands as entry points and modules of `fights`; the code layout under `src/fights/`.
- `strength-rating`, `balance-analysis`, `editor`, `user-docs`: the commands their requirements name
  (`uv run fights-rating`, `uv run fights-balance`, `uv run editor`, `uv run fight`, `uv run fights-resolve`), and the
  manual check's program names.

## Impact

- Every Python file:
  - moved;
  - imports rewritten;
  - formatted;
  - lint-fixed;
  - annotated and documented.
- The 34 most complex functions are refactored: `engine/resolve.py` (9), `editor.py` (6), `fight.py` (5),
  `engine/balance.py` (5), `engine/ai.py` (4), `ui/mapview.py` (4) and `engine/objectives.py` (1).
- Tests: imports, `tests/test_layout.py` (the new layout), `tests/test_manual.py` (program names), and new
  entry-point and packaging tests.
- Build and CI: `pyproject.toml`, `uv.lock`, `ruff.toml`, `.github/workflows/tests.yml`, `.git-blame-ignore-revs`.
- **The user's checkout:** after merging, run `uv sync` once. Old commands in shell history stop working.
- **Open branches:** any open branch conflicts heavily. This change should run when nothing else is in flight.
  `legend-entry-panel` and the rating changes come after it.
