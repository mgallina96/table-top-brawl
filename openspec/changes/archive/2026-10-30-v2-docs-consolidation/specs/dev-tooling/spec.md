## ADDED Requirements

### Requirement: The developer docs are a fixed, budgeted set

`docs/dev/` SHALL hold exactly these files, each under its size budget: `architecture.md` (14 KB), `engine.md`
(12 KB), `grid.md` (7 KB), `narration.md` (4 KB), `ai.md` (8 KB), `ui.md` (12 KB), `scenarios.md` (6 KB) and
`testing.md` (8 KB). `architecture.md` SHALL describe the V2 model (the fight state value, commands, legality and
resolution, named dice, events, grapple relations, effect steps, the AI on top of the rules), the module map and its
import rules, why V2 was built, and the doc map (which kind of fact lives where), and SHALL link every other file of
`docs/dev/`. The other files SHALL hold what the code and the specs don't say (reasons, invariants, pitfalls, how to
add a step type, an event type, a condition or a status key, test hooks), not a description of each function.
CLAUDE.md SHALL stay under 8 KB and link `docs/dev/architecture.md`. The budgets SHALL live in one table in
`tests/test_docs.py`.

#### Scenario: A file grows past its budget

- **WHEN** `docs/dev/grid.md` grows to 7 500 bytes and `uv run pytest tests/test_docs.py` runs
- **THEN** the test fails naming `docs/dev/grid.md`, its size and its budget of 7 KB

#### Scenario: An unlisted file

- **WHEN** a change adds `docs/dev/editor.md`
- **THEN** the test fails naming the file as not in the set

#### Scenario: The doc map

- **WHEN** `docs/dev/architecture.md` is read
- **THEN** it links `engine.md`, `grid.md`, `narration.md`, `ai.md`, `ui.md`, `scenarios.md` and `testing.md`, and
  CLAUDE.md links it

### Requirement: The docs name only code that exists

`tests/test_docs.py` SHALL fail when `docs/dev/*.md`, `CLAUDE.md`, `openspec/config.yaml` or
`.claude/agents/change-implementer.md` names, in backticks, a code identifier (`name()`, a dotted name, an
UPPER_CASE constant, a CamelCase class or a snake_case name with an underscore) whose last part is defined nowhere in
`src/`, `tests/` or `docs/manual/*.py` (functions, classes, methods, module and class assignments, module names) and
is not in the test's `THIRD_PARTY` allowlist, or names a repository path (starting with `src/`, `tests/`, `data/`,
`docs/`, `openspec/`, `.claude/` or `.github/`) that doesn't exist; a path with `*` SHALL match at least one file, and
one with a `<placeholder>` is skipped. The same name check over `openspec/specs/*/spec.md` SHALL report each stale
name as a pytest warning, not a failure. The test SHALL parse the Python with `ast` and import no app, and stay in the
core tier.

#### Scenario: A removed function

- **WHEN** `docs/dev/engine.md` says "`R.fork()` copies a scene" and no `fork` is defined in `src/` or `tests/`
- **THEN** `uv run pytest tests/test_docs.py` fails with "docs/dev/engine.md:12 names `R.fork()`, defined nowhere"

#### Scenario: A missing path

- **WHEN** CLAUDE.md names `docs/v2/plan.md` after the folder is removed
- **THEN** the test fails naming CLAUDE.md and the path

#### Scenario: A third-party name

- **WHEN** `docs/dev/testing.md` names `export_screenshot()` and `THIRD_PARTY` lists it
- **THEN** the test passes

#### Scenario: A stale name in a spec

- **WHEN** `openspec/specs/fight-ai/spec.md` names `_harm_damage()` and nothing defines it
- **THEN** the test passes with a warning naming the spec file and `_harm_damage`

## MODIFIED Requirements

### Requirement: Class coupling stays bounded

pyscn's coupling analysis (CBO) of `src/`, with the project's `.pyscn.toml`, SHALL report no class that depends on more
than 20 other classes, and the two app classes `EditorApp` and `FightApp` SHALL depend on at most 15 each. Every class
above 7 (pyscn's default threshold; `.pyscn.toml` sets the bands at 7 and 15) SHALL be listed in `docs/dev/ui.md` (or, for an engine class, `docs/dev/architecture.md`) with the reason it stays there, for example the Textual
widgets it composes. `tests/test_layout.py` SHALL check the bound, and skip when pyscn isn't installed.

#### Scenario: The editor app

- **WHEN** `uv run pyscn analyze --json --select cbo src/` runs after the change
- **THEN** `EditorApp` reports a CBO of 15 or less (37 before), and `FightApp` 15 or less (22 before)

#### Scenario: Every class

- **WHEN** the same analysis runs
- **THEN** no class in `src/` reports a CBO above 20
