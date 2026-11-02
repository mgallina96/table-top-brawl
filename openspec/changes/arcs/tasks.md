## 0. Before starting

- [ ] 0.1 Read the archived designs' "What changed in practice" of `money-and-loot`, `trade` and `npcs-and-shops`
  (and the current `dialogue`, `npcs`, `chronicles` specs) and rename this change's hooks to the code they merged: the
  world flags list, the dialogue effects and their validation, the `talk` entry's results, the provider's `ctx`

## 1. Data and lint

- [ ] 1.1 `schema.py`: the world's `arcs` (`id`, `campaign`, `start`, `places`), field help for the manual's
  generated reference; a campaign step's `deadline`, `late` among `next` results
- [ ] 1.2 `balance.py` / the world lint: the arc checks (campaign, steps and places both ways, unknown place in a
  hook, id clashes; warnings for a shared place and a dotted world flag); the campaign lint's two deadline warnings
- [ ] 1.3 Tests: Night Shift in Harbor County, a step with nowhere to happen, two stories in one bar, standalone as
  before, a deadline with nowhere to go

## 2. Arcs in the chronicle

- [ ] 2.1 New `src/fights/engine/arcs.py`: hooks, the pending step at a place, the full flag name of a plain name,
  `since` and due, the late transition, starting and ending an arc
- [ ] 2.2 `world.py`: `arcs` in the chronicle state; `begin` at the start; `{"enter"}` hooks and the pending-step lookup
  on `enter` (played through the place machinery, `place_result` with `arc`, `step`, `go`); `{"flag"}` hooks after
  flag-setting entries; the late check in `move`, `wait`, `sleep` and long turns (after the clock, before encounters),
  recorded as `late`; replay and undo of all of it
- [ ] 2.3 The load check: dropped arcs, stalled arcs, clearing a stall with `since` restarted
- [ ] 2.4 `told()`: a new story, a step's result, too late, an arc's end (no digits, never "turn")
- [ ] 2.5 Tests, one per scenario: from the beginning, walking in on it, the alley tonight, a brawl at the Lantern,
  sparing the boss, an ending, two days to reach the park, just in time, taking back the wait, reading a world flag,
  the park was deleted, back again, too late, undoing a start, replayed as recorded

## 3. Dialogue

- [ ] 3.1 The `start_arc` effect (validation by the provider check, greyed when started), arc flags in `needs`
- [ ] 3.2 Tests: any work going, asked twice, gossip about the boss

## 4. Screens

- [ ] 4.1 The world screen: `j` opens the journal screen; entries to a place with a pending step marked when seen; the
  DM view's ids
- [ ] 4.2 The editor: arcs in the world form (campaign, start, the step-to-place rows); `deadline` and `late` in the
  campaign form
- [ ] 4.3 Tests (`tui_fight` / `tui_editor`): looking it up, placing the story, a step left out

## 5. Content

- [ ] 5.1 Night Shift campaign (modern-city): `park` gets `"deadline": 2`, a `late` option to a new ending
  `too_late_park` (a loss: the wolves had their fill); the setting lint clean
- [ ] 5.2 Harbor County: a place `the_warehouse` (Up on the Mezzanine) with its entry on the city map; the arc
  `night_shift` (start `talk`, places `alley` → `back_alley`, `park` → `the_park`, `mezzanine` → `the_warehouse`);
  Vince's choice "Any work going?" with `start_arc night_shift`; `uv run fights-balance --lint` clean

## 6. Docs

- [ ] 6.1 Manual: `worlds.md` (arcs, hooks, steps at places, deadlines, flags, the journal), `campaigns.md`
  (`deadline`, `late`), `editor.md`, `keys.md`; rerun `uv run python docs/manual/generate.py`
- [ ] 6.2 Screenshots: a new `journal` recipe, `uv run python docs/manual/screenshots.py --only journal`; rerun the
  world screen's recipe if the entry mark shows
- [ ] 6.3 `docs/dev/scenarios.md`: arcs (why flags are prefixed in one list, where the late check sits in an entry and
  why, why a stall restarts the deadline)
- [ ] 6.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
