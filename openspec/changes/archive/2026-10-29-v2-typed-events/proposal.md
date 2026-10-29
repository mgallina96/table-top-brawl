> Part of V2 (see `docs/v2/plan.md`, change #4): based on and merged into branch `v2`. Assumes `v2-fighter-ids` (#1)
> and `v2-fight-state-value` (#3) have landed.

## Why

`resolve()` reports a turn as prose-shaped strings plus a loose dict. Every fact is written twice and read back by
parsing:

- **32 flag strings** (30 `flags.append` sites in `src/fights/engine/resolve.py`, plus the CLI's `warning: ...` and
  `forced: ...`), half of them `<name>:<tag>`, the rest free text with numbers in it ("Dario loses 2 HP to bleeding",
  "Dario takes 3 damage from the hold", "Aida is kept down by Dario, Zoya").
- **About 55 `ev[...]` keys**, written wherever the branch of `resolve()` that knows them happens to be (`moved`,
  `pushed`, `pushed_from`, `landed_place`, `fell`, `cover`, `kept_down_by`, `submission_progress`, `released`,
  `terrain`, ...), plus scratch keys (`_path`, `_mid`, `_crossed_after`) that leak into the record until removed.
- **The readers parse the strings back:** `summary_flag()` splits `name:tag`, `_plain_flag_words()` takes numbers
  out with regexes, `_suffix_flag()` / `_beat_flag()` match suffixes, `balance.simulate()` splits on `:` to count
  "defender down", `mapview.callout_specs()` builds `f"{target}:{flag}"` to find "dead" / "down!" / "out cold",
  `tests/invariants.py` splits flags for coverage. A name with a colon in it, or a new free-text flag with a number,
  breaks them silently.
- **Names inside the strings.** After `v2-fighter-ids` the state holds ids, but the flags still carry display names, so
  nothing can tell two fighters of the same name apart.

Change #6 (`v2-effect-steps`) needs a place for each step to report what it did. Today that place is "append a string
and add a key"; it should be "emit an event".

## What Changes

- **Typed events.** A new engine module `src/fights/engine/events.py` defines one frozen dataclass per fact (about 40
  types: `Moved`, `Attacked`, `Checked`, `Damaged`, `ConditionApplied`, `Down`, `Died`, `KeptDown`, `Locked`,
  `Compelled`, `Fled`, `Dropped`, `TerrainEffect`, ...; the list is in design.md). Fighters are referenced by id.
  Each event serialises to `{"type": "<Name>", ...fields}` and back.
- **`resolve()` and `upkeep()` return an `Outcome`** (the turn's header: actor, action, target, object, category,
  result; its `events` in the order they happened; the actor's and target's state snapshots; `names`, id to display
  name at resolve time). The `flags` list and the `ev` dict go; every site that appended a flag or set a key emits an
  event instead.
- **Narration becomes templates per event type.** A new engine module `src/fights/engine/narration.py` takes over
  `summary()`, `beat()`, `narration_line()`, `move_sentence()`, `positions_prose()`, `Namer`, `where()`, `severity()`
  and the tables (`SEVERITY`, `FLAG_TEXT`, `REMOVED_TEXT`, `DOWN_KEEPS`) from `resolve.py`. Each event type has its
  summary words, its beat words, its legacy flag (or none) and the record keys it fills, in one registry. The string
  parsing goes: `summary_flag()`, `_flag_said_elsewhere()`, `_tagged_flag_words()`, `_plain_flag_words()`,
  `_HP_FLAGS`, `_HOLD_FLAGS`, `_suffix_flag()`, `_beat_flag_hp()`, `_beat_flag_hold()`, `_beat_flag_will()`,
  `_beat_flag()`.
- **Prose and the public JSON stay the same.** The CLI's outcome JSON (the narrator's contract) is built by
  `narration.record(outcome)`: every key it prints today (`summary`, `beat`, `flags` with the same strings, `damage`,
  `moved`, `fell`, `nerve_check`, ...) derived from the events, plus two new keys, `events` and `names`. A golden
  snapshot of the summaries, beats, flags and narration lines of seeded fights is recorded before the change and must
  come out byte-identical after it.
- **Readers move to events:** the fight screen's log (the `! <flag>` lines, the checks, the contests), the callouts,
  the animation, the AI's and the rating's "did they flee", `balance.simulate()`'s tallies, and the tests.
- **No prose in `resolve()`.** `summary` and `beat` are no longer built at the end of every `resolve()`; callers that
  show them call `narration.summary(out)` / `narration.beat(out, grid)`. AI playouts and ratings skip the prose.

Nothing a player sees changes: the same summaries, beats, log lines, callouts and toasts. Dice are drawn in the same
order, so the AI reference snapshots and the ratings are unchanged.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `narration-output`: the outcome is a header plus typed events; summary, beat and flags are rendered from the events
  by templates; the record is the events' JSON view and gains `events` and `names`.
- `resolve-cli`: the outcome JSON carries `events` and `names` beside every key it printed before.

## Impact

- New: `src/fights/engine/events.py` (the event types, `to_json()`, `event_from_json()`, `Outcome`),
  `src/fights/engine/narration.py` (the templates, `summary()`, `beat()`, `flags()`, `record()`, the map in words).
- `src/fights/engine/resolve.py`: every `flags.append` and `ev[...] =` site emits an event; the `flags` parameter (45
  helpers: `knock_down`, `settle`, `apply`, `hurt`, `submit`, `walk`, `enter_cell`, ...) and the `ev` parameter (33)
  become one `emit` (the turn's event list); `_new_event()` becomes the `Outcome` header; `cmd_act` /
  `cmd_upkeep` print `narration.record()`; about 1 000 lines move to `narration.py`.
- Readers: `src/fights/fight.py` (`_log_action()`, the skipped turn, `after_turn()`), `src/fights/ui/fight/log.py`
  (`log_summary()`, `log_checks()`), `src/fights/ui/mapview.py` (`callout_specs()`, `OUT_FLAGS`, `build_animation()`
  and its helpers), `src/fights/engine/ai.py` (`roll_on()`, `lookahead()`: `fled`), `src/fights/engine/rating.py`
  (`duel()`: `fled`), `src/fights/engine/balance.py` (`simulate()`'s tallies).
- Tests: ~80 flag references across `test_resolve.py`, `test_submission.py`, `test_yield.py`, `test_callouts.py`,
  `test_fight.py`, `test_features.py`, `test_conditions.py`, `test_creatures.py`, `test_compel.py` and others move
  to event assertions; `tests/invariants.py` (`record()`, `check_parts()`, `narrator_text()`) reads events; new
  `tests/test_events.py` and the golden `tests/test_narration_golden.py`.
- Docs: `docs/dev/narration.md` (rewritten), `docs/dev/cli.md`, `docs/dev/engine.md`, `docs/dev/fight-screen.md`,
  `docs/dev/map-drawing.md`, `docs/dev/testing.md`, `docs/dev/ai.md`; the CLAUDE.md rule on the summary;
  `docs/manual/command-line.md` (the `events` and `names` keys).
- Data, sheets, `fight.state` and fight logs: no format change (outcomes are not stored today: `log.txt` and
  `narration.txt` are text).
