## Context

Campaigns (`src/fights/engine/campaign.py`, `src/fights/ui/fight/campaign.py`) already run a party through scenario
fights: a party screen, a slot screen limited to the living party, a `StepApp` (the fight screen ending at its
outcome) whose fight folder sits beside `campaign.json`, `carry()` between steps, resume of the step in progress.
Two things stand in the way of a living world:

- `campaign.json` stores the campaign record as loaded (`"campaign": self.record`): the graph is frozen into the
  save, so an edit never reaches a run.
- The campaign state is rewritten in place (`RunState.save()`): there is no log, no undo, no replay, and nothing else
  can safely write to it.

A fight's `Session` (`session.py`) already has the shape we want one level up: a log of entries with the dice each
rolled, a state file written after each, replay and undo.

The `settings` change (written alongside) turns the data folder into settings with `extends` and `hide`; this change
assumes its library folders and adds `worlds/` to them. The `rest-and-risk` change will add waiting, sleeping and
encounters on top of the clock defined here.

## Goals / Non-Goals

**Goals:**

- A world: a tree of overworld maps of different time scales, with places to enter as fights.
- A chronicle that keeps only facts by id, reads the world fresh, and survives the world being edited.
- A command log with undo and replay, open to a second writer.
- Walking the party as one token at its average pace; a clock in half-days.
- The DM can see everything (a view toggle); the player sees what the party has seen.

**Non-Goals:**

- Resting, healing, waiting, sleeping, risk and encounters (`rest-and-risk`). In this change nothing heals between
  places.
- Peace mode inside a place, NPCs, dialogue, shops, money, loot, containers (later changes).
- Arcs (campaigns hooked into a world) and flags in a world. A world has no flags yet.
- DM commands (teleport, set the clock, spawn): the log is ready for them (`by: "dm"`), the commands come with
  `dm-tools`. The DM view in this change only shows.
- A separate DM app or networked play. Only the log's rules that make it possible later are in.
- Painting entries' zones with the mouse in the editor: zones are typed (as in the JSON) in this change.
- Overworld maps with `levels`.

## Decisions

**A world is a file of ids, not a folder.** `worlds/<uuid4>.json` like every other record:

```json
{
  "name": "Ashford",
  "briefing": "...",
  "party": {"size": 2, "roster": [{"sheet": "..."}]},
  "start": {"map": "region", "at": [4, 6]},
  "maps": [
    {"id": "region", "map": "Ashford Region", "turn": 14, "sight": 2,
     "entries": [{"id": "to_town", "name": "Ashford", "zone": [10, 3, 12, 5], "to": {"map": "town"}, "arrive": [1, 8]}]},
    {"id": "town", "map": "Ashford Town", "turn": 1,
     "entries": [{"id": "bar_door", "name": "The Anchor", "zone": [6, 2, 6, 2], "to": {"place": "anchor"}}]}
  ],
  "places": [{"id": "anchor", "name": "The Anchor", "scenario": "Bar Brawl", "side": "A", "briefing": "...",
              "win_text": "...", "lose_text": "...", "once": true, "done_text": "The bar is quiet now."}]
}
```

`map` is resolved like `--map` (a file, its file name or its name); `scenario` like `--scenario`. The ids are the
keys a chronicle stores, so renaming a map file or a scenario never breaks a save; renaming an id does, and the load
check says so. *Alternative:* one file per overworld map with its own entries. Rejected for now: one file is one form
in the editor and one lint; a world big enough to need splitting can get `include` later without touching saves.

**Maps form a tree rooted at the start map.** Every map other than the start map is the `to` of exactly one entry,
and no entry leads back to the start map or to an ancestor. Leaving by an exit therefore has one obvious target: the
parent map, at the entry that leads down (its first standable cell, scanning the zone row by row). Arriving on a
child map puts the party at the entry's `arrive`, else on the child map's first exit-tagged cell, else its first
standable cell. *Alternative:* a graph (a road from the city's east gate straight to the next city). Rejected:
"leave" would need a choice and a fallback for each edge; a tree covers region → city → district, and a later change
can add named exits that point at an entry.

**Overworld maps are ordinary map files.** Same format, same map editor, same tilesets. Exits are the existing
`exit`-tagged legend entries. The rules on them are the overworld's own: no fighters, no objects, no cell effects
apply; cost and blocking do (a river costs 3, a wall blocks). Levels are refused on an overworld map (the lint),
because a tree already nests scales and stairs would need their own rules.

**The chronicle copies the shape of a `Session`, not of `RunState`.**

```
<logs>/2026-11-02_201500_chronicle/
  chronicle.commands     header line, then one JSON line per entry
  chronicle.state        the state after the last entry (version, seq), written atomically
  place1_anchor/         a fight folder per place played (fight.state, fight.commands, fight.settings, ...)
```

The header holds the format, the world's file stem (its uuid) and name, the setting's name, the seed, and the
party picked. An entry is `{"seq": n, "op": ..., "by": "player" | "dm", ...args, "rolls": [...]}`. `rolls` is the
fight log's dice record (empty for every command of this change; `rest-and-risk`'s encounter rolls go there).
*Alternative:* keep `CampaignState` and rewrite `campaign.json`. Rejected: the user wants undo, a DM who intervenes
and, later, a DM app writing to the same playthrough; a log gives all three, and the fight code already proves the
pattern.

**Facts only; the world is read fresh.** `chronicle.state`: `{version, seq, world, setting, fighters: [{id, name,
sheet, creature}], party: [ids], status: {id: status}, control: {id: "ai"|"player"}, dead: [ids], at: {map, cell},
clock: int, seen: {map id: [[x, y], ...]}, done: [place ids], history: [{place, name, folder, result, text, clock,
fighters}], current: {place, folder, fighters} | null, over: bool}`. Nothing of the world file is copied in; history
keeps the place's name as it was, for the story. A pure `apply(state, entry, world)` makes the next state; `replay`
folds the log from the opening state.

**Commands are values with a legality check.** As in the rules, `why_not(state, world, command)` and
`apply(state, world, command, dice)` are one walk of the same checks, so what the screen offers is what applies:

| op | args | legal when | does |
| --- | --- | --- | --- |
| `move` | `to` | no place in progress; `to` standable and within pace by path cost on the party's map | at → to, clock += map's turn, cells within `sight` of every cell of the path seen |
| `enter` | `entry` | the party stands in the entry's zone | child map: at → arrival on it, seen around it; place: refused if done, else `current` set and its fight folder opened |
| `leave` | — | on an exit-tagged cell of a map that isn't the start map | at → the parent's entry cell |
| `place_result` | `outcome`, `statuses` | a place in progress | the party settled, history, done, `current` cleared; nobody alive → `over` |

A move's path is the cheapest path (the map's costs, blocking) and its cost must be at most the pace; the clock
counts one move turn whatever the distance. *Alternative:* a turn moves exactly pace cells or waits. Rejected: a
party that stops at the city gate shouldn't overshoot it.

**Pace: the average base speed of the living party.** Base speed is `resolve.speed()` without conditions: the
sheet's `speed`, else `2 + AGI // 3` (creatures: their template's sheet). Average over living party fighters, rounded
half up, at least 1. Conditions don't matter: they are cleared after every fight, and no condition exists on the map.

**The clock is an integer of half-days.** `clock = 0` is the morning of day 1. Day number `clock // 2 + 1`, night when
`clock` is odd. A week turn adds 14 and so lands on the same half it left from. Only `move` advances it in this change;
entering, leaving and fights don't. `rest-and-risk` adds `wait` and `sleep`.

**Settling after a place replaces `carry()`.** `settle(status)`: HP, knockdowns and `wounded` as they ended, full
stamina, no conditions, no position, held object and pack as they ended. A dead fighter is out; a fled fighter goes
on. *Alternative:* reuse `carry()`. Rejected: it heals half max HP and a knockdown, which in a world is the rest
rules' job; with `carry()` resting would have nothing to do.

**Places reuse the step machinery.** `StepApp` gets its recording through a small protocol (the run it reports to:
`record(outcome, statuses, fates)`, `recorded()`, `name`) so a campaign step and a place share the fight screen.
Picking fighters for a place's slots is the campaign's slot screen limited to the living party; a place's scenario
follows the campaign's rule: every slot on the party's side (the rest are presets and waves).

**Undo takes back the last map command.** `move`, `enter` (into a map), `leave`. It never takes back a
`place_result`, nor an `enter` into a place whose fight was begun (its folder holds a fight), as the campaign's
recorded steps can't be undone. Undo drops the last log line and replays.

**A second writer.** Appends are one `write` of one line under a lock file (`chronicle.lock`, created exclusively,
removed after; a stale lock older than a minute is broken). A reader with state at `seq` n that finds entries past n
applies them (`refresh()`); the world screen calls it on a timer and before every command. An entry whose `seq` isn't
the next is refused (a lost race): the writer refreshes and retries. *Alternative:* a socket or a server. Rejected:
two terminals on one folder is all the DM app needs.

**The load check reconciles, it never refuses.** On load, after replay, `reconcile(state, world)` returns a new state
and a list of warnings:

| The world no longer has | Fallback | Warning |
| --- | --- | --- |
| the party's map | the start map's start cell | "the party's map 'docks' is gone: back at the start" |
| a standable cell under the party | the nearest standable cell (path distance, then row order) | "the party's cell 7,3 on 'town' is blocked: moved to 7,4" |
| the place in progress | no place in progress; the party as before it | "the place 'anchor' is gone: its fight is dropped" |
| a place in `done` | kept (harmless) | "done place 'cellar' no longer exists" |
| a fighter's sheet (after `find_moved()`) | the fighter stays, can't fill a slot | "Aida Grassi's sheet is missing" |
| seen cells outside a resized map | dropped | none |

The fallback is written as a `reconcile` entry (`by: "dm"`), so replaying the log stays exact and the next load is
quiet. A world that fails its lint can't be played: the chronicle says so and stays on disk untouched.

**Fog is a view, never a rule.** `seen` is a fact in the state; the player view draws unseen cells blank and hides
entries whose zone has no seen cell; the DM view (`D`) draws everything and labels entries and places with their ids
and whether they are done. Commands never read the view: a move to an unseen cell is legal if the path is.

**Where the files live.** `paths.WORLDS` is the active setting's `worlds/` folder, a library folder like the others
the `settings` change lays out (inherited from a parent setting the same way). The chronicle's header names its
setting; `--resume` on a chronicle uses that setting, and refuses with a message naming it when it doesn't exist.

## Risks / Trade-offs

- [`StepApp` serving two masters] → a narrow protocol and the campaign's tests kept green; if it grows, a place gets
  its own subclass instead.
- [A world edited into nonsense mid-play] → the lint blocks saving it in the editor; a world edited by hand that
  fails the lint is refused at load with the chronicle left untouched.
- [Big maps make `seen` large] → stored as cell lists per map; a 200×200 map fully seen is ~40 000 pairs, fine as
  JSON. A bitmap string can replace it with a state version bump if it ever matters.
- [Average pace lets a slow fighter keep up] → intended (the user's rule: the fast help the slow).
- [No healing until `rest-and-risk`] → playable but harsh; the two changes are meant to land close together.

## Migration Plan

Additive: new folder, new files, new flags. Existing campaigns, tournaments and fight folders are untouched.

## Open Questions

- Should an entry into a place be allowed when the place is done but `once` is false and the last result was a win
  (replaying a cleared bar)? This change: `once: false` always replays.

## What changed in practice

- **Load trusts the state file.** "Loading a chronicle replays it" became: the state file is taken when its `seq`
  matches the log, and only the entries after it are applied; the whole log is folded only without a matching state
  file (the "Replaying a day" scenario). Replaying every entry against the edited world would skip an `enter` whose
  entry was deleted and leave the party on the parent map, where it never was, so "The docks were deleted" could not
  hold. `apply()` never fails on what the world lacks: it skips it, and the load check reports.
- **The opening state is in the header** (`opening`), beside the format, world, setting, seed and party: replay folds
  from it, so the start cell and the first seen cells stay the facts they were.
- **A place's picks are in its `enter` entry** (`fighters`), and the place in progress (`current`) also keeps the
  place's name and side at that moment: `place_result` reads them, so a later edit of the place's side or name doesn't
  change a recorded result. The world screen appends the `enter` only after the slot screen's Enter; a quit before the
  fight was saved takes the enter back on the next resume (as a campaign drops a step never begun).
- **Control (who the AI plays) is not in the log**: it is kept in `chronicle.state` only (`control`), like a fight's
  `fight.settings`. A command per toggle would have blocked undo behind it.
- **A done place that no longer exists is dropped from `done`** by the load check (a `reconcile` fix with its warning)
  instead of kept: otherwise its warning would come back on every load ("the next load is quiet").
- **Overworld moves step in the eight directions** (the grid's distance, as fights move), each step costing the entered
  cell's `cost`; the nearest cell to stand on (the load check's fallback) is found ring by ring over the map, ties in
  row order.
- **The lint's messages for a map file**: a map file name ending in `.json` is also looked for by file name in the
  maps folder (`"map": "alley.json"`), as scenarios name their maps. A map reached by two entries and leading back up
  below the start reports "reached by two entries"; the "which is above it" error is for an entry back to the start
  map or a map whose only way in comes from below it.
- `StepApp`'s protocol is `StepRun` (in `ui/fight/campaign.py`); the campaign's `step_app()` and
  `resumed_step_app()` are now thin wrappers over `fight_app()` and `resumed_app()`, which the world reuses (and so
  reuses the engine's scenario placement through `fight.scenario_setup()`). `PlaceApp` is `StepApp` with Enter "Back
  to the map".
- The fixture world's `bar_door` is at 3,2 (not 6,2), so the town's wall test can surround 7,3 and leave 7,4 the
  nearest cell; the town has `sight` 3.
- The shipped world is **Harbor County** in `modern-city` (a county map, its harbor city, the back alley on Dogs in the
  Alley and the park on Wolves in the Park).
