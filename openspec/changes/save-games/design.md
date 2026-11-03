## Context

A chronicle (`world-and-chronicle`) is a folder in the logs folder: `chronicle.commands` (a header with the opening
state, then one entry per command), `chronicle.state` (the state after the last entry, with its `seq`; on load the
state file is trusted when its `seq` matches the log and only later entries are applied), `chronicle.lock` (held for
one append) and one fight folder per place played (`place<N>_<place id>`, a fight's own `fight.state`,
`fight.commands`, `fight.settings`). Rolling commands store their outcomes (`rest-and-risk`), a peaceful visit writes
its meaningful entries to the chronicle and its walking to the place's fight folder (`peace-mode`). A second writer
(the DM app from `dm-tools`) appends under the lock and both sides `refresh()`.

The user decided: saves for chronicles only; an autosave at the start of each new day, the last 10 kept; one quick-save
slot with a quick-load; unlimited named saves; saving anywhere, a fight in progress included; loading rewinds after
writing a "before loading" backup; a Load screen, also reachable from the start menu.

## Goals / Non-Goals

**Goals:** saving and loading a chronicle at any point, cheaply and exactly; autosaves that need nothing from the
player; never losing progress to a wrong load.

**Non-Goals:** saves for single fights, campaigns or tournaments (they keep today's resume); saves shared between
chronicles or exported; cloud or cross-machine sync; branching a save into a new chronicle (load rewinds; a copy of the
chronicle folder by hand still forks it).

## Decisions

**A save is a whole copy of the chronicle folder** (everything but `saves/` and `chronicle.lock`): the log, the state
and every place fight folder. Stored in `<chronicle>/saves/<kind>-<id>/`, `kind` one of `auto`, `quick`, `backup`,
`named`; `id` is the day for an autosave (`auto-day7`), fixed for the quick-save and the backup (`quick`, `backup`),
and a short slug of the name plus a number for a named save (`named-before-the-docks-1`). Beside the copy, `meta.json`:
`{kind, name, seq, clock, day, half, map, place, party: [{name, hp, max_hp, dead}], made}` (`made` the real time,
ISO 8601). *Alternative:* store a log offset and replay to it. Rejected: the place fight folders change in place (a
fight's own log grows and its state is rewritten), so an offset in the chronicle's log can't bring back a fight at the
turn it was saved; and a copy survives any future change to what the chronicle keeps (`arcs`, `npcs-and-shops`, ... all
add state) without this module knowing. The folders are small (a fight log is kilobytes), so ten autosaves cost little.

**Writing a save** holds the chronicle lock while copying (no append can interleave), copies into
`saves/<kind>-<id>.tmp/`, writes `meta.json` last, then replaces `saves/<kind>-<id>/` (remove the old, rename the
temporary). A crash leaves at worst a `.tmp` folder, which listing ignores and the next save of that slot removes.

**The autosave rule**: after `apply()` of any command, if the day of the new clock (`clock // 2 + 1`) is greater than
the day before it and the new clock is a day half (even), the chronicle is autosaved as `auto-day<day>`. One command
crossing several days (a long turn of a week, a sleep) makes one autosave, for the day it ends on. A command whose
encounter is still being fought (a pending rest, `rest-and-risk`) autosaves when its outcome settles, so the autosave
is a morning, not the middle of an ambush. Loading, undo and replay never autosave. Retention: after an autosave, all
but the 10 with the highest days are deleted.

**Loading rewinds, after a backup.** Under the chronicle lock: (1) write the current chronicle as the `backup` save
(overwriting it); (2) remove the chronicle's own files and place folders; (3) copy the save's files in; (4) release
the lock; the app then reopens the chronicle from disk (`Chronicle.load()`), which trusts the copied state file. If
the save is in a fight or a peaceful place, the world screen hands over to that place's screen as on a resume. Loading
the backup itself first writes the current chronicle as the backup too, so backup and current swap: two loads of the
backup go back and forth.

**Undo after a load** works within the loaded log: the log is the save's log, so undo takes back the entries before
the save as it would have then. Nothing marks the load in the log.

**The DM app** (`dm-tools`): while a DM app is attached (its heartbeat is fresh), the players' screen can still save,
but **loading is refused** ("the DM is at the table: ask them to load"); the DM app can load (its own `ctrl+l`), and
the players' screen, refreshing, sees that the log has gone back (a lower `seq` or a different header) and reloads the
chronicle from disk, with a line "The DM loaded a save." This keeps one writer deciding the timeline.

**Keys**: `F5` quick-save, `F9` quick-load, `ctrl+s` save as (a name prompt), `ctrl+l` the Load screen. They are free
on the world screen, the peace screen and a place's fight screen (the editor's `ctrl+s` is another app); task 0.1
checks the keys merged by then. F-keys reach most terminals; `ctrl+s` and `ctrl+l` work where they don't, and the Load
screen offers "quick-save" and "quick-load" as rows too.

**The Load screen**: rows in this order: the backup (if any), the quick-save (if any), the autosaves newest first, the
named saves newest first. Each row: kind or name, "day N, by day|by night", the place's name or the map's, the party
("Aida 20/30, Zoie 12/24, Thug dead"), and the time it was made. Enter loads (asking "Load <row>? Progress since
will be in the backup." y/n); `d` deletes a named save (asks); Esc goes back. From the start menu (`l` on a resumed
chronicle's row in Resume), Enter loads and then opens the chronicle.

**Words**: saving writes one line in the screen's log ("Saved: day 7, by day." / "Quick-saved." / "Loaded: day 5.")
and nothing in the chronicle's log; the narrator tells nothing of saves.

**Deleting a chronicle** (removing its folder) removes its saves with it: they live inside it. Nothing else holds them.

### Decided without the user

- Whole-folder copies under `<chronicle>/saves/<kind>-<id>/` with `meta.json`, not log offsets.
- One autosave per command, for the day it ends on; an encounter-in-progress command autosaves when it settles.
- Retention keeps the 10 highest days; autosaves of the same day overwrite (a load and replay of that day saves it
  again).
- Loading the backup writes the current as the backup first (they swap).
- Undo after a load works within the loaded log; loads aren't logged.
- With a DM attached, players can save but not load; the DM can load and the players' screen reloads on seeing the log
  go back.
- Keys `F5`, `F9`, `ctrl+s`, `ctrl+l`; the Load screen also has quick-save and quick-load rows.
- Save lines in the screen's log only; no narrator lines.
- Named save ids are a slug of the name plus a number, so two saves may share a name.

## Risks / Trade-offs

- [Copying a chronicle with many places on every morning] → fight folders are small; a copy is milliseconds to tens
  of milliseconds; if it ever matters, hard links for unchanged finished place folders are a later optimisation.
- [A crash in the middle of a load] → the backup is written first and fully; the load step replaces files only after
  it, so the worst case is a half-copied chronicle with an intact backup and save to load again (the load check
  reports a mismatched state and replays from the log).
- [Another process writing during a load] → the lock is held throughout; the DM rule keeps the players' side from
  loading under a DM.
- [Future chronicle state in other files] → the copy takes everything in the folder but `saves/` and the lock, so new
  files are saved without changes here.

## Migration Plan

None: a chronicle without `saves/` has no saves; the first autosave creates the folder.

## Open Questions

None.

## What changed in practice

Decided while implementing (autonomous run: the option closest to the design, recorded here).

- **Task 0.1, the names in the merged code.** The chronicle is `world.Chronicle`; every new entry passes through
  `Chronicle.write()` (`do()`, `peace_do()`, `record_place()`, the DM's ops), which is where the autosave hook sits
  (`autosave_after()`, after the state file is written). The pending rest is `state["pending"]`, the encounter in
  progress `state["current"]` of kind `encounter`. The DM heartbeat is dm-tools' `dm.present()` / `chronicle.dm`. The
  place screens are `PlaceApp` (a place's fight and an encounter's) and `PeaceApp` (a peaceful place), the world screen
  `WorldApp`, the start menu's lists `MenuScreen`. `F5`, `F9`, `ctrl+s`, `ctrl+l` were free on all of them (the
  fight screen's `s` and the world screen's `l` panel key are plain letters), and `l` was free on `MenuScreen`.
- **What a save copies**: everything in the chronicle's folder but `saves/`, `chronicle.lock`, the DM heartbeat
  `chronicle.dm` (the table, not the story) and a stray `*.tmp` state file; so the state keys the merged changes added
  (`flags`, `npcs`, `arcs`, `groups`, `places`, ...) and the `participants/` sheets ride along without being named.
- **The encounter's autosave**: the command that met an encounter keeps the clock it began at on the place in progress
  (`current.clock_before`, set by `_apply_turn()`); the `place_result` that settles it compares the clock it leaves
  with that. A sleep's ambush thus autosaves the next morning after the fight, a long turn's encounter the day its turn
  reached.
- **`reconcile` entries never autosave**: the load check's fixes, a DM's state fix and the tests' clock fixes are not
  commands. (The DM's own `dm_*` ops autosave like any command when they move the clock, which none does.)
- **meta.json** keeps `map` and `place` as ids and adds `map_name`, `place_name` (the Load screen's words) and `id`.
  The party's HP is the chronicle's (the status each fighter went into the place with); a fight in progress keeps its
  own HP in its folder, which the save holds.
- **The screen's log line**: on the world screen the message line under the panes (the world's log pane is the
  chronicle's log, which a save never touches); in a place's fight the log pane only (not the fight's log file); after
  a load in a fight, the line opens the fight's log.
- **Loading is done by the play loop**: a screen ends with `("load", id)`, then `play()` loads (`load_save()`) and
  reopens the chronicle, so no app holds a fight folder while it is replaced; the start menu loads before it resumes.
- **The Load screen has no "quick-save" / "quick-load" rows** (the design offered them for terminals without F-keys):
  `ctrl+s` saves anywhere, and the quick-save is itself a row of the Load screen, so the rows would only duplicate it.
  The spec's order (backup, quick-save, autosaves, named) is the list itself.
- **F9 loads without a question** (the backup covers a wrong load); the Load screen's Enter asks.
- **The DM loads only while the party is on the map**: in a place, the players' fight screen owns the place's fight
  folder and doesn't poll the chronicle, so the DM app refuses ("the party is in a place: load when they are back on
  the map"), as dm-tools refuses its party commands during a fight.
- **"The DM loaded a save."** is said when the players' world screen finds the log rewound and the backup written
  since its last poll (an undo elsewhere rewinds without a backup, and says nothing); if the save holds a place in
  progress, the world screen hands over to it as on a resume.
- **A rewound log is reopened from the files** (`Chronicle.from_disk()`, the load's state-file-first path) instead of
  replayed, and a different header counts as rewound too.
- **Small fixes found on the way**: a dialog over a place's screen keeps its own Enter (StepApp's priority Enter skips
  while a screen is pushed) and its own `L` (PeaceApp's leave skips likewise), so a save's name can be typed.
- **The DM app (after the rebase on dm-tools)**: `DMApp` binds the save keys too; its load runs in place (no play
  loop: `SV.load()`, then `refresh()` reopens the chronicle from the files) and is refused while `current` is set.
  The players' `WorldApp.poll()` merges dm-tools' (world edits, presence, a spawned encounter) with the rewind check.
  The saves module takes the heartbeat's name from `dm.HEARTBEAT_FILE`; the DM manual page says the table's rule.
