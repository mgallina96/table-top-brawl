## Why

A chronicle is a long game: days of travel, fights, trades and talks. Today it has one line of history: undo takes
back a step or two, and a lost fight or a bad trade is forever. A game this long needs save games: an autosave every
morning to fall back on, a quick-save before a risky door, named saves to keep a moment, and a way to load any of them.

## What Changes

- **Saves of a chronicle**: a save is a whole copy of the chronicle as it stands (its log, its state and its place
  fight folders, a fight in progress included), kept in the chronicle's own `saves/` folder with a small `meta.json`
  (kind, name, day and half, where the party is, a party summary, the real time).
- **Autosaves**: when a command brings the clock to a new day's day half (a move, a wait, a sleep, a long turn, a road),
  the chronicle is saved as that day's autosave once the command is applied, one autosave per command however many
  days it crossed. The last 10 are kept; the oldest is dropped.
- **Quick-save and quick-load**: `F5` saves into the one quick-save slot (overwriting it), `F9` loads it, anywhere in
  a chronicle: on the world screen, in a peaceful place, in the middle of a fight.
- **Named saves**: `ctrl+s` asks for a name and keeps the save until it is deleted; any number of them.
- **Loading rewinds**: loading a save first writes the "before loading" backup (one slot, overwritten), then replaces
  the chronicle's files with the save's, so a wrong load is undone by loading the backup. Loading in a fight or a place
  reopens exactly what the save holds: the world screen, the peaceful place or the fight at the turn it was saved.
- **The Load screen** (`ctrl+l`, and from the start menu): every save of the chronicle (the backup, the quick-save, the
  autosaves by day, the named ones), each with its day and half, the place or map, the party (names and HP) and when it
  was made; Enter loads, `d` deletes a named save.
- **The start menu**: Resume still resumes a chronicle where it is; on a chronicle, `l` opens its Load screen.
- Saving says so in the screen's log only; the narrator tells nothing of saves.

## Capabilities

### New Capabilities

- `save-games`: saves of a chronicle, autosaves, the quick-save, named saves, the backup, loading, the Load screen.

### Modified Capabilities

- `fight-screen`: the start menu opens a resumed chronicle's Load screen; the save and load keys in a chronicle's
  places and fights.

## Dependencies

`world-and-chronicle`, `peace-mode` (merged). Built last in the overworld plan, after `dm-tools`: by then `arcs`,
`npcs-and-shops`, `roaming-encounters`, `night-that-matters` and `dm-tools` add state to the chronicle; whole-folder
copies carry it without knowing it, and task 0.1 matches names to the code merged by then.

## Impact

- New `src/fights/engine/saves.py` (save, list, delete, load, the autosave rule, retention, `meta.json`);
  `src/fights/engine/world.py` (the day-crossing hook after `apply()`, reloading a chronicle after a load).
- `src/fights/ui/fight/world.py` (keys, the Load screen, the name prompt), `src/fights/ui/fight/campaign.py` and the
  peace screen (the keys in a place or a fight of a chronicle), `src/fights/ui/fight/start.py` (`l` on a chronicle).
- Docs: the manual's worlds page (saving and loading), `keys.md`, `command-line.md` if a flag is added; generated
  references; `docs/dev/scenarios.md` (why whole copies, the load's order of operations).
