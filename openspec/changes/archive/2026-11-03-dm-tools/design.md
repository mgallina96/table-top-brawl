## Context

`world-and-chronicle` made the chronicle a command log (`chronicle.commands`) plus a state, with `by` on every entry,
a lock file for one append, a `seq` race rule and a `refresh()` timer on the world screen, so that "a second writer"
was possible; only `reconcile` entries are written `by: "dm"` today. The world screen has a DM view (`D`: no fog,
entry ids, risk heat from `rest-and-risk`). `party-and-scenario-rating` gave `difficulty()` and
`table_difficulty()` (progressive, in batches, stoppable) for a party given as statuses. `peace-mode` deferred
clearing a place's memory to this change. Money, trade, NPCs, world flags and arcs come from four pending changes that
are built before this one.

## Goals / Non-Goals

**Goals:** every DM intervention is a chronicle entry that replays; the DM sees everything and how dangerous it is;
the DM can change the world mid-play; a table can play with the DM on a second terminal.

**Non-Goals:** networked play (two machines); permissions or passwords between DM and players; a DM-side scripting
language; editing the world inside the game's own screen (the editor is opened instead).

## Decisions

**DM commands are chronicle ops**, checked by `why_not()` and applied by `apply()` like the player's, appended with
`by: "dm"`; they live in a new `engine/dm.py` that `world.py` dispatches to (the module stays free of Textual).

| op | args | effect |
|---|---|---|
| `dm_flag` | `flag`, `set` (bool) | sets or clears a world flag (the only way a flag is ever cleared) |
| `dm_give` | `fighter`, `item` (an object name), `count` | an object (or money) into a party fighter's pack, capacity ignored |
| `dm_take` | `fighter`, `item`, `count` | out of their hand or pack; refused if they don't carry it |
| `dm_hp` | `fighter`, `delta` | HP changed, 1 to max (never kills; dead fighters refused) |
| `dm_wounds` | `fighter`, `delta` | knockdowns changed, never below 0; `wounded` follows (as `mend`) |
| `dm_put` | `map`, `cell` | the party stands there (a standable cell of any map; seen around it) |
| `dm_npc` | `npc`, `attitude?`, `fate?`, `home?` | an NPC's world facts changed (`npcs-and-shops`) |
| `dm_reveal` / `dm_hide` | `map`, `zone` or `entry` | cells added to / removed from the seen cells |
| `dm_spawn` | `scenario` | an encounter where the party stands, played like `rest-and-risk`'s (no pending rest) |
| `dm_result` | `history` (index), `result` | a recorded place result changed (win/lose); `done` follows |
| `dm_forget` | `place` | the place's facts cleared (dead, gone, hostile, ground, packs) |
| `dm_say` | `text` | a line in the log, in the DM's words |
| `dm_arc` | `arc`, `go` (node id) or `stall` | an arc moved to a node, or stalled / resumed (`arcs`) |

Every DM entry may carry `note` (the DM's own text) and `hidden: true`. *Alternative:* one generic `dm_set` op with a
path into the state. Rejected: replays and the load check need to know what an entry means, and the narrator needs
words.

**Narration and hidden notes.** A DM entry is told in the narrator's words ("A stranger presses something into Aida's
hand.", "Time seems to fold: the party stands somewhere else."), one phrase per op in `told()`; `dm_say` is told as
written (the DM's text is exempt from the no-digits rule, like a sheet's own lines). A `hidden` entry is never told and
never shown in the player view's log; the DM view lists it, greyed, with its note.

**Undo by author.** The player's undo refuses a DM entry ("the DM did that"); the DM's undo (menu or `fights-world
undo`) takes back the last entry only when it is the DM's, and refuses `dm_spawn` once its fight has begun (as an
`enter`). Replaying stays one fold; undo is still "drop the last entry and replay".

**`fights-world`.** `fights-world <folder> status` (map, cell, clock, party, flags, places with facts),
`list [--hidden] [--last N]`, one subcommand per op (`give "Aida Grassi" painkillers --count 2 --hidden --note "for
later"`), and `undo`. It opens the chronicle like the world screen (load check included), appends through the lock,
prints the narrator's line (or "hidden") or the refusal, exit code 1 on a refusal. `--json` prints the entry.

**The DM menu** is a modal list (`M`, DM view only) of the ops with a small form each (fighter picker, object picker,
count, cell from the map cursor, scenario picker, text), plus "Hidden" and "Note" on every form, and "Undo DM entry".
It reuses the fight screen's pickers where they exist.

**Overlays.** `R` in the DM view cycles none → risk (as today) → danger. Danger: for each entry leading to a place,
`difficulty()` of its scenario for the living party with their current statuses; for each painted area and the map's
default table, `table_difficulty()`. Jobs run in one background worker, nearest to the cursor first, batch by batch
(the first batch draws a rough tint, later batches refine it); results are cached by the chronicle's `seq` and the
world file's mtime, so any entry or edit invalidates them. Tint by band (trivial none, easy cool, hard warm, deadly
hot); the cursor line: "the docks: hard (deadly to easy)". A peaceful place is rated as its fight would be.

**Editing during play.** `E` in the DM view runs the editor as a child process on the same setting with `--open
world:<world>/<place or npc id>` (a new editor option that opens the world form scrolled to that row). Where Textual
can suspend the app, the game suspends and resumes when the editor exits; elsewhere (the launcher reports it) the
editor opens in a new console and the game shows "editing the world…" and keeps refreshing. Either way, when the world
file's mtime changes, the game reads the world again and runs the load check: its fixes are `reconcile` entries by
`dm`, its warnings go to the log. The launcher is injectable so tests don't start an editor.

**The DM app.** `uv run fight --dm <folder>` opens the world screen in DM mode: DM view always on and unswitchable,
the menu, overlays and `E`; the player's keys (move, enter, leave, wait, sleep, tend, trade, undo) are not bound. It
writes a heartbeat file, `chronicle.dm` (its pid and a time, rewritten every 10 seconds, removed on exit; stale after a
minute, like the lock). A players' world screen that sees a fresh heartbeat refuses `D` ("the DM is at the table") and
shows "DM present" in its title. Both processes already append through the lock and refresh on a timer, so each
sees the other's entries within a refresh; a lost race is retried as today. While the players are in a place's fight,
the chronicle's `current` is set: the DM app shows "the party is in <place>" and its commands that touch party
statuses (`dm_hp`, `dm_wounds`, `dm_give`, `dm_take`, `dm_put`, `dm_spawn`) are refused ("the party is in a fight");
flags, NPCs, reveals, notes and arcs still work. *Alternative:* the DM acts inside the fight too. Rejected: the fight
is a separate `Session` with its own log, and two writers there would need a second lock design.

### Decided without the user

- The op list above, its names (`dm_*`) and that flags can be cleared only by the DM.
- `dm_hp` never kills (1 at least): killing is a fight's business, or `dm_npc fate: dead` for an NPC.
- `dm_give` ignores capacity (the DM's gift may overload; the pack's rules apply from then on).
- Hidden notes are a flag on any DM entry rather than a separate op; `dm_say` is the visible free line.
- Undo is split by author; the DM can't undo a player's entry (they can counter it with a command).
- `R` cycles the two overlays rather than drawing both; the danger rating uses the party as it is now, never fresh.
- The editor is a child process with an injectable launcher; the world is re-read on its file's mtime change.
- The DM app is `fight --dm`, not a separate program name; presence is a heartbeat file, stale after a minute.
- DM party commands are refused while the party is in a fight.
- Roaming groups (if `roaming-encounters` is merged): `dm_roam_spawn {group, map, cell}`, `dm_roam_move {group,
  cell}`, `dm_roam_remove {group}`, as an optional task.

## Risks / Trade-offs

- [Danger ratings are slow on a map with many entries] → one worker, nearest first, progressive batches, cached by
  `seq`; the overlay is usable after the first batch of the nearest ones.
- [Textual can't suspend on some terminals] → the new-console fallback and the mtime watch.
- [A players' screen ignores the heartbeat (an old version)] → nothing breaks: the lock and `seq` still keep the log
  whole; only the fog lock is advisory.
- [Pending changes rename things] → task 0.1 matches every name to the merged code first.

## Migration Plan

None: new ops only; old chronicles have no DM entries but `reconcile`, which stay as they are.

## Open Questions

None left for the user (both were answered: the DM app ships here; the editor opens during play).

## What changed in practice

Decided while implementing (autonomous run: the option closest to the design, recorded here).

- **The hooks, matched to the merged code (task 0.1).** World flags are the state's `flags` (an arc's as
  `<arc>.<flag>`, which `dm_flag` takes too); NPC facts are the state's `npcs` ({fate, carry, shop}); money is the
  setting's money object (`R.is_money()`, named `money` on the command line); an arc state is
  `{step, since, history, ending, result, text, stalled}`; roaming tokens are the state's `groups`. The ops live in
  `engine/dm.py`, dispatched from `world.py`'s `why_not()`, `apply()`, `told()`, `Chronicle.plan()` and `undo()`. The
  module alias in world.py is `DMC` (world.py's `DM` is the author string "dm").
- **Facts in the entry.** `dm_give`, `dm_take`, `dm_hp` and `dm_wounds` carry the fighter's status after them
  (`statuses`, applied like a `use`'s), `dm_spawn` its encounter (`spawn`, not `encounter`: that key means "a rest is
  owed" to undo, `told()` and the rest machinery), `dm_reveal`/`dm_hide` the cells (an entry's zone is resolved when
  written), `dm_result` the place's text for the new result, and each entry the names its words need (`who`, `whom`,
  `name`). `dm_take` of something not carried is refused while it is planned ("Aida Grassi doesn't carry a katana").
- **`dm_spawn` on a scenario without a `party_zone`** (the fixtures' Dogs in the Alley has none) places the party in
  its party side's first slot zone, as `camp_cell` would in a party zone. The spawn's encounter is `current` of kind
  `encounter` with `spawned: true` and no `pending` rest; a long-turn map's spawn is never night (as a long turn's).
  The players' world screen ends on its next refresh when a spawn from the other terminal began an encounter (its
  fight comes first), as after a sleep's.
- **`dm_npc`'s home and attitude** are kept in the chronicle's `npcs` facts and laid over the world's NPCs where a
  visit is set up (`npcs.overlaid()`); `home` is `{place, preset}` (the menu and `--home PLACE/PRESET`) or
  `{place, at, side}` in the engine; a fate is dead, gone, hostile, or none (back at home). Joining stays the
  dialogue's.
- **`dm_arc`** on an arc not started yet starts it at that node. A DM's stall is the arc state's `held`, not
  `stalled`: the load check resumes a `stalled` arc as soon as it is whole, and would undo the DM's stall at the next
  load (`arcs.pending()` reads both). Resuming sets `since` to the clock, as the load check's resume does. The words
  are "Night Shift moves on." / "waits." / "goes on."
- **`dm_result`** marks the place done after a win (a `once` place, not peaceful) and open again after a loss unless
  another history row of the place is a win; an arc step's or an encounter's row only changes its result.
  `fights-world result N` numbers the history from 1, as `status` lists it.
- **`dm_forget`** is refused for the place in progress and for a place that remembers nothing.
- **Roaming groups (task 5, done)**: `dm_roam_spawn {group, map, cell}` brings back the group's first token that is
  beaten or was never made; `dm_roam_move {token, cell}`; `dm_roam_remove {token}` marks it beaten (it comes back by
  its group's `respawn`; none: never). A cell must be standable, inside the group's home and free (a beaten token's
  cell is free): the load check moves any token outside its home back in and remakes missing tokens, so those are the
  only changes that survive it. The command line names them `roam-spawn`, `roam-move`, `roam-remove`.
- **Words** (no digits, never "turn"): "A stranger presses two painkillers into Aida Grassi's hand.", "Aida Grassi finds
  a katana gone.", "... feels stronger." / "... is hurt.", "... is wounded." / "...'s wounds close.", "Time seems to
  fold: the party stands somewhere else.", "Something in the world shifts (back).", "Word comes about Dez.", "The party
  learns the lie of the land." / "The way grows hazy in the party's memory.", "Trouble comes out of nowhere.", "The
  tale of the Anchor is told differently now.", "The Tavern forgets the party.", the groups' "appear" / "are on the
  move" / "are gone". The world screen's log shows only those words in the player view; the DM view adds the command
  line ("DM: give Aida Grassi painkillers x2 (note)"), greyed for a hidden entry.
- **Undo**: `Chronicle.undo(by=...)` / `undo_refusal(by=...)`; the DM's refuses `reconcile` with the existing "the load
  check's fix can't be taken back" and a begun spawn with "the fight has begun: it can't be taken back".
- **`fights-world`** writes through `sys.stdout` (the repository's ruff configuration allows `print` only in the files
  it lists); `--json` on `status` and `list` prints the state and the entries. `--setting` is accepted as everywhere;
  the chronicle's own setting wins (as with `--resume`).
- **The DM menu** (`ui/fight/dm.py`): `DMMenuScreen` (the commands, then "Undo DM entry") and one generic
  `DMFormScreen` built from each command's fields (Selects for the lists, Inputs for numbers, cells and text, a cell
  starting at the map cursor), with "Hidden" (a `Tick`) and "Note". A refusal stays on the form; a success closes the
  form and the menu. In the DM view `M`, `R` and `E` are WorldApp bindings enabled only in the DM view (`check_action`).
- **The danger overlay**: `dm.danger_jobs()` (each entry into a place, rated with what entering would play now:
  `Chronicle.fight_at()`; each painted area with a table; the map's own table on the cells of no area), nearest the
  cursor first; one thread worker over `dm.rate()` (difficulty() / table_difficulty() with the party's statuses now),
  every batch posted; the results keyed by `(seq, world file time, map)`. Tints: easy `#1d3a5c`, hard `#7a4810`, deadly
  `#a01818`, trivial none. Outside a job's cells the cursor line says "nothing to meet".
- **`E`**: the target is the place of the entry under the cursor (else the world); the editor gets
  `--open world:<world name>/<id> --setting <the chronicle's>`. The default launcher suspends the app
  (`App.suspend()`) and runs `python -m fights.editor`; where Textual can't suspend it starts the editor in a new
  console (Windows) or in the background and says "editing the world...". The world is read again whenever its file's
  time changes (every refresh, and right after the launcher returns), with the load check's fixes written as one
  `reconcile` by the DM (`Chronicle.reload_world()`); a world that no longer loads is said and the old one kept.
- **`editor --open`**: when the world is found, the editor opens on the world form instead of the first action (opening
  both raced the action form's deferred fill); an unknown id still opens the world's form, with the warning; an
  unknown world opens the editor as usual with "--open: no world 'X'". The part shown is outlined and scrolled to
  (`WorldForm.opened` says what it is).
- **The DM app** is `DMApp(WorldApp)` with bindings of its own (`inherit_bindings=False`): the DM's keys, the journal,
  quit, keys and the panels. Its title is "Brawl · DM"; the players' world screen's is "Brawl · DM present" while the
  heartbeat is fresh. The heartbeat's age is its file's modification time. `fight --dm DIR` sets `--resume` to it
  before the setting is chosen, so the chronicle's own setting is active.
- **Tests**: "A secret" gives a hidden painkiller (the fixtures have no key object); "Refused on the command line"
  checks both a crowbar (no such object in the fixtures: "no object 'crowbar'") and a katana she doesn't carry; "two
  terminals" and "a player move under the DM's eyes" use a second Chronicle on the same folder as the other process.
- **Screenshots**: `dm-menu` and `danger-overlay` (the DM app on Harbor City; the overlay's shot plays 8 runs per
  rating to stay quick).
