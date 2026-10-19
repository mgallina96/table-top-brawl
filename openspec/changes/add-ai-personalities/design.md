## Context

`ai.value(a, actor, target, obj, scene, sides, lethal, why, ct, shallow)` builds a move's score from labelled parts (
`add(label, x)`): damage (`"85% x 3.5 damage"`, `"can finish them"`), conditions inflicted (by name, `"... on a crit"`),
submission holds (`"hold (n of m)"`), compulsions, `"into a clinch"`, `"closing in"`, `"backing off"`, the actor's own
costs (`"stamina"`, `"... on a miss"`, `"self damage"`, `"self: <cond>"`) and gains (`"rid of ..."`, `"getting up"`, a
pick-up). `suggest()` ranks moves by that heuristic, then plays the top `SIM_TOP` through `resolve()` (`lookahead()`,
judged by `evaluate()`), adding `LATER` parts the playout can't see. `engine/rating.py` duels use `choose()`, heuristic only.

Sheets have `style` (one of `balance.STYLES`: brawler, grappler, dodger, trickster, tank); only the builder's lint reads
it today.

## Goals / Non-Goals

**Goals:**

- An AI-played fighter's choices lean towards their style, mildly: legality and the situation still dominate.
- Neutral style = exactly today's numbers.
- Strength ratings unchanged.

**Non-Goals:**

- New styles or per-character weight tuning in the sheet.
- Changing `evaluate()` (how good an outcome is doesn't depend on taste).

## Decisions

1. **Knobs on parts, not on actions.** `add()` gets a knob for each part: `damage` (damage and finishing), `grapple` (
   holds, pins, `into a clinch`), `debuff` (conditions inflicted on an enemy, compulsions), `defense` (stances, backing
   off, conditions avoided or removed on self), `risk` (`on_miss_self`, `self_damage`; a factor above 1 makes the
   fighter more careful), `stamina` (the stamina cost). `STYLE_WEIGHTS = {style: {knob: factor}}` with factors in
   0.7–1.5, e.g. brawler damage 1.2 / risk 0.7, grappler grapple 1.5, trickster debuff 1.4, dodger defense 1.5 / risk
   1.5, tank defense 1.5 / stamina 0.7. Rationale: the parts already exist and are labelled, so the change is local and
   explainable. Alternative: per-category bonuses (`strike`, `grapple`, ...); rejected, categories are too coarse (a
   `dirty` move can be damage or debuff).

2. **Where the style comes from.** `style_of(c)` = `ai_style` if set, else `style`, else neutral; unknown values play
   neutral. `ai_style` exists so a sheet's builder style (which also drives the stat budget) can differ from how the AI
   plays them. It is validated by the schema like `lethality` (one of the styles) and edited in the sheet form.

3. **Lookahead: neutral judgement plus the style's delta.** The playout's score stays neutral (`evaluate()`), and each
   played-out move gets `styled heuristic − neutral heuristic` added. Rationale: outcomes are facts, preferences are
   taste; without the delta the playout would wash the style out for the top moves. Alternatives: styling `evaluate()` (
   rejected: it would change what "better off" means), or styling only the candidate pick (rejected: the playout would
   reorder them neutrally anyway).

4. **Ratings stay neutral.** `rating.duel()` passes the neutral style to the AI explicitly. Rationale: a rating should
   measure the sheet, not the AI's taste, and the roster calibration (`tests/test_rating.py`) stays valid. Alternative:
   let the style be part of strength; rejected for now, it would move every rating and mix two questions. The rating
   panel doesn't need to change.

5. **Explanation.** `explain()` adds "as a <style>" when the actor has a non-neutral style, and the parts list shows the
   scaled amounts.

## Risks / Trade-offs

- [A strong factor makes silly picks, e.g. a grappler clinching from across the room] → factors capped at 0.7–1.5;
  legality still filters impossible moves; tests check the top move in clear positions only.
- [Ratings drift if a style leaks into duels] → neutral style passed explicitly, and a test asserts identical ratings
  with and without styled sheets.
- [Knob tagging misses a part] → untagged parts count as neutral (factor 1), so a missed tag only means less
  personality, never a wrong number.

## Open Questions

- Should the rating panel offer a second, styled rating later ("plays like 5.4 as a grappler")? Not in this change.

## What changed in practice

- **A liked knob divides a cost.** Decision 1 scales every part by its knob's factor. For the liked knobs (damage,
  grapple, debuff, defense) that made a cost worse for the style that likes it: a dodger's "backing off" (−2, a
  `defense` part) would have been −3. `styled()` multiplies a gain and divides a cost for those knobs; `risk` and
  `stamina` (costs by nature) multiply, so a factor above 1 is more careful, below 1 more reckless, as designed.
- **Getting up when not prone** (−5) stays untagged: it is a wasted turn, not defense.
- **`potential()` and `compel_worth()` score neutrally** (`style=NEUTRAL`): they feed `evaluate()`'s position term and
  a compulsion's worth, judgements the design keeps free of taste.
- **The tie test of the playouts** (`apart()`) compares the runs with each move's `style_delta` added, so a styled
  favourite isn't marked tied with a move it clearly beats once the taste is counted.
- **`suggest(..., style=)`** works through `playing_as()`, and `rating.duel()` through `neutral_styles()`, which also
  holds in the rating's worker processes (the duel sets it itself).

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
