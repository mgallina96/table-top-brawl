## Why

A world is meant to be DMed: by the user for themselves first (testing, solo play), then for other players at a
table. The DM needs to see everything, judge how dangerous things are, and change the world and the chronicle during
play, with every intervention recorded so the chronicle still replays.

## What Changes

- **DM commands** as chronicle entries marked `by: "dm"`: set or clear a flag, give or take items and coins, heal or
  hurt a fighter, move the party or an NPC, change an NPC's attitude or fate, reveal or hide a place, spawn an
  encounter here (a scenario on the spot), change a fight's result after the fact. Each is narrated, or kept as a
  hidden DM note, as the DM chooses.
- **A `fights-world` CLI** for those commands on a chronicle folder, plus `status` and `list`; the world screen's
  **DM key** opens the same commands in the app (solo DMing).
- **The DM view** (the overlay from `world-and-chronicle`) gains a **danger overlay** beside risk: each place's and
  each encounter area's difficulty for the party as it is now, from `party-and-scenario-rating`
  (`table_difficulty()` for areas), computed in a background worker.
- **A separate DM app** for table play: a second program on the same chronicle. The players see the shared screen
  with fog; the DM's terminal sees everything and issues commands; the players' screen picks up appended entries
  (`world-and-chronicle`'s lock and refresh).

## Capabilities

### New Capabilities

- `dm-tools`: DM commands, the CLI, the DM key, the danger overlay, the DM app.

### Modified Capabilities

- `chronicles`: DM entries, hidden notes.
- `world-encounters` (from `rest-and-risk`): the danger overlay beside risk.

## Dependencies

`world-and-chronicle`, `rest-and-risk`, `party-and-scenario-rating`. The NPC and arc commands need `npcs-and-shops`
and `arcs` (they can come in a follow-up).

## Open questions

- Ship the DM app in this change, or a later one (the CLI and the DM key first)?
- Can the DM edit the world from inside the app (open the editor on the current place), or only between sessions?
