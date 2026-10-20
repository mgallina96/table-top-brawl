## Context

- **Code:**
  - The two apps at the root, `fight.py` (about 4900 lines) and `editor.py` (about 5800).
  - The engine package `engine/` (`resolve`, `ai`, `rating`, `balance`, `schema`, `vocab`, `tilesets`,
    `objectives`, `paths`).
  - The UI package `ui/` (`mapview`, `editor_dialogs`, `editor_legend`, `editor_tiles`).
- **How imports work:** `pytest` has `pythonpath = ["."]`, the modules import each other as `from engine import
  resolve as R` or `import fight as F`, and `engine/paths.py` sets `ROOT = Path(__file__).resolve().parent.parent`.
- **Who else imports the code:**
  - `tests/test_layout.py` checks the layout;
  - `tests/test_manual.py` checks the flags after `fight.py`, `editor.py` and `-m engine.x` in the manual's code
    blocks;
  - `engine/balance.py` loads the skill's `build_character.py` by path.
- **Rating workers:** `engine/rating.py` plays duels in worker processes, spawned on Windows, so they re-import
  modules by name.
- **Packaging:** `pyproject.toml` has no build system, so `uv sync` doesn't install the project.
- **Linting:** `ruff.toml` (committed by the user) selects a broad rule set (A, ANN, ARG, B, BLE, C4, D with Google
  convention, E, EM, FBT, N, PL, PTH, RET, RUF, S, SIM, SLF, T20, TC, TD, UP, W, ...). It ignores ERA001 and S608,
  excludes `tests/` and sets no line length. The baseline is 8005 findings, most of them:

  | Rule | Findings |
  | --- | --- |
  | E501 | 4120 |
  | ANN001 | 926 |
  | D205 | 468 |
  | D209 | 464 |
  | D102 | 429 |
  | D103 | 134 |
  | ANN201 / ANN202 | 220 |
  | PLR2004 | 101 |
  | RET503 | 97 |
  | FBT001 | 92 |
  | PLR0913 | 85 |

- **pyscn:**
  - 34 functions above complexity 19:
    - `ai.moves` 101;
    - `resolve._resolve` 82;
    - `fight.main` 70;
    - `ai.body` 58;
    - `FightApp.update_detail` 50;
    - `ai.neighbourhood` 48;
    - `balance.lint_scenario` 44;
    - `balance.scenario` 38;
    - `resolve.why_not_free` 38;
    - `mapview.legend_text` 37;
    - `resolve.beat` 36;
    - `balance.lint` 34;
    - and 22 more.
  - 10 easy clone warnings.
  - Coupling (CBO) above threshold in the Textual classes: `EditorApp` 37, `FightApp` 23, `SlotScreen` 12, and more.

## Goals / Non-Goals

**Goals:**

- `src/fights/` holds all the program's Python, installed by `uv sync`, with entry points.
- `ruff format --check .` and `ruff check .` pass with zero findings, enforced in CI.
- No function in `src/` above pyscn complexity 19, and no easy clones or dead code.
- Zero behaviour change, proven by the existing suite and frozen references.

**Non-Goals:**

- Splitting `EditorApp` / `FightApp` into smaller classes to bring coupling down (a later change if wanted).
- Linting `tests/`: the user's `ruff.toml` excludes it, and that stays.
- Moving data, docs or the skill.
- Publishing the package: it runs from its checkout, through the editable install.

## Decisions

1. **One package, `fights`, under `src/`.** The modules move with `git mv`, so history follows:
   - `src/fights/__init__.py`;
   - `src/fights/fight.py`, `src/fights/editor.py`;
   - `src/fights/engine/` and `src/fights/ui/`.

   The house aliases stay, package-qualified:
   - `from fights.engine import resolve as R`;
   - `from fights.engine import ai as AI`;
   - `from fights.ui import mapview as MV`;
   - `from fights import fight as F`;
   - `from fights import editor as E`.

   Rationale: a single top-level name can't clash with other packages (`engine` and `ui` could), and it is the
   layout the user picked.

2. **Build backend and entry points.** `[build-system]` is `uv_build`, with `module-name = "fights"` and
   `module-root = "src"`. The entry points in `[project.scripts]`:
   - `fight = "fights.fight:main"`;
   - `editor = "fights.editor:main"`;
   - `fights-resolve = "fights.engine.resolve:main"`;
   - `fights-rating = "fights.engine.rating:main"`;
   - `fights-balance = "fights.engine.balance:main"`.

   Each module keeps its `if __name__ == "__main__": main()`, so `python -m fights.x` works too. A `main()` that today
   reads `sys.argv` is kept as it is; a module that has none gets one wrapping its existing top-level code. pytest
   loses `pythonpath`, and imports the editable install. The lock file is updated.

3. **The project root.** `paths.ROOT = Path(__file__).resolve().parents[3]` (`src/fights/engine/paths.py` → the
   project folder). A guard raises a clear `SystemExit` when `ROOT / "data"` isn't there, saying the package runs from
   its checkout (`uv sync`). Every other location still comes from `paths`, and `tests/test_layout.py` checks that none
   lands under `src/`.

4. **What stays a script.** These stay where they are and import `fights` (they run with `uv run python <path>`,
   which sees the installed package):
   - `docs/manual/generate.py` and `docs/manual/screenshots.py`;
   - `tests/bench_*.py` and `tests/stress.sh`;
   - the skill's `scripts/build_character.py`.

   `balance.builder()` keeps loading the skill script by path. Ruff covers the scripts (only `tests/` is excluded).

5. **Ruff configuration.**
   - `line-length = 120`, `target-version = "py314"` and `src = ["src", "tests"]`;
   - `[lint.isort] known-first-party = ["fights"]`, if `I` is selected later.

   The house conventions that contradict a rule get an ignore with a comment, and only those. The expected ones:
   - `N812` (module aliases `R`, `AI`, `MV`, `B`, `T`, `OB`, `F`, `E`);
   - `T201` per file for the command-line modules, whose output is print (`fights/engine/resolve.py`, `rating.py`,
     `balance.py`, and the docs scripts).

   Any other ignore the implementer finds necessary is recorded here, with the reason. Everything else goes to zero,
   including ANN and D. The format settings stay the user's (`skip-magic-trailing-comma = true`). The reformat is one
   commit, `style: ruff format`, with nothing else in it, and its hash goes in `.git-blame-ignore-revs`.

6. **Fix order** (each step one or more commits, with the suite green after each):
   1. the move and the imports;
   2. packaging and entry points;
   3. the docs' commands;
   4. `ruff format`;
   5. `ruff check --fix` (safe fixes only), reviewed;
   6. the bug-class rules by hand: B, ARG, BLE, S, PLW, RUF, RET, SIM, PTH, EM, FBT, PLR2004 (named constants);
   7. the size rules (PLR0911/0912/0913/0915/0917) together with the pyscn complexity refactors, since the same
      functions trip both;
   8. ANN (annotations, `from __future__ import annotations` already common; `Any` only where a value really is
      any JSON);
   9. D (Google-style docstrings; the module and function docstrings that exist are kept and reshaped, not
      rewritten);
   10. CI lint job.

   For FBT on Textual overrides and callbacks whose signatures Textual fixes, use keyword-only parameters where the
   code calls them. Where the framework passes them positionally, the ignore is a `# noqa: FBT001` on that line with
   the reason, since an override can't change the framework's signature.

7. **Complexity refactors keep behaviour, and the RNG draw order above all.**
   - Each function above 19 is split into helpers that run the same statements in the same order. In `resolve`
     especially, no `rng.randint` call moves relative to another.
   - Pure extraction, no rewrites of logic.
   - `ai.moves`, `ai.body` and `ai.neighbourhood` are guarded by `tests/test_frozen_ai.py` and its
     `tests/frozen_ai.json`, which must match without a refreeze. `bench_grid.py --check` timings must stay within
     their targets: an extra call layer is cheap, but the AI's hot loops are checked.
   - `PLR0913`/`PLR0917` (too many arguments) on public engine functions whose keyword arguments are the API (`resolve()`,
     `FightApp.__init__`, `lint_scenario()`): make the extra parameters keyword-only (`*`). Where callers pass them
     positionally, fix the callers.

8. **CI.** `.github/workflows/tests.yml` gets a `lint` job beside `pytest`: `uv sync --locked`, then `uv run ruff
   format --check .` and `uv run ruff check .`. A pyscn gate is not added: the bound is checked by a test that runs
   `pyscn analyze --select complexity src/` and asserts the maximum is 19 or less (`tests/test_layout.py`; skipped
   when pyscn isn't installed).

9. **Specs and docs.** Requirements that spell commands are updated (the delta specs). Requirements that name
   `fight.py` / `editor.py` as the program in prose (fight-screen, scenarios) stay: those are still the modules'
   names, now under `src/fights/`. Every runnable command in the following is rewritten (`uv run fight`, `uv run
   editor`, `uv run fights-resolve|rating|balance`):
   - `CLAUDE.md`, `docs/dev/*.md`, `docs/manual/*.md`, `README.md`;
   - `openspec/config.yaml`, `.claude/agents/change-implementer.md`, the skill's `SKILL.md`;
   - the open changes' `tasks.md` and `design.md`.

   `tests/test_manual.py` checks the flags after the new program names.

## Risks / Trade-offs

- **Size:**
  - ANN and D on about 1500 functions are the biggest block, and the move rewrites every import.
  - Commits go per step and per rule family, and the suite runs after each.
  - Reviewing follows the commits; `.git-blame-ignore-revs` hides the format commit.
- **Behaviour drift in a refactor:**
  - The frozen AI reference, the ScriptedRNG tests (which fail on any extra or moved draw), the ratings and the
    shipped-data round trips catch it.
  - A refactor that can't keep them green unchanged is reverted, not "fixed" by refreezing.
- **Spawned rating workers:** they import by module name, which the editable install provides. A test rates with
  `jobs=2`.
- **Paths:** a path built from `__file__` would now land under `src/`. `test_layout.py` checks every default location
  against the project root.
- **Conflicts:** every open branch conflicts. Run this when nothing else is in flight; later changes start from the
  new layout. The open changes' file paths are updated in their artifacts here.
- **The user's habits:** old commands stop working. The README, CLAUDE.md and the manual say the new ones, and the PR
  body lists them.

## Open Questions

None.
