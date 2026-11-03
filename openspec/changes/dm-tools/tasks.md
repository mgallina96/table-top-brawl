## 0. Before starting

- [x] 0.1 Read the archived designs' "What changed in practice" of `money-and-loot`, `trade`, `npcs-and-shops` and
  `arcs` (and `roaming-encounters` if merged) and the current specs; rename this change's hooks to the merged code:
  object and money names, world flags, NPC facts (attitude, fate, home), arc state (`go`, stall), place facts, the
  encounter machinery `dm_spawn` reuses

## 1. Engine: DM commands

- [x] 1.1 `src/fights/engine/dm.py`: `why_not()`/`apply()` for every `dm_*` op (flag, give, take, hp, wounds, put,
  npc, reveal, hide, spawn, result, forget, say, arc), dispatched from `world.py`; `note` and `hidden` on any DM entry
- [x] 1.2 `world.py`: `told()` words for each op (no digits, never "turn"; `dm_say` as written), hidden entries left
  out of the player's log and the narration, the DM list with notes
- [x] 1.3 Undo by author: the player's undo refuses DM entries, the DM's undo refuses the player's, `reconcile` and a
  begun `dm_spawn`
- [x] 1.4 Refuse party commands while the party is in a fight
- [x] 1.5 Tests, one per scenario: a gift, never a kill, somewhere else, a wall is no place, not during a fight, an
  ambush out of nowhere, a place forgotten, a flag cleared, a secret, the DM speaks, taken back, not yours, not the
  player's either, replaying the DM, a hidden entry replays too, a reconcile stays

## 2. fights-world

- [x] 2.1 `src/fights/dmcli.py` and the `fights-world` entry point: `status`, `list`, one subcommand per op,
  `--hidden`, `--note`, `--json`, `undo`; the load check on open, the lock and `seq` race on append
- [x] 2.2 Tests: from the command line, refused on the command line

## 3. The world screen and the DM app

- [x] 3.1 The DM menu (`src/fights/ui/fight/dm.py`): the ops with their forms, Hidden, Note, Undo DM entry; `M` in
  the DM view only
- [x] 3.2 The danger overlay: `R` cycles none, risk, danger; a background worker over `difficulty()` and
  `table_difficulty()` for the party as it is, nearest first, progressive, cached by `seq` and the world file's mtime;
  the cursor's line
- [x] 3.3 `E`: the editor as a child process through an injectable launcher (suspend where possible, a new console
  elsewhere), the world re-read on its mtime change, the load check and its warnings
- [x] 3.4 `uv run fight --dm <folder>`: DM mode (the DM view locked on, no player keys), the heartbeat file
  `chronicle.dm`, the players' screen refusing `D` and titled "DM present" while it is fresh, "the party is in
  <place>" during a fight
- [x] 3.5 Tests (`tui_fight`, a fake second writer appending through the chronicle, a fake editor launcher, a fake
  rating for the overlay): through the menu, how bad is the alley, ratings follow the party, cycling, a place added
  mid-play, a map pulled from under the party, two terminals, no peeking, the DM left, a player move under the DM's eyes

## 4. Editor

- [x] 4.1 `--open world:<world>[/<id>]`: the world form scrolled to the place, entry or NPC; a warning for an unknown
  one
- [x] 4.2 Tests (`tui_editor`): straight to the bar, nothing by that name

## 5. Optional: roaming groups

- [x] 5.1 If `roaming-encounters` is merged: `dm_roam_spawn {group, map, cell}`, `dm_roam_move {group, cell}`,
  `dm_roam_remove {group}` with their words, the menu forms and a test each; otherwise record it as not done

## 6. Docs

- [x] 6.1 Manual: a new `dm.md` (the DM view, the menu, the overlays, editing during play, the DM app, `fights-world`),
  `command-line.md` (`fights-world`, `fight --dm`, `editor --open`), `worlds.md`, `keys.md`; rerun
  `uv run python docs/manual/generate.py`; a screenshot recipe for the DM menu and the danger overlay
- [x] 6.2 `docs/dev/scenarios.md`: two writers on one chronicle, the heartbeat, why DM party commands wait for a
  fight's end, undo by author
- [x] 6.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
