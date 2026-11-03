## Why

A world is meant to be DMed: by the user for themselves first (testing, solo play), then for other players at a
table. The DM needs to see everything, judge how dangerous things are, and change the world and the chronicle during
play, with every intervention recorded so the chronicle still replays.

## What Changes

- **DM commands** as chronicle entries with `by: "dm"`: set or clear a world flag, give or take items and money, change
  a fighter's HP or wounds, put the party anywhere, change an NPC's attitude, fate or home, reveal or hide cells and
  entries, spawn an encounter where the party stands, change a recorded fight's result, clear a place's memory, say a
  line in the log, and advance or stall an arc. Each is told by the narrator, or kept as a **hidden DM note** that only
  the DM view shows.
- **`fights-world`**, a new command line on a chronicle folder: `status`, `list`, one subcommand per DM command, and
  `undo` (the DM's last entry). Output is plain text, or JSON with `--json`.
- **The DM menu** (`M` in the world screen's DM view): the same commands from a list, each with a small form.
  **Player and DM undo are separate**: the player's `u` never takes back a DM entry; the DM menu's undo takes back the
  last entry if it is the DM's.
- **The danger overlay** in the DM view, beside the risk overlay (`R` cycles none, risk, danger): every entry to a place
  tinted by its difficulty band for the party as it is now, every painted encounter area by its table's band, computed
  progressively in a background worker from `engine/difficulty.py`; the cursor shows the band and its range.
- **Editing the world during play**: `E` in the DM view opens the editor on the world, at the place (or NPC) under the
  cursor; when the editor closes, the world is read again and the chronicle's load check reconciles, its warnings in
  the log.
- **The DM app**: `uv run fight --dm <chronicle folder>` opens the same chronicle as the DM: always the DM view, the DM
  menu, the overlays, `E`; no player commands. While a DM app is open on a chronicle (a heartbeat file), the players'
  world screen can't turn the DM view on, and both screens pick up each other's entries through the existing lock and
  refresh. A fight in progress is the players'; the DM app shows it read-only and acts on the chronicle only.

## Capabilities

### New Capabilities

- `dm-tools`: the DM commands, hidden notes, `fights-world`, the DM menu, the danger overlay, editing during play, the
  DM app.

### Modified Capabilities

- `chronicles`: DM entries in the log, their undo, hidden notes left out of the player's log and the narration.
- `world-encounters`: the DM view's overlays cycle between risk and danger.
- `editor`: `--open` to open the editor on a world's place or NPC.

## Dependencies

`world-and-chronicle`, `rest-and-risk`, `party-and-scenario-rating`, `peace-mode` (merged). The money, NPC, flag and
arc commands need `money-and-loot`, `trade`, `npcs-and-shops` and `arcs` (pending, to be merged before this change is
built; task 0.1 matches names to their code). If `roaming-encounters` is merged by then, the DM gets commands to spawn,
move and remove a roaming group (an optional task).

## Impact

- New `src/fights/engine/dm.py` (the DM commands' checks and effects, the heartbeat, the danger jobs);
  `src/fights/engine/world.py` (the new ops in `why_not()`/`apply()`, `told()` words, hidden notes, undo by author).
- New `src/fights/dmcli.py` (`fights-world`, an entry point in `pyproject.toml`).
- `src/fights/ui/fight/world.py` (the DM menu, overlays, `E`, the DM app mode, the heartbeat watch), a new
  `src/fights/ui/fight/dm.py` (the menu and its forms); `src/fights/fight.py` (`--dm`).
- `src/fights/editor.py` (`--open`).
- Docs: a manual page for DMing, `command-line.md`, `worlds.md`, `keys.md`; generated references;
  `docs/dev/scenarios.md` (two writers, the heartbeat).
