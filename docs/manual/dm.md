# Running a world as its DM

A world ([Worlds](worlds.md)) can be run by a DM: you, testing your own world or playing it solo, or someone running
it for players at the table. The DM sees everything, can judge how dangerous each place is for the party as it is now,
and can change the world and the story during play. Every change the DM makes is a line of the chronicle, like a
player's move, so the chronicle still replays and resumes exactly.

## The DM view

`D` on the world screen turns on the DM view ([The DM view](worlds.md#the-dm-view)): every cell, every entry with its
id, every roaming group, the risk of each cell. In the DM view three more keys work:

- `M` opens the DM menu (below);
- `R` cycles the map's overlay: none, the **risk** heat (where the DM view starts), the **danger** overlay;
- `E` opens the editor on the world, at the place under the cursor.

### The danger overlay

The danger overlay tints every way into a place by how dangerous its fight is for the party **as it is now** (their
HP, wounds and packs, not fresh), and every painted encounter area (and the map's own encounter table) by how
dangerous its table is. The bands are those of the editor's scenario difficulty ([Scenarios](scenarios.md)):
trivial (no tint), easy (cool), hard (warm), deadly (hot).

![The danger overlay on Harbor City](images/danger-overlay.svg)

The ratings are played in the background, nearest the cursor first, a batch at a time: the first batch draws a rough
tint, the next ones refine it. The info pane says the band under the cursor and its range ("The Anchor: hard (deadly
to easy)"), or "rating..." while it is played. Any new line of the chronicle (the party waited, someone got hurt) or an
edit of the world throws the ratings away and plays them again. A peaceful place is rated as its fight would be; a
place where a story's step waits is rated with that step's fight.

## The DM menu

`M` lists every DM command; Enter on one opens its form. Its fields are picked from lists (the party's fighters, the
objects, the maps, the scenarios, the places, the NPCs, the stories), a cell starts at the map cursor, a count or a
change is a number. Every form also has:

- **Hidden**: the line is a DM note: the players never hear of it, and only the DM view's log lists it, greyed;
- **Note**: your own words on the line (the DM view's log shows them).

Enter (or Do it) makes the change: the form and the menu close, and the narrator tells it in the log ("A stranger
presses two painkillers into Aida Grassi's hand."). A change the rules refuse stays on the form with the reason
("0,0 on town is not a cell to stand on"). Escape goes back.

![The DM menu](images/dm-menu.svg)

| Command | What it does |
|---|---|
| Give, Take | an object (or money) into a party fighter's pack, ignoring how much they can carry; or out of their hand or pack (refused when they don't carry it) |
| HP | a fighter's HP up or down, never below 1 (the DM never kills: that is a fight's business) and never above their maximum |
| Wounds | a fighter's wounds up or down, never below 0; `wounded` follows, as a mend's |
| Put the party | the party on any cell of any map that can be stood on; the cells around it are seen |
| Flag | a world flag (or a story's, `night_shift.boss_spared`) set or cleared: the DM is the only one who ever clears a flag |
| NPC | an NPC's attitude, fate (dead, gone, hostile, or back at home) or home (a place and the preset they stand in for) |
| Reveal, Hide | an entry's cells (or a zone) added to, or taken off, what the party has seen |
| Spawn an encounter | a scenario played right where the party stands, as an encounter; nobody's sleep is owed |
| Change a result | a recorded fight won or lost after all: a place won is done, a place lost is open again |
| Forget a place | what a peaceful place remembers (its dead, those gone, those hostile, its floor, their packs) wiped: the next visit is as the scenario has it, in peace |
| Say | a line in the log, as you write it |
| Arc | a story moved to a step or an ending of its campaign, or stalled (nothing pending, never late) and resumed |
| Roaming group out, Move, Take away | a roaming group's token brought back on a cell of its home, moved inside its home, or taken off the map until its group comes back (its respawn) |

The party's commands (Give, Take, HP, Wounds, Put the party, Spawn) wait while the party is in a fight: they are
refused with "the party is in a fight". Flags, NPCs, reveals, results, notes and stories work at any time.

### Undo

The player's and the DM's undo are separate. The player's `u` never takes back a DM's line ("the DM did that"); the
menu's **Undo DM entry** takes back the last line only when it is the DM's ("the last entry is the player's"), never
the load check's fixes, and never an encounter the DM spawned once its fight has begun.

## Editing the world during play

`E` opens the editor on the chronicle's world, at the place (or way in) under the cursor. The game waits while the
editor is open where the terminal allows it; elsewhere the editor opens in a window of its own and the world screen
says "editing the world...". Once the world file is saved, the world screen reads it again and runs the chronicle's
checks ([When the world changes](worlds.md#when-the-world-changes)): a place added shows up at once, and a map pulled
from under the party sends it back to the start, with the reason in the log.

In a browser tab the game can't wait: the web editor (`uv run editor --web --open world:<world>/<place>`) starts on
its own and opens the world's form in a new tab, and the message line says "editing the world...". Where it can't be
started, the message line says "run `uv run editor --open world:<world>/<place>` in a terminal: the world is read
again once saved" and the command is copied to the clipboard. Either way the world is read again once its file is
saved.

## The DM app: a second terminal

To run a world for players at the table, open the chronicle twice: the players' game in one terminal, the DM's in
another.

```bash
uv run fight --resume data/logs/2026-11-02_201500_chronicle      # the players
uv run fight --dm data/logs/2026-11-02_201500_chronicle          # the DM
```

The DM app is the world screen in the DM view, which can't be turned off, with `M`, `R`, `E` and the journal: none of
the players' keys (moving, entering, waiting, sleeping, tending, trading, undo). While it is open, the players' world
screen says "DM present" in its title and refuses `D` ("the DM is at the table"); a DM app closed for more than a
minute (a closed terminal) frees it again. Each side sees the other's changes within a second.

While the players are in a fight, the DM app says "the party is in" the place: the fight is theirs, and the DM's
commands that touch the party wait for its end. A DM's encounter spawned while the players are on the world screen
starts on their screen at once.

Saves ([Worlds: saving and loading](worlds.md#saving-and-loading)) follow one rule at the table: the DM decides the
timeline. The players can still save (`F5`, `ctrl+s`) but not load while the DM app is open ("the DM is at the
table: ask them to load"); the DM app has `F5`, `F9`, `ctrl+s` and `ctrl+l` and loads in place, while the party is on
the map ("the party is in a place: load when they are back on the map" otherwise). The players' world screen follows
within a second, saying "The DM loaded a save.", and opens the place or the fight the save holds.

The table works in a browser too, and mixed: the DM app serves on a server of its own, so the players' address never
opens it.

```bash
uv run fight --web --lan --resume data/logs/2026-11-02_201500_chronicle   # the players, on any device
uv run fight --web --lan --dm data/logs/2026-11-02_201500_chronicle       # the DM, on another address and token
```

Each tab is a seat of its own on the chronicle, as each terminal is: a move in one tab is on the others of that server
at once, and on another server's or a terminal's within a second. The DM app's heartbeat is kept while its tab is
open: a closed tab frees the players' `D` a minute later, as a closed terminal does, a reload beats again at once,
and stopping the DM's server (ctrl+c) removes it.

## fights-world

`uv run fights-world <chronicle folder>` gives the DM's commands on the command line, for scripts and for a DM
without a second terminal:

```bash
uv run fights-world data/logs/2026-11-02_201500_chronicle status
uv run fights-world data/logs/2026-11-02_201500_chronicle list --last 10 --hidden
uv run fights-world data/logs/2026-11-02_201500_chronicle give "Aida Grassi" painkillers --count 2 --hidden --note "for later"
uv run fights-world data/logs/2026-11-02_201500_chronicle say "The rain stops."
uv run fights-world data/logs/2026-11-02_201500_chronicle undo
```

The commands, all with `--hidden`, `--note TEXT` and `--json` (print the line written as JSON):

| Command | Arguments |
|---|---|
| `status` | the party's map and cell, the clock, the party, the flags, the stories, what places remember, the fights so far (numbered) |
| `list` | the log in words; `--hidden` with the DM's notes, `--last N` |
| `flag NAME` | sets a flag; `--clear` clears it |
| `give FIGHTER OBJECT`, `take FIGHTER OBJECT` | `--count N` (default 1); `money` for money |
| `hp FIGHTER CHANGE`, `wounds FIGHTER CHANGE` | `+5`, `-3` |
| `put MAP X,Y` | a map id of the world |
| `npc ID` | `--attitude`, `--fate` (`none`: back at home), `--home PLACE/PRESET` |
| `reveal`, `hide` | `--entry ID`, or `--zone X1,Y1,X2,Y2` (`--map`, default the party's) |
| `spawn SCENARIO` | a scenario's name or file |
| `result N win\|lose` | N as `status` numbers the fights |
| `forget PLACE` | a place id |
| `say TEXT` | |
| `arc ID` | `--go STEP_OR_ENDING`, `--stall` or `--resume` |
| `roam-spawn GROUP MAP X,Y`, `roam-move TOKEN X,Y`, `roam-remove TOKEN` | a group's id, a token's id (the DM view lists them) |
| `undo` | the DM's last line |

It opens the chronicle as the world screen does (its checks first) and prints the narrator's line ("hidden" for a
hidden one), or the reason the command is refused, with exit code 1.
