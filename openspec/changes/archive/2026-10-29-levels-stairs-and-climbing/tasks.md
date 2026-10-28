## 1. Stair ends adjacent

- [x] 1.1 `link_adjacent()`; `dist()` / range bands / `sees()` treat stair ends as neighbours; flanking and zone of control unchanged (never across).
- [x] 1.2 Push / drag / landing between stair ends move nobody (the target braces), other effects apply; narration "on the stairs".
- [x] 1.3 Tests (`tests/test_levels.py`, a one-wide stair: the loft fixture's stair at 1,4 or a tmp variant): every map-levels scenario of the delta spec, including an AI-vs-AI duel on a one-wide stair that reaches an outcome.

## 2. Perches

- [x] 2.1 Perch goals in the AI's advance for fighters with something to throw (in hand or on the way), `PERCH_SLACK`, cached perch cells per (grid, enemy cell), the goal named in the move's parts.
- [x] 2.2 Tests: the fight-ai scenarios of the delta spec (tmp leveled maps or the loft fixture).
- [x] 2.3 Smoke before / after (Riverside Loft with ground starts, Rec Center Court; 3 pairs × 3 seeds × both sides), recorded in design.md; tune `PERCH_SLACK`.

## 3. Data, docs, checks

- [ ] 3.1 Optional (skipped: the shipped two-wide stairs read well and keep the duels symmetric; the stair fight is tested on the loft fixture): give upgraded maps one-wide stairs where it reads better (keep symmetry: `.scratch/duels/symmetry.py`; lint clean).
- [x] 3.2 AI snapshots: expected unchanged (single-level); refreeze only if they move (that file only, not under -n), then rerun the ratings.
- [x] 3.3 `docs/dev/grid.md`, `docs/dev/ai.md`, `docs/manual/maps.md` (fights on the stairs), `docs/manual/ai.md` (perches); `uv run python docs/manual/generate.py`.
- [x] 3.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), `uv run python tests/select.py --run`.
