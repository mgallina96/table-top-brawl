## Context

- **The rating today** (`rating.py`): `duel(a, b, seed, pool)` plays two fresh copies on the default arena
  (`R.default_grid()`, 10 by 10), 4 cells apart, sides forced by `DUEL_SIDES`, each turn through `AI.play_turn()`
  (which already does upkeep for a fighter who can't act or is compel-stuck, then `cleanup`). `rung()` plays `n`
  fixed-seed duels against `balance.baseline(level)`, in worker processes when `jobs > 1`, results in seed order.
  `ladder()` walks from level 5, `estimate()` interpolates where the score crosses 50%, with a range from the binomial
  error `sqrt(0.25 / n)`. The duel picker `pick_choose()` passes an empty scene-tag set to `AI.moves()`, and duels run
  under `AI.neutral_styles()`.
- **Scenarios only run in the fight screen.** `fight.py`'s `scenario_setup()` needs a `Session` (a fight folder),
  spawns preset creatures as files in it (`R.spawn_creature(..., creature_dir)`), places entries by `at` and by zone
  (`_setup_zones()`, `nearest_zone_cell()`), and the app keeps the turn order (`roll_initiative()`,
  `slot_in_order()`), the rounds (`start_round()`), the waves (`bring_wave()`, `wave_cell()`) and calls the engine's
  `objectives.due_waves()` / `check_outcome()`. Everything but the Session and the widgets is plain logic that the
  engine can own.
- **V2 moved the scene into the map.** `wall_slam` and `press` need `target_near: ["wall"]`, `bark_rub`
  `self_near: ["tree"]`, `flee` `self_near: ["exit"]`: map features, not scene tags. The only scene tag a common action
  still asks for is `blinding` (`throw_dirt`). Defender requirements are predicates in `engine/steps/requires.py`
  (`target_tags` / `_any` / `_not`, `target_type`, `target_size`, `target_vs_self`), each with an `arrange()` hook that
  `balance.scenario()` uses to build a setup where an action is legal.
- **Campaigns** already decide a party's result in a scenario: `campaign.step_result(outcome, side)` (the party's side
  winning, or another side losing a `protect`, is a win).

## Goals / Non-Goals

**Goals:**

- A scenario played to its outcome without Textual or files, the same way the fight screen plays it.
- The difficulty of a scenario for a given party, fresh or as it is, with a band and a per-fighter breakdown.
- One absolute scale for parties, scenarios and packs, and a quick comparison on it.
- The useful parts of the four old rating changes, rewritten for V2.
- Progressive, stoppable, deterministic, parallel; the same result for any number of jobs and any batch progression.
- Every existing rating number, the duel loop and the frozen AI snapshots unchanged.

**Non-Goals:**

- The world DM view's danger overlay (`dm-tools`); only its engine call (`table_difficulty()`) is here.
- Predicting how a human plays: both sides are the AI, so every figure is relative and says so.
- Lookahead or `suggest()` in playouts (measured for duels: it buys no strength and costs a lot).
- A tag-matched ladder for type and size: changing the opponent's type or size changes what it is, not only what
  can be done to it. They are reported, not matched.

## Decisions

### The playout lives in the engine; the fight screen calls it

`engine/playout.py`:

- `setup(scenario, party, *, side=None, statuses=None, env="") -> Playout`: a frozen `FightState` (map, presets,
  slots, objects, sides, lethality, attitudes, scene tags), the `objectives.ScenarioState`, the objectives and waves,
  the preset refs and the party's ids. Preset and wave creatures come from `R.creature_sheet(R.creature_template(id),
  name)` (numbered like the fight screen's spawns), never files. `party` is a list of sheets (a creature is its
  `creature_sheet()`); `statuses` (by party index) replace a member's starting status, as a campaign step does.
- The **party side** is `side`, else the side of the scenario's first slot (the campaign rule). The party fills that
  side's slots in order; a smaller party leaves the last ones empty; a bigger one leaves its last members out (as the
  campaign's slot screen, by default). With `rest-and-risk`'s `party_zone`, every party member is placed at random in
  the zone (its rule), and slots are ignored. Slots on other sides stay empty: the result names them
  ("2 slots of the side blue left empty").
- `play(pl, dice, *, picker=None, max_rounds=MAX_ROUNDS) -> dict`: initiative (`dice.roll("initiative", c) +
  R.initiative_of(c)`, ties by `dice.tiebreak`, as `duel()`), the round loop, a wave's fighters rolling initiative and
  slotting into the order, `due_waves()` / `check_outcome()` after every played or skipped turn and at each round's
  start, `AI.play_turn()` for every turn (upkeep and cleanup included) with each fighter's lethality and attitude.
  `MAX_ROUNDS = 40`: no outcome by then is a draw. The result: `result` (`win`, `lose`, `draw` for the party, by
  `campaign.step_result()`), the outcome, the rounds, and per fighter `{side, party, down, dead, out_cold, fled, hp,
  max_hp, knockdowns, dealt, taken, used}`. `down` means went down at least once during the run, `dealt` is the HP
  the fighter's turns took off anyone else, `taken` the HP it lost.
- **Moved from `fight.py`**: the zone placement (`zone_rect`, `nearest_zone_cell`), `wave_cell()`'s rule, and the turn
  order (`roll_initiative`, `slot_in_order`) become engine functions; `fight.py` calls them, keeping only the Session,
  the log lines and the widgets. One rule, two callers, so a playout is the fight the screen would have shown with the
  AI on every side. *Alternative:* a separate copy of the rules in the playout. Rejected: they would drift, and the
  difficulty would rate a different fight.
- **The picker** is the duel's: `choose()` over `moves()`, no lookahead, no repeat penalty, with the state's scene tags
  (the playout's picker reads `env` from the state; the duel's `pick_choose()` gains an `env` argument, empty by
  default). Fighters play their **own styles and attitudes** in a playout (it predicts a fight), unlike the ladders,
  which keep `neutral_styles()` (they measure sheets).

### `skirmish()` beside `duel()`, never instead

`playout.skirmish(sides: list[list[dict]], seed, pool, *, grid=None, env=frozenset(), max_turns=None)`: two sides of any
size on the arena (or the given map), each side on a column, the two columns `DUEL_GAP` apart, members spread along the
column from the centre row, the columns swapped every other seed; the playout's loop without objectives, ending when a
side is out (every member down, dead, out cold or fled; a fled member counts as out, as in the duel). `max_turns`
defaults to `MAX_TURNS` times the fighters over two (turns are per fighter). *Alternative (the old change's too):*
`duel()` as the one-member case. Rejected again: it changes the dice stream, so every rating in the roster.

### Difficulty: runs, score, band

`difficulty.difficulty(scenario, party, *, n=RUNS, seed=0, side=None, statuses=None, env="", stop=None,
progress=None, jobs=1)`: run `i` uses `Dice(seed + i)`. `RUNS = 48`, played in batches of `BATCH = 8`; `progress()` gets
the partial result after every batch (a first answer after 8 runs), `stop()` aborts (None). Results are kept in run
order, so the final answer is the same for any `jobs`, and a partial answer after `k` batches is the same as `n = 8k`.

The party's **score** `S` = (wins + draws / 2) / runs, as the rating counts. **Deaths** `D` = party fighters dead per
run, averaged; **down share** `Dn` = the share of runs in which at least one party fighter went down. The band:

| band | when (first match) |
|---|---|
| `deadly` | `S < 0.5` or `D >= 0.5` |
| `hard` | `S < 0.8` or `D >= 0.1` or `Dn >= 0.5` |
| `easy` | `S < 0.95` or `Dn >= 0.1` |
| `trivial` | otherwise |

The **range**: the bands at `S - e` and `S + e`, `e = sqrt(0.25 / runs)` (the rating's error), with `D` and `Dn` as
measured; reported as "hard (easy to deadly)" when they differ. *Alternatives:* a single number (rejected: a DM asks
"will someone die", which a win share hides), or a Wilson interval (rejected: the rating's error is already the
project's convention, and the band edges are rough anyway).

The **breakdown** per fighter, both sides: the shares of runs in which they went down, died, were out cold, fled; their
mean HP left as a share of max; mean knockdowns; mean damage dealt and taken; their five most used actions. The party
part answers "Aida goes down in 40% of runs"; the foes' part "the mech does most of the damage".

`table_difficulty(entries, party, ...)`: each entry `{scenario, weight}` rated with `difficulty()` (the same seeds for
every entry), then `S`, `D` and `Dn` averaged by weight and banded the same way; the entries' own results come with it.
This is the call `dm-tools` makes for an area's danger.

### One scale: "level for N fighters"

- **Party level** (`party_level(party, ...)`): the party against a same-size party of `balance.baseline(L)` on the
  arena, through `skirmish()`; `ladder()` walks the rungs as for a duel rating and `estimate()` interpolates. A party of
  one is rated by `rate()`, so the scale is exactly the duel rating's.
- **Scenario level** (`scenario_level(scenario, size=None, ...)`): a party of `size` baselines at level `L` (default
  `size`: the party side's slots; with a `party_zone`, required) plays the scenario through the playout, and the ladder
  walks on the party's score. "Level 6 for 3": three level-6 people win it half the time. A scenario with no slot on
  its party side and no `party_zone` isn't rated ("no party side").
- **Pack figure** (`pack(creature, ...)`, from `add-pack-rating`): groups of 1 to `MAX_PACK = 6` copies against one
  `baseline(5)` on the arena, the reference rung only; the smallest group scoring at least 50%, else "more than 6".
- **Quick comparison** (`quick(party_level, scenario_level)`): the same `size` only, else refused ("simulate: the
  party has 2, the scenario rates for 3"). `d = party - scenario`: `d >= 2` trivial, `0.5 <= d < 2` easy,
  `-1 <= d < 0.5` hard, `d < -1` deadly. Labelled an estimate; the playout is the real answer.
- **Seeds** never overlap: difficulty run `i` is `seed + i`; scenario level `seed + 1000 * L + i`; party level
  `seed + 3_000_000 + 1000 * L + i`; pack `seed + 5_000_000 + 100_000 * k + i`; roster `seed + 7_000_000 + 1000 * j + i`.
  The existing duel ladder keeps `seed + 1000 * L + i`.

`ladder()` takes the rung function as an argument (today it calls `rung()` for a duel), so the party and scenario
levels reuse the walk, the big steps and the estimate unchanged.

### The old changes, kept and dropped

| Old change | Kept (rewritten for V2) | Dropped, and why |
|---|---|---|
| `add-pack-rating` | the multi-fighter loop (now `skirmish()`, on `AI.play_turn()`, which already does upkeep and cleanup); the pack figure at the reference rung; "a side is out" | "a group against one opponent walking the whole ladder" as the group's level: the party level (same-size baselines) replaces it, because one level-12 person is not what a party of three meets; its seed formula (new non-overlapping offsets); the open question (the editor computes the pack figure after the ladder, cancellable) |
| `add-roster-rating` | the roster comparison: fixed-seed duels against every sheet of the fighters folder but the rated one (by path, by name for an unsaved editor sheet), `ROSTER_DUELS = 20` each, "beats" at a score of 50%, the overall share; both sides with their own actions (`rating.fresh()` keeps them) | the scenario on the shipped roster (tests never read `data/`: rewritten on the fixture sheets); the "closest peers" open question |
| `tag-aware-rating` | the gated-actions report, now from the requirement predicates: an own action whose defender requirements the reference opponent (a medium humanoid with no tags) can never meet; the optional tag-matched ladder (opponents get every `target_tags` entry and the first `target_tags_any` entry of the character's actions, never a `target_tags_not` one), same seeds | the `hold_creature` example (it asks for size now, not tags); a separate tag-picking helper (each predicate's `arrange()` already knows what it asks for); the report now also names type and size requirements, unmatched |
| `rate-with-scene-tags` | ratings in a scene: `--env` tags passed to the state and to the picker (fixing `pick_choose()`'s empty set), default none; and rating on a given map (`--map`), default the arena | the standard scene (`wall`, `blinding`, `open`) and its second level: walls, trees and exits are map features in V2, so "a scene" is a map; `flee` needs an exit cell, not `open` |

### Surfaces

- **CLI** (`fights-rating`): `--party NAME` (repeatable: a sheet's name or path, or `creature:ID`) alone prints the
  party level; with `--scenario NAME` the difficulty (score, band and range, deaths, knockdowns, HP left, rounds, then a
  line per fighter); `--scenario` alone the scenario level; `--side`, `--size`; `--party-status FOLDER` takes the
  statuses from a campaign's `campaign.json` (a chronicle's once `world-and-chronicle` lands); `--quick` compares levels
  without a playout; `--pack` with `--creature ID` prints the pack figure; `--roster DIR` adds the
  roster line to each rated sheet; `--match-tags` the tag-matched level; `--map NAME`, `--env TAGS` for every duel and
  skirmish. `-n` is the runs (difficulty, roster) or duels per rung (ladders); `-j` the jobs. Every progress is printed
  on stderr when it is a terminal.
- **Editor**: the scenario form's right panel shows the scenario's level (progressive, a background worker, the
  rating's cache and stop) and, when a party is typed in its "Rate for" field (names, comma separated), the difficulty
  with the band, the numbers and the per-fighter lines. The strength panel adds, after the ladder: the gated actions
  (no duels), the roster line for a sheet, the pack figure for a creature; each computed after the level, in the same
  worker, cancellable.

## Risks / Trade-offs

- [Playouts are slow: seven fighters on a real map] → the duel's picker (no lookahead), batches with a first answer
  after 8 runs, workers, a round limit; the editor's level ladder is the expensive one and reports per rung.
- [Moving placement out of `fight.py` could change the fight screen] → the functions move as they are; the fight
  screen's scenario, wave and campaign tests are in the touched areas and run.
- [Thresholds are guesses] → they are constants in `difficulty.py`, named in the manual; retuning is a constant change.
- [A party "as it is" with dead members] → dead members are left out of the party before the playout; the result says
  who was left out.
- [Lethality decides deaths] → the scenario's and the sheets' lethality play as in the fight screen; the breakdown's
  death shares are only as lethal as the scenario is.
- [AI quirks (a stall, a loop) make draws] → a draw counts half and is reported; a scenario with many draws says so.

## Migration Plan

None: new modules and options. The four superseded change folders are removed in this change.

## Open Questions

- Should the editor rate a scenario's level automatically, or behind a key? Auto, like the strength panel; revisit if
  it is too slow on big scenarios.

## What changed in practice

- **`party_zone` is not there**: `rest-and-risk` hasn't landed, so the party always fills its side's slots (task 1.5's
  second half is left for that change). `ai-stances` has: a playout passes the presets' and wave fighters' attitudes
  to `play_turn()` as the fight screen does (a passive preset never attacks, tested).
- **The scenario level walks on the scenario's own score.** `rating.walk()` climbs while the score is at least one
  half, which is right for a character against stronger baselines and backwards for a party of stronger baselines
  against a fixed scenario. The rung function returns the scenario's score (one minus the party's), so the walk, the
  big steps and `estimate()` are shared unchanged; the result's `rungs` are turned back into the party's scores, and
  `beyond` "above" means no party up to level 20 wins it half the time.
- **The band range** is (the band at `S - e`, the band at `S + e`), printed "hard (deadly to easy)": the spec's
  "Nobody hurt" scenario (from `easy` to `trivial`) fixes the order, where the design's example read the other way.
- **Initiative in a playout is the fight screen's key** (total, bonus, tiebreak; `playout.roll_initiative()`, which
  the screen now calls), not the duel's (total, tiebreak): the playout is the screen's fight. `duel()` is untouched.
- **What moved from `fight.py`**: `zone_rect`, `in_zone`, `zone_cells`, `level_first`, `pairs`, `nearest_zone_cell`
  (re-exported by `fight.py` under their old names), `_setup_zones()`'s rule (`place_in_zones()`, taking a `place`
  callback so the screen places through its Session and the playout on a scene), `auto_cell()`, `entry_cell()`,
  `start_level()`, `zone_cell()`, `wave_cell()` (its exit fallback a callback), `roll_initiative()`,
  `slot_in_order()` and `APART_CELLS` (the fight map's constant now reads the engine's). The screen's methods keep
  their names and delegate. A fighter with neither `at` nor zone is auto-placed at the start of play, in turn order,
  as the screen's auto-placement does.
- **The playout's loop** mirrors `begin_turn()` / `after_turn()` / `_skip_turns()`: the dead skip without upkeep, a
  fighter who flees leaves the order (a wrap makes a round due) and the objectives are checked without an ended turn,
  and a fight with one fighter alive or nobody able to act ever again ends with no outcome (a draw, as the screen's
  `finish()`). A wave fighter with no free cell is auto-placed. Its result also carries each fighter's initiative key
  and the round a wave fighter arrived (the fourth dog's test reads them).
- **`difficulty()` and `scenario_level()` take a `grid`**: the editor rates the scenario on the map it holds, unsaved
  edits included. The editor's panel reads preset sheets, creatures and the common actions from disk (the engine's
  library); only the scenario, its map and the party typed are the editor's. Its cache is keyed by those, not the
  pool. The "Rate for" field matches the editor's sheets by name (any case), not creatures.
- **The editor's panel rates the party first**, then the level: the level ladder is the slow part, and a party typed
  in gets its first answer after one batch, as the spec asks. The rating is switched off in tests by
  `ScenarioRating.auto` (conftest; the `scenario_rating` fixture turns it on), as `Records.compute_rating` is for the
  strength panel.
- **The strength panel's old "Not used here" line** (own actions needing a defender tag) is replaced by the gated
  report, which also names type, size and size-against-yours requirements; `rate()` returns it as `gated`.
- **The command line's `-n`** defaults per mode (60 duels a rung, 48 runs, 20 duels a roster member, 40 skirmishes or
  16 runs a rung); `--party-status` takes the party from the campaign (no `--party` needed); progress is one line per
  step on stderr, only when it is a terminal.
- **Defaults**: `SCENARIO_RUNS = 16`, `PARTY_SKIRMISHES = 40`, `PACK_SKIRMISHES = 20` (the design named none).
- The four superseded change folders were already gone from `main`.
