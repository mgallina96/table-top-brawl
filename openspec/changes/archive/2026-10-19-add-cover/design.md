## Context

Map legend entries (`schema.LegendEntry`: `name, tags, blocks, cost?, opaque?, effects?`) are turned into cells by `R.cell_kind()`. Sight is `R.sees(a, b, grid)`: the Bresenham line in either direction crosses no opaque cell. `sight_problem()` refuses an opponent action used from 2 or more cells away (not a `move` action, not a closing one) without sight. `R.flight_line(a, b, grid)` gives the cells a shot or throw flies over, strictly between, in order from the attacker: the line that `sees()` found clear. The map pane draws it, and the outcome records it as `line`. The defense roll in `resolve()` is d10 + the stat + `mods()[1]`, −2 when cornered on an AGI defense, +3 for an absorbing stance. With `log-roll-breakdown` it is built as a `Roll` with named parts. The AI computes hit odds with `hit_table()`, which mirrors the roll's terms, and the danger of a cell with `exposure()`, where out of a shooter's sight within `THROW_RANGE` counts as cover (`- REACH_SHARE * shot`).

## Goals / Non-Goals

**Goals:**
- Low furniture makes a target harder to hit from afar without hiding them.
- One rule, the same everywhere the engine already decides "from afar" (the sight rule's set of actions).
- Visible in the log and the outcome record.

**Non-Goals:**
- No cover in melee, and no partial sight or cover from fighters standing in the way.
- No change to `sees()`: cover is never a sight problem.
- No cover for terrain traps or hidden cells.

## Decisions

### Which actions, which cells

`cover_of(attacker_cell, defender_cell, grid)` applies when `cell_dist >= 2`. It is used for exactly the actions `sight_problem()` checks: an opponent action, not `move`, not closing. It looks at `flight_line()`'s cells and keeps those that are next to the defender (Chebyshev distance 1) and not next to the attacker. The result is the highest `cover` among them, or 0.

Using `flight_line()` rather than a fresh line means cover follows the same path the map pane draws, and the same one `sees()` judged clear.

Why "next to the defender": cover is what you crouch behind. A bench halfway across the park doesn't shield someone standing in the open beyond it. Why "not next to the attacker": two people on either side of a table both "behind" it would cancel out in a confusing way, and the shooter leans over their own furniture.

### The defense part

In `resolve()`, after the cornered term and before the stance, the defense `Roll` adds `("behind <cell name>", cover)`. The name is the feature's name without its article, as `R.cell_kind()` gives it ("a table" gives "behind a table"; "the bar" gives "behind the bar"). The record also gets `cover: {"cell": [x, y], "name": ..., "value": n}` for tools. The narrator's summary may say "ducks behind the table", in words only: `summary()` gets a phrase for a hit or miss with cover (a miss: "the shot smacks into the table"). That adds no digits and no "turn".

### Values

`1` low and `2` high, chosen by the user. On a d10-against-d10 contest, +2 is roughly 20 points of hit chance near the middle. The schema refuses any other number.

### Data

- `data/maps/bar.json`: `T` (a table) becomes `opaque: false, cover: 1`; `B` (the bar) becomes `opaque: false, cover: 2`.
- `data/maps/park.json`: `n` (a bench), `O` (the fountain) and `R` (the railings) get `cover: 1`.
- `data/maps/alley.json`: `U` (a dumpster) becomes `opaque: false, cover: 2`.

Making the tables and the bar see-through changes sight lines in the bar. That is wanted (you can throw across a table), but the bar's AI behaviour changes, and the batch's gates measure it.

### The AI

- `hit_table()` adds the defender's `cover_of()` when the move is used from 2 or more cells away. This needs the cells: the attacker's after the move (`to`) and the defender's. `hit_table` gets an optional `cover` argument that `body()` computes from the engage cell, so the same Move scores with the cover it will meet.
- `exposure()`: for a shooter who sees the cell, within `THROW_RANGE`, the cell's protection is `cover_of(shooter_cell, cell)`. The shot's threat there is reduced by `COVER_SHARE * cover` (start: `COVER_SHARE = 0.25` per point, so high cover takes half the shot's threat off). Out of sight keeps its `REACH_SHARE` bonus, which is larger.
- Both are cached per map like `sees()` (the cells and the grid decide everything).

### Validation, lint, editor

- `LegendEntry.cover: Literal[1, 2] | None`. A hidden entry with `cover` is refused ("a hidden entry must look like floor").
- `balance.lint_map()` warns about "cover on an opaque cell never applies" for a legend entry that is opaque (explicitly, or by blocking without `opaque: false`) and has cover.
- The editor's legend form gets the field with help text. The map pane's cell description adds "low cover" or "high cover".

## Risks / Trade-offs

- [The bar's tables stop hiding people] → intended, and measured by the batch gates and the bar simulations.
- [`exposure()` gets slower] → `cover_of()` costs a short line walk per shooter and cell, cached per map; the timing benchmarks run for the batch.
- [Cover next to the attacker is ignored, which can surprise] → the manual explains it with a picture of a table between two shooters.

## What changed in practice

- **`COVER_SHARE` is 0.2, not 0.25.** At 0.25 high cover (2 points) takes half the shot's threat off, exactly
  `REACH_SHARE` (0.5), so a cell in sight behind a counter would have been as safe as one out of sight; the spec says
  out of sight stays safer than any cover. 0.2 per point keeps high cover at 0.4.
- **The hidden-entry message.** "a hidden entry must look like floor (no cover)" is a message of its own, so the
  existing "(no blocks, cost or opaque)" one (and its spec scenario) stays as it was.
- **Where the summary says it.** "<target> ducks behind <feature>, and it takes the blow" on a miss, "..., not quite
  far enough" on a hit (the design's "the shot smacks into the table" names the thrown thing, which a thrown chair
  and a shot both have to fit).
- **The cell's words.** `mapview.terrain_mark()` says the cover with the cost in one bracket: "a table (climb 2, low
  cover)", in the legend and the cell's description alike.
- **"Highest without stacking"** can only ever pick one cell: on a straight flight line only the last cell before the
  defender is next to them. `cover_at()` still takes the highest of the cells it checks.

## Results (the batch's gates: add-act-then-move, add-ai-personalities, add-cover)

Measured once for the batch on the branch `changes/ai-batch-act-then-move-personalities-cover`, Windows, 10 workers,
against origin/main (37a4c18) on the same machine.

- **Tests:** `uv run pytest -n auto` green (bar the known `test_editor.py::test_strength_panel`, environmental on
  Windows); `tests/stress.sh 5` over the TUI files.
- **Strength gates** (`tests/bench_quality.py --what versus`, the new side's share with its 95% interval):
  - `THEN_PER_ACTION=0,2`, 400 mirror duels on the arena: 48.9% (44.0% .. 53.8%): passes.
  - `THEN_PER_ACTION=0,2`, 100 mirror fights 3 a side on the bar: 52.0% (42.2% .. 61.8%).
  - `COVER_SHARE=0,0.2`, 100 mirror fights 3 a side on the bar: 50.0% (40.2% .. 59.8%).
  - `_NEUTRAL_STYLES=1,0` (styles off against on), 100 mirror fights 3 a side on 20x20: 48.0% (38.2% .. 57.8%).
    Duels don't measure styles: rating duels play neutral by design.
  - The bar fights were first started at the bench's default (200 fights, 12 a side) and stopped: at about 1.5 s a
    deep pick it is a run of many hours. 3 a side is the size the stall gate uses.
- **Timing** (`tests/bench_grid.py --check`): the only miss is `camps10` 50x50 48 fighters (1485 ms against the
  250 ms target), which misses on origin/main too (1377 ms). The first run also missed both bar scenes (1309 ms and
  2383 ms against 1000 / 2000): the then-moves made `choose()` in the rollouts score every compulsion three times.
  `value(..., memo=)` (kept by `choose()` and `rank_moves()`: a then-move reuses its base move's parts) brought them
  back to 950 ms and 1712 ms (origin/main: 846 ms and 1566 ms). Moves per suggestion rise by up to 60% in the
  scenes with room to step after acting (bar 12: 115 to 185).
- **Deathmatch** (`--what deathmatch --seeds 100`): acts at a fixture 0.2% (origin/main 0.4%), first blows at a trap
  0% (1%), finished 100/100 (100/100), rounds mean 16.5 (16.7).
- **`tests/frozen_ai.json`** refrozen in the batch's last commit.
- **Roster ratings** (`uv run python -m engine.rating data/fighters/*.json --creature wolf --creature cyclops -n 30`):

  | Fighter | before | after |
  | --- | --- | --- |
  | aida_grassi | 5.5 (5.3-5.6) | 5.3 (5.2-5.5) |
  | aria_calder | 5.1 (4.5-5.3) | 5.2 (5.0-5.4) |
  | britney_rogers | 4.8 (4.6-5.0) | 5.0 (4.5-5.3) |
  | daisy_murray | 5.5 (5.3-5.7) | 5.5 (5.3-5.7) |
  | hatsumi_masane | 5.5 (5.4-5.6) | 5.5 (5.3-5.6) |
  | irina_prikhodko | 3.6 (3.5-3.8) | 3.6 (3.5-3.8) |
  | julia_hartman | 5.4 (5.3-5.5) | 5.3 (5.2-5.5) |
  | lola_corredor | 4.8 (4.6-5.5) | 4.8 (4.6-4.9) |
  | luz_avalos | 5.9 (5.7-6.2) | 5.9 (5.7-6.2) |
  | marie_claire_girardot | 3.8 (3.6-4.0) | 3.8 (3.6-4.0) |
  | pete_rammer | 8.3 (7.6-9.5) | 8.3 (7.6-9.5) |
  | zoie_ross | 5.5 (5.4-5.6) | 5.4 (5.3-5.6) |
  | zoya_mitchell | 9.6 (9.5-9.7) | 9.9 (9.7-10.1) |
  | wolf | 6.2 (6.0-6.4) | 6.2 (6.0-6.4) |
  | cyclops | 11.6 (11.2-12.0) | 11.6 (11.2-12.0) |

  Ratings duel on the arena (no terrain, no cover) and play neutral, so only the move after the action moves them:
  within 0.3 of a level, the largest for Zoya Mitchell (a shooter who can now shoot and step back).
