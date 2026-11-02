# Worlds

A world is a place to walk, like a tabletop campaign with a map on the table: a region, the city in it, the streets of
the city, and places in them where a fight can break out. The party moves across the map as one token, the clock moves
as it goes, and you choose where to go in. One playthrough of a world is a **chronicle**: it keeps only what happened
(where the party is, the time, who is hurt, which places are done), and reads the world afresh every time it opens,
so the author can go on editing the world while a chronicle of it is under way.

Worlds are JSON files in a setting's `worlds/` folder (`data/settings/modern-city/worlds/`). One ships: **Harbor
County**, a river county with its harbor city, where dogs keep a back alley and wolves come into the park.

## Playing one

The start menu's **New** → **New world** lists the worlds of the worlds folder (or `--worlds DIR`), beside a summary of
the highlighted one: its briefing, the party, how many maps and places it has, and its start map. One with a problem is
dimmed with its first error and can't start. Enter starts it, as `--world` does.

```bash
uv run fight --world "Harbor County"
uv run fight --world "harbor county" --auto "Aida Grassi"
```

First comes the party screen, as for a [campaign](campaigns.md#picking-the-party); then the world screen.

### The world screen

![Harbor County's world screen](images/world-screen.svg)

- **The map** (`m`): the party's map, the party drawn as `@@`. Cells the party hasn't seen yet are blank. The cells
  the party reaches this turn are shaded; the arrows move the cursor and Enter moves the party there.
- **The info pane**: the map's name and the party's cell, the clock ("Day 3, night") and the party's pace.
- **The party** (`p`): each fighter with HP of max, wounds, what they hold and carry, and who plays them; the dead are
  struck through. `a` hands the highlighted fighter to the AI or takes them back.
- **Ways in**: the entries of this map the party has seen; `>` marks the one the party stands in.
- **The log** (`l`): the briefing, every move, every way in and out, each place's result and, after a load, what the
  world no longer had.

The keys: Enter moves, `e` enters the entry the party stands in, `x` leaves by the exit the party stands on, `u` takes
back the last move, enter or leave, `D` toggles the **DM view**, and ctrl+q quits (everything is saved as it happens).

### Moving and the clock

A move turn takes the party up to its **pace**: the average of the living party's base speeds (a sheet's `speed`, else
2 + AGI ÷ 3), rounded half up. The fast help the slow. Each step costs the cell's `cost` (a river may cost 3, hills 2),
and walls block. However far the party goes, one move turn adds the map's `turn` to the clock: 14 half-days on a region
where a turn is a week, 1 in a city.

The clock counts half-days: it starts on the morning of day 1, and every other half-day is a night. Entering and
leaving take no time, and neither does a fight.

### Ways in and out

An **entry** is a zone of the map. Standing in it, `e` goes down into the map it leads to (a city from the region, a
district from the city), arriving at the entry's arrival cell, or into a **place**. On a map below the start, standing
on a cell tagged `exit` (a road out of town), `x` goes back up to the map above, at the entry that led down.

### Places

A place is a [scenario](scenarios.md) fight. Entering it opens the slot screen with the living party; the fight is played
as a scenario fight that ends at its outcome (no `K`), and Enter goes back to the map, the party where it went in. A
place is **done** after a win (unless it says `once: false`): entering it again only says its done text.

Nothing heals between places. Each fighter comes back as the fight left them: their HP, their knockdowns and wounds,
the object they hold and their pack; their stamina is full and their conditions are gone. The dead are gone for good.
With no one alive the chronicle is over: "No one is left to go on."

### The DM view

`D` shows everything: every cell of the map, every entry with its id, where it leads and whether its place is done,
and "DM view" in the title. It only shows; the commands are the same.

### Resuming and undo

Every change is one line of the chronicle's log (`chronicle.commands` in its folder, `data/logs/<date>_<time>_chronicle/`)
and the state after it (`chronicle.state`). `u` takes back the last move, enter or leave; a place's result can't be
taken back, nor going into a place once its fight has begun. The start menu's Resume lists chronicles with the world's
name and where and when the party is ("Ashford Town, day 3, night"), and `uv run fight --resume <folder>` goes back to
the world screen, or into the place in progress.

A chronicle belongs to the setting it was started in, and resumes in it whatever the default setting is.

### When the world changes

A chronicle never copies the world: each time it opens, it checks itself against the world as it is now. When the
party's map is gone, the party goes back to the start; when its cell became a wall, it moves to the nearest cell to
stand on; when the place in progress is gone, its fight is dropped; a missing sheet keeps that fighter out of the
slots. Each fix is written to the log as the DM's, and the world screen says what was fixed. A world with errors
doesn't open at all, and the chronicle is left as it was.

## Making one

A world file names its maps and places by ids:

```json
{
  "name": "Ashford",
  "briefing": "A market town in the hills.",
  "party": {"size": 2},
  "start": {"map": "region", "at": [4, 6]},
  "maps": [
    {"id": "region", "map": "Ashford Region", "turn": 14, "sight": 2,
     "entries": [{"id": "to_town", "name": "To town", "zone": [10, 3, 12, 5], "to": {"map": "town"}, "arrive": [1, 8]}]},
    {"id": "town", "map": "Ashford Town", "turn": 1,
     "entries": [{"id": "bar_door", "name": "The Anchor", "zone": [3, 2, 3, 2], "to": {"place": "anchor"}}]}
  ],
  "places": [{"id": "anchor", "name": "The Anchor", "scenario": "Bar Brawl",
              "win_text": "The rat is gone.", "done_text": "The bar is quiet now."}]
}
```

- **Overworld maps** are ordinary [map files](maps.md), drawn in the map editor. On them only `blocks` and `cost` count;
  cell effects, objects and cover don't, and a map with levels is refused. A cell tagged `exit` is a way back up.
- **The maps are a tree** under the start map: every other map is reached by exactly one entry, and no entry leads back
  up to the start map or above. Each place is reached by exactly one entry.
- **Ids** are what a chronicle keeps: renaming a map file or a scenario never breaks one; renaming an id does, and the
  load check says so.

### The checks

The editor and the loader refuse a world with: an id used twice; an entry leading to a map or place that doesn't
exist; maps that aren't a tree; a map file that isn't found, has errors or has levels; an entry zone off its map or
with no cell to stand on; an `arrive` or a start that isn't a cell to stand on; a place whose scenario isn't found, has
errors, or has slots off the party's side; a roster smaller than the party. They warn about a map below the start with
no exit (the party couldn't leave it) and two entries whose zones overlap.

### In the editor

The editor's **Worlds** section edits a world in a form: its name, briefing, party size and roster, its start (a map and
a cell `x,y`), its maps one at a time (id, a map file picked from the maps, `turn`, `sight`, and its entries: id,
name, zone `x1,y1,x2,y2`, where it goes, arrival `x,y`) and its places one at a time (id, name, a scenario, side, the
texts, `once`). Saving runs the checks; an error blocks the save. See [The editor](editor.md#worlds).

### Fields

<!-- generated: world-fields -->

| Field | What it does |
| --- | --- |
| `name` | The world's name (the world screen's title; --world finds it by name too). |
| `briefing` | What the world is about, shown on the start menu and the party screen. |
| `party` | The party the player brings, as a campaign's: `size` and an optional `roster`. |
| `party.size` | How many fighters the player picks at the start, 1 to 6. |
| `party.roster` | The fighters to choose from (each a `sheet` or a `creature`); without one, any sheet of the fighters folder or common creature. It needs at least `size` entries. |
| `start` | Where a chronicle starts: `{"map": a map id, "at": [x, y]}`, a cell to stand on. |
| `start.map` | The start map's id: the root of the tree of maps. |
| `start.at` | The party's first cell on the start map. |
| `maps` | The overworld maps: each map other than the start map is reached by exactly one entry, so they form a tree under the start map. |
| `maps.id` | The map's id (snake_case): unique among the maps, entries and places. A chronicle stores it. |
| `maps.map` | The map file, by file name, name or path (like --map). An overworld map has no levels; its cells' `blocks` and `cost` count, their effects, objects and cover don't. |
| `maps.turn` | How many half-days one move turn takes on this map: 14 for a region where a turn is a week, 1 for a city. |
| `maps.sight` | How far the party sees on this map, in cells (default 2): the cells within it are seen. |
| `maps.entries` | The zones of the map that lead down to a child map or into a place. |
| `entries.id` | The entry's id (snake_case): unique among the maps, entries and places. |
| `entries.name` | The entry's name, as the world screen shows it. |
| `entries.zone` | The cells of the entry, `[x1, y1, x2, y2]`: the party enters from any of them. |
| `entries.to` | Where it leads: `{"map": a map id}` (down to a child map) or `{"place": a place id}`. |
| `entries.arrive` | For a map: the party's cell on arrival (default: the child map's first exit cell, else its first cell to stand on). |
| `places` | The places: each a scenario fight, entered from exactly one entry. |
| `places.id` | The place's id (snake_case): unique among the maps, entries and places. |
| `places.name` | The place's name (the history keeps it as it was). |
| `places.scenario` | The place's scenario, by file name, name or path (like --scenario). Every slot of it must be on the party's side. |
| `places.side` | The party's side in the scenario (default: the side of its first slot). |
| `places.briefing` | What the fight screen says before the place's fight. |
| `places.win_text` | What the history says when the party wins (default: the outcome's own text). |
| `places.lose_text` | What the history says when the party loses (default: the outcome's own text). |
| `places.once` | Done after a win (default true): entering it again is refused. False: it can be played again. |
| `places.done_text` | What entering a done place says (default: nothing more happens here). |

<!-- end generated -->
