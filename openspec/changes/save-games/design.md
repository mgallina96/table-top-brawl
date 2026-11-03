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
