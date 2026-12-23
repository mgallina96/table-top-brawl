# Maps

Every fight happens on a map: a grid of cells, drawn two characters wide, with walls, furniture, doors and hazards.
Maps are JSON files in `data/settings/modern-city/maps/` (subfolders too), each named by a uuid (`9b2c4e1a-....json`); a map is known by its
`name`. Some of those that come with the project:

| Name | Size | What is in it |
| --- | --- | --- |
| Arena | 10×10 | walls and one door: the default |
| The Bar | 24×16 | every kind of terrain: the bar, tables, chairs, broken glass, a crowd, a window, a fireplace, a hidden plate |
| Warehouse | 50×50 | a hall ringed by pillars, four store rooms, crates, loading doors, pools of burning oil |
| Night Alley | 32×12 | dumpsters, trash bags, puddles (that soak you), a chain-link fence, lamps and neon, a loose manhole cover |
| City Park | 40×24 | paths, trees, bushes, hedges, a fountain, a pond (wet), four gates |
| The Pit | 30×20 | sand, spiked pits, braziers (shoved into one, you burn), loose flagstones, two gates |
| Dragon's Lair | 36×24 | a dark cavern lit by lava fissures, a hoard of coins (you skid on it), heaps of bones, rubble for cover, a black pool, thin crusts over the magma, and a tunnel too narrow for a dragon |
| Foundry Floor | 36×24 | a factory floor: a conveyor belt and oil slicks (you skid on them), hydraulic presses and a furnace (shoved into them, you get hurt), slag channels, crates, steel columns, workbenches for cover, hidden live cables, and a service corridor too narrow for a mech |
| Urban Battlefield | 64×40 | a ruined city for large battles: a boulevard and cross streets, gutted buildings with doorways and shattered windows, burned-out cars and sandbags for cover, rubble, broken glass, flooded craters, burning oil, a central plaza, an exit at each end of the road |
| Battlefield | 48×24 | an open field for army battles: a sandbagged trench along each side (high cover, two gaps in each parapet), barbed wire in front of them, shell craters, a few trees and thickets, and a river through the middle with no bridge or ford: crossing it means wading (slow, wet) |

The fight screen's map picker lists them; `--map NAME` picks one (`--map "The Bar"`, any case; a file works too). The
editor's Export writes a copy with a readable file name ([The editor](editor.md#file-names-and-export)).

The easiest way to make one is the editor's map painter ([The editor](editor.md#maps)).

![The map painter on Night Alley](images/map-painter.png)

## A map file

The arena:

```json
{
  "name": "Arena",
  "rows": [
    "##########",
    "#........#",
    "#........#",
    "#........#",
    "#........#",
    "#........#",
    "#........#",
    "#........#",
    "#........#",
    "####D#####"
  ],
  "legend": {
    "#": {"name": "the wall", "tags": ["wall"], "blocks": true},
    ".": {"name": "the floor", "tags": []},
    "D": {"name": "the door", "tags": ["exit"]}
  }
}
```

- `rows`: one string per row, all the same length, one character per cell. Cell 0,0 is the top-left one, x grows to
  the right and y downward.
- `legend`: what each character means. `.` is floor when the legend doesn't say otherwise.
- `name`: what the screens call it. `tags` (optional): scene tags the whole map has, added to the fight's own (`--env`).
- `description` (optional): the place in a line or two, for the prose narrator (`N`): what it is, what it looks and
  smells like (`"a corner grocery after closing, one tube light buzzing over the tills"`). Without it the narrator has
  only the name and the features around the fighters, and invents the rest.
- `dark` (optional): `true` for a dark map, where only the legend's lights light anything ([Darkness](#darkness)).
- `ceiling` (optional): lights hung over the cells, blocking nothing ([Ceiling lights](#ceiling-lights)).
- `fog` (optional): fog drawn over the map, `{"density": 0.4}` (over 0, at most 1) with an optional `"color"`
  (`#rrggbb`, default a cold grey `#b8c2ca`). It drifts slowly while the map shows and is only drawn: it hides nobody
  and changes no rule ([Fog](map.md#fog)). A scenario can give its own or none. The editor's map form has the
  density (0, no fog, to 1 in steps of 0.05) and the colour beside the dark tick.

## Legend entries

Each character's entry describes a feature:

- `name`: how the narrator calls it ("the wall", "a table"); "the" for a single thing, "a" for one of several.
- `tags`: words actions and the rules look for. `wall` (a wall slam, being driven back against it), `exit` (where
  fighters can run for it, and where joiners come in), `tree` (a creature's bark rub); any others you like.
- `blocks`: `true` for a cell nobody can stand on.
- `cost`: what entering costs, in steps (default 1). On a free cell it is slow ground ("the trash bags (slow 2)"); on a
  blocking cell it makes it **crossable**: you can climb over, paying the cost, but not stop there ("a table (climb
  2)").
- `opaque`: whether it blocks sight. By default what blocks movement blocks sight too: say `false` for a window or a
  fence, `true` for a crowd or a bush you can push through but not see through.
- `cover`: `1` (low: a table, a bench, a fountain's rim) or `2` (high: a bar counter, a dumpster). Someone standing
  next to it gets it on their defense against a throw or a shot that flies over it from 2 or more cells away
  ("+ 1 behind a table" in the log). It never hides anyone, so give it to a cell that doesn't block sight
  (`opaque: false`); on an opaque cell it never applies, and the editor's checks say so. The editor's legend panel
  has it as "low cover" / "high cover".

  Cover counts only for the one crouching behind it. With a table between two fighters, each standing next to it,
  neither gets it from the other: the table is next to the thrower too, and you don't hide behind the furniture you
  lean over to throw.

  ```
  A T . B     B gets the table's cover against A (it is next to B, two cells from A)
  A T B       nobody does: the table is next to both
  ```

  The bar's tables (1) and its counter (2), the park's benches, fountain and railings (1) and the alley's dumpsters
  (2) give cover; walls, pillars, crates, hedges, bushes and crowds stay opaque.
- `slide`: `true` for sliding ground (a polished court, ice). A fighter **pushed** onto it skids on the same way, one
  cell after another while the ground slides, at most 3 cells beyond the push, and stops on the first cell that doesn't
  slide, against a wall (slammed into it, as a push that hits a wall: its `shoved` effects, backed against it) or
  before someone. Every cell they skid across does to them what a push onto it does. Walking, a drag and a throw's
  landing never slide. The narrator says they skid across it; the legend has it as "(slides)". Rec Center Court's
  floor slides: the benches, ball carts and hoop stanchions are what stops a slide there.
- `soft`: `1` or `2` for soft ground (padded ropes 1, a mat 2). A hit that throws, drags or pushes someone onto it,
  or knocks them down on it, deals that much less damage (never below 0), and a soft cell's own `shoved` effects
  hurt that much less too. A blow to someone who only stands on it is not softened. The narrator says it takes the
  sting out; the legend has it as "(soft 2)". Iron Gym's canvas is soft 2.

### Cells that do things

`effects` lists what a cell does to whoever is on it:

```json
"h": {"name": "the chairs", "tags": [], "cost": 2,
      "effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 6}, "conditions": ["prone"],
                   "text": "trips over a chair"}]}
```

- `when`: `enter` (a cell the fighter walks into on their turn), `stay` (the cell they end their turn on, even a
  skipped one) or `shoved` (a cell they are pushed, dragged or thrown onto, or the wall a push stops at: the
  fireplace burns whoever is shoved against it). Burning oil gives `burning` on `enter` and on `stay`; puddles and
  ponds give `wet`.
- `check` (optional): d10 + the stat meeting the `dc` avoids it.
- `conditions` and/or `damage` (dice): what it does. `damage_type` names its type (absent: `blunt`), and
  `damage_also` adds extra parts, `{"dice": "1d4", "type": "fire"}` each ([Damage types](rules.md#damage-types)); soft
  ground only takes off the physical ones.
- `text`: what the narrator says it does ("steps on broken glass"); `avoid_text` when the check is met ("jumps clear").
- `once`: `true` for a trap that springs once per cell, check met or not.
- `push`: `{"cells": 2, "dir": "s"}` throws them that many cells one way, `dir` one of `n`, `ne`, `e`, `se`, `s`,
  `sw`, `w`, `nw` (north is up the map). It pushes as a shove does: it stops before a wall, another fighter or a
  squeeze between two walls (the cells it couldn't cover are in the turn's record), and ends on the first cell of open
  air, where they fall. The cells it puts them on apply their `shoved` effects (spikes below a ledge). A push on
  `enter` ends their movement there, as a trip does: the rest of the move is lost, and an action they hadn't taken yet
  never comes; a push on `stay` comes at the end of their turn. An effect may push and do nothing else, but a
  `shoved` effect can't push (pushes would chain). A spring plate:

```json
"n": {"name": "a spring plate", "tags": [], "tile": "pressure_plate",
      "effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 7}, "push": {"cells": 2, "dir": "n"},
                   "text": "is caught by a spring plate", "avoid_text": "keeps their feet"}]}
```

Each effect works at most once per fighter per turn. Moving onto a risky cell is never forbidden: the details pane
warns ("through the chairs: AGI 6 or prone") and the AI weighs it.

### Spills

Some actions leave something on the floor that isn't part of the map: a ghoul's **acid splash** spits a cone of
burning bile, and every floor cell of the cone (not a wall, not open air) holds a puddle of acid, hit or miss. A
puddle burns whoever **walks into** it (each acid cell crossed is its own check), is **shoved, dragged or thrown**
onto it, or **starts their turn** in it (a skipped turn too: someone out cold in it keeps burning): END against 11, or
1d4 `acid`. A cell checks a fighter once a turn, however often they step on and off it. Ghouls are immune to acid
and wade through their own.

A puddle lasts three of its spitter's turns (counted at the end of each, not the turn it was laid); once the spitter
is dead or gone, everyone's turns count it down. A new splash on a puddle replaces it. Drying leaves the floor
**etched**, a mark like a scorch ("the acid fizzles away"). The details pane warns of a puddle on the way ("through
the acid: END 11 or 1d4 acid"), and the AI walks round one when it costs it nothing (a ghoul doesn't bother). In the
browser the spit flies as a spray of green drops, the puddle fizzes and thins as it dries, then fades over its etch.

The step is `spill` in an area action's `always` list ([Actions](actions.md)): its `kind` (`acid`), `turns`, `damage`
and optionally `check`, `damage_type` and `damage_also`.

In the editor, the legend panel's `more…` button (`effects (1)` once it has one) opens the entry's effects as rows,
with `+ add effect`, its `spent_name` and its light; it checks them as you type and Apply waits until they are right
([The editor](editor.md#maps)).

### Hidden traps

A legend entry with `hidden: true` looks like floor (on the map, in the legend, in the narrator's words) until one of
its effects goes off on that cell; then it shows. It must look like floor to the rules too: no `blocks`, no `cost`,
not opaque. `spent_name` names the cell once its `once` effects are spent ("a sprung trap"). The bar's pressure plate:

```json
"p": {"name": "a pressure plate", "tags": [], "hidden": true, "spent_name": "a sprung trap",
      "effects": [{"when": "enter", "once": true, "check": {"stat": "AGI", "dc": 7}, "damage": "1d6",
                   "conditions": ["prone"], "text": "is thrown off balance by a hidden plate", "avoid_text": "jumps clear"}]}
```

The editor draws hidden cells dimmed, so you can see where you put them.

### Lights

`light: N` (1 to 20) makes a feature a light: it is bright in a core of about 0.6 × N cells round it and fades out
softly, reaching 3.5 × N cells (a `light: 2` lantern reaches 7 cells, faintly). Walls stop it and cast hard shadows;
a cell with cover lets part of it through (low cover about two thirds, high cover under a third), except to its own
object: side by side cells of one cover entry (a row of freezers) are one object and don't shade each other; lights
next to each other add up. `light_color` (`#rrggbb`) tints it. On a map that isn't dark, lights are only drawn, as a soft glow:
they change no rule. The bar's fireplace is `"light": 4, "light_color": "#ffb347"`.

In the browser the light is worked out live: fighters cast a soft shadow (they block half the light), lights flicker
by their tile (a fire, a brazier or a fireplace, lava and water waver, a neon sign buzzes off now and then, a strobe
pulses), a firebomb's or a dragon's flames light the room while they burn, and on a dark map the eye adapts to the
light it sees, so a few lava pools can light a whole cave and a flash closes it down for a moment. A browser without
WebGL2 only shades the unlit cells.

### Ceiling lights

A legend light spends its cell: the lamp is whatever its entry is. A `ceiling` hangs lights over the map instead,
on a layer of their own: a lamp over the middle of an aisle, candles on a table, a torch over a wall. A ceiling light
is only a light: its cell keeps its entry (floor stays walkable, a wall stays a wall), nothing stands on it, picks it
up or breaks it, and it stops no movement, no sight and no other light. It is never drawn in a fight, only its light.

```json
"ceiling": {
  "rows": [
    "..........",
    "..L....L..",
    "..........",
    "....f.....",
    ".........."
  ],
  "legend": {
    "L": {"kind": "lamp", "light": 6, "color": "#f4f8ff"},
    "f": {"kind": "fire", "light": 2, "color": "#ff9a3c"}
  }
}
```

- `rows`: rows of the map's size, `.` for no light, a glyph of the ceiling's own legend elsewhere.
- `legend`: one character (not `.`) to a light: `kind` `fire` (it flickers in the browser, as a fire tile does) or
  `lamp` (steady); `light` its radius, as a legend entry's (1 to 20); `color` (optional, `#rrggbb`) its tint; `blink`
  (optional, a lamp's only) `true` for a lamp that fails at random moments: dark for a spell of a tenth of a second to
  over a second, often stuttering back with a few short flashes, each lamp on its own rhythm.
- On a map with [levels](#levels), each level can have its own `ceiling` rows (only rows), drawn from the map's
  ceiling legend; a level without them has no ceiling lights.

A ceiling light lights exactly as a legend entry's `light: N` on its cell would, on its own level, from the cell's
centre (so a lamp over a wall lights both sides of it); where a cell has both, the larger counts, once. On a dark map
it counts for the rules like any light ([Darkness](#darkness)), and a blinking lamp counts as always on: the blink is
only how the browser draws it, so a fight plays the same whatever the picture shows. The Grocery Store's eight
hanging lamps are ceiling lights over its aisles; its shelf end-cap lights stay legend lights. The editor paints the
layer with the map form's `ceiling` button ([Editor](editor.md)).

### Darkness

A map with `"dark": true` is lit only by its legend's and its ceiling's lights: a cell is lit when the light reaching it, all its lights
added up, is at least a tenth of a light's full brightness (a lone `light: 3` lights about 4 cells straight out, and
the corners of the square 3 cells round it). A wall or a chimney in the way leaves a cell dark; high cover between
can too; fighters never do. A tileset's lights never count. On a dark
map, a throw or a shot from 2 or more cells away (the actions cover counts against) at someone standing on an unlit
cell gives them **+2 on the defense** ("in the dark" in the log), on top of any cover; in melee the dark changes
nothing, and it never hides anyone. The fight screen draws the unlit cells dimmer, and the legend shows an "unlit"
sample. The AI keeps to the dark against a thrower and would rather throw at someone under a light. Club Nocturne,
Old Attic and Dragon's Lair are dark: the strobes, the DJ booth, the neon signs, the chimney's lamp, the dormer windows
and the lava light them.
A dark map with no light gets a warning in the editor's checks.

## Levels

A map can have floors above its `rows` (the **ground level**, level 0): a loft's mezzanine, a gym's balcony, an attic
over the bar. `levels` lists them, level 1 first, each with a `name` and `rows` of the same size as the ground's, all
using the map's legend; `ground_name` names the ground level (default "the ground floor"):

```json
{
  "name": "Two Level Loft",
  "rows": ["##########", "#.......b#", "#.......b#", "#........D", "#S.......#", "##########"],
  "ground_name": "the bar floor",
  "levels": [
    {"name": "the mezzanine",
     "rows": ["##########", "#...oooo.#", "#...oooo.#", "#...oooo.#", "#........#", "##########"]}
  ],
  "legend": {
    "#": {"name": "the wall", "tags": ["wall"], "blocks": true},
    "b": {"name": "the bar", "tags": ["wall"], "blocks": true},
    "D": {"name": "the door", "tags": ["exit"]},
    "S": {"name": "the stairs", "tags": [], "up": true},
    "o": {"name": "the open edge", "tags": [], "open": true}
  }
}
```

Two legend fields make levels work:

- `open: true`: **open air**, nothing to stand on (the drop over the bar floor). Nobody walks onto it or is placed on
  it, but you see across it. It can't be on the ground level, and it is only open air (no `blocks`, `cost`,
  `effects`, cover, slide or soft).
- `up: true`: a **stair** (a stair top, a ladder, a hatch): it links its cell to the cell straight above it, on the
  next level, which must be a cell to stand on. Walking through a stair costs the cell entered, as any step; both ways
  work. It can't be on the top level.

Name levels as the narrator says them after "on": "the mezzanine", "the gallery". A cell on a level is written with a
third number, its level: `[3, 2, 1]` is 3,2 on the mezzanine, `[3, 2]` (or `[3, 2, 0]`) on the ground level. Scenarios,
the command line (`3,2,1`) and saved fights write cells that way ([Scenarios](scenarios.md),
[The command line](command-line.md)).

What levels change in a fight:

- Fighters on two levels are always apart: no melee, no flanking, no reach across levels. The one exception is a
  **fight on the stairs**: the two ends of a stair (the `up` cell and the cell straight above it) are next to each
  other, so fighters standing on them are in striking range (or clinch), see each other and can trade blows; the
  narrator says "jabs B on the stairs". Flanking and zone of control don't reach across a stair, and a shove, a drag
  or a throw from one end to the other moves nobody: the target braces on the stair, the action's other effects (off
  balance, prone) still apply. So a one-wide stair is a place to fight, not a door two fighters block for each other.
- **Sight across levels**: you see someone on another level when the line between your eyes (each at the middle of
  its level's height) goes through open air wherever it crosses a floor, and nothing opaque on the level it passes
  through blocks it. Under a solid floor you are out of sight from above, unless the line comes in past the floor's
  edge. So a throw, a shot or a taunt reaches another level when its target is seen; for range, each level of
  difference counts one cell more (a bottle thrown 3 cells across and one level down flies 4). A throw or a shot from
  above gets +1 to attack ("from above"), one from below -1 ("from below"); cover next to the defender, on their
  level, counts as usual. The narrator says "throws the bottle down from the mezzanine at B" or "up at A on the
  mezzanine". A light lights its own level only, and the narrator names only places on a fighter's own level.
- A move goes up or down through the stairs only; the narrator says "goes up the stairs to the mezzanine".
- **Falls**: a push (its slide too) or a throw that puts someone onto open air drops them straight down to the first
  cell below that isn't open air, and they land there when they can stand on it and nobody does. Otherwise they land
  on the nearest free cell of that level by walking steps from it (from beside it when it is a table, a counter or a
  wall), so never in the room behind a wall: a table or a counter they crash onto stops the fall on its level, and
  its `shoved` effects hit them as if they were slammed into it. A push stops on the first open-air cell. The fall deals 1d6 per level and knocks them prone unless they pass an AGI
  check (d10 + AGI against 8, plus 2 per level beyond the first); soft ground where they land takes its `soft` off.
  The narrator says "goes over the open edge and crashes down to the bar floor". The AI sees a ledge as a hazard it
  can shove someone off.
- The narrator names the level of every place: "by the bar on the bar floor", "near the open edge on the mezzanine".
- The lint warns about open air above a cell nobody can stand on (a wall, a table): a fall there lands beside it.

The fight screen draws one level at a time and hints at the others ([Levels on the map](map.md#levels)). The editor
paints every level: its level bar adds, renames, moves and removes them, and the legend panel's "between levels" sets
open air and stairs ([Levels in the editor](editor.md#levels)). The Mezzanine Bar (and its scenario, Up on the
Mezzanine) is a small map with a mezzanine to try them on. The Spike Bridge (The Bridge) is a deck over a gorge of
spiked rocks, with rope ladders back up at either end; three duel maps have a floor above too: Riverside Loft's
mezzanine (the duel starts up there), Club Nocturne's VIP gallery and Rec Center Court's stands. The Tower (Tower
Top Duel) is five levels high: a spiral stair turns a quarter round the newel at each landing (a stair cell above a
stair cell climbs on), and the duel starts on the bare top, with no railing and a four-level fall on every side.

## Overworld layers: risk and encounters

A map used as a world's overworld map can carry three more keys (a fight ignores them):

```json
"risk": ["..........", ".1111155..", ".1111155..", ".........."],
"areas": {"rows": ["..........", "......dd..", "......dd..", ".........."],
          "legend": {"d": {"name": "the docks", "encounters": [{"scenario": "Dock Gang", "weight": 2}]}}},
"encounters": [{"scenario": "Road Ambush"}, {"scenario": "Wolves in the Park", "when": "night"}]
```

- `risk`: rows of the map's size, a digit `0`-`9` per cell (`.` is `0`): the chance of an encounter there, ten times the
  digit in percent. A row of another size or another character is refused ("risk row 0: 'x' is not a digit").
- `areas`: rows of the map's size, `.` for no area and a glyph of the legend elsewhere; each legend entry has a `name`
  and its own `encounters`.
- `encounters`: the map's default table, for the cells in no area. An entry is a `scenario` (by name or file, like
  `--scenario`), a `weight` (1 or more, default 1) and an optional `when`, `day` or `night`.

How the dice use them is on the [Worlds](worlds.md#the-risk-of-the-road) page. In the editor the map form paints both
layers: see [The editor](editor.md#maps).

## Tiles and tilesets

How a cell looks comes from the **tileset**, not from the map file. Two ship in `data/settings/base/tiles/` (uuid files, known by
name):

- `dark`: coloured tiles, joined walls, floor textures; the fight screen and the editor draw with it unless told
  otherwise.
- `ascii`: the map's own characters, doubled, without box-drawing or braille characters.

There is no `light` tileset any more: the screens have one dark theme. `--tiles light` is refused before anything is
served, naming the tileset file it couldn't read.

```bash
uv run fight "Aida Grassi" "Zoie Ross" --map "The Bar" --tiles ascii
uv run editor --tiles ascii
```

A tileset picks a tile for each legend entry from its tags (a `wall` gets a wall tile, an `exit` a door), so a new map
looks right without naming any tile. To choose one yourself, give the entry a `tile` (`"tile": "wood_table"`); the
editor's legend panel lists every tile of the tileset. A tile the tileset doesn't have is drawn as its default.

A tileset is a JSON file too: `--tiles NAME` loads your own by its `name`, `--tiles PATH` by its file. It has a `name`, `tiles` (each with a two-character
`glyph`, `fg` and `bg` colours, and optional `variants`, a `checker` background, `join` for walls that connect, a
`light`, `liquid` and `wet`), `defaults` (which tile a legend entry gets from its tags, in order), the `floor` tile, `objects` (how ground
objects are drawn, by tag), and optional side colours. The `dark` tileset is the reference.

A tile's `liquid` (`water` or `lava`) says its cells are a liquid: they are drawn moving, as ripples or
as a crust split by glowing cracks, in the tile's own colours (for `lava`, `fg` is the crust and `bg` the glow), and no
mark settles on them. It changes no rule; a cell's effects are what its legend entry
says. `dark` marks its `water` and has a `lava` tile: Dragon's Lair's lava fissure and Foundry Floor's
slag channel use it, while burning oil stays `fire`, which isn't a liquid. A tileset of your own stays still until its
tiles say `liquid`.

A tile's `wet` (`water` or `oil`) says its cells are a shallow wet floor: a puddle, meltwater, spilled beer, an oil
slick. They are drawn as the floor they lie on, under a still, see-through film of water (inked from
the tile's `fg`) or of dark amber oil with faint rainbow bands, and a stain that lands there blooms in the water or
beads on the oil ([The map](map.md#marks-on-the-ground)). A tile is `liquid` or `wet`, never both. `dark`
marks its `puddle` tile `"wet": "water"` and has an `oil_spill` tile (`"wet": "oil"`) that the shipped oil slicks
use. No rule reads `wet`: a puddle's slip is its legend entry's effects.

Which floor a wet cell lies on is its legend entry's `under`, a tile name (`"under": "asphalt"`); without one it is the
tileset's `floor`. Every cell of the entry gets that floor, so a puddle that lies across two floors is two entries,
each naming its own (the Grocery Store's meltwater: `"under": "court_floor"` in the freezer, `"under": "floor"` in the
shop). The lint warns about an `under` the tileset lacks (its floor is drawn), one on an entry whose tile isn't wet,
and one that names a wet or liquid tile.

A tile's `flames` (`fire`) draws flames licking over its cells, for as long as the map shows them, under the fog and
over whoever stands there. Like `liquid` it changes no rule. `dark` sets it on `fire` (burning oil), `brazier` and
`fireplace`.

A tile's `cold` (`true`) says its cells are snow or ice: with gore on ([The map](map.md#gore)), blood there dries ten
times slower. It changes no rule, and no shipped tile is cold yet.

A tile's `height` (cells, 0 to 3), `inset` (0 to 0.45) and `face` give it a shape in the browser's
[3D view](map.md#the-3d-view-and-the-tactical-view): `height` is how tall its cells stand (0: flat, even on a blocking cell),
`inset` how far its edges are drawn in from the cell's (a table's top doesn't fill its cell; a stool's barely does),
and `face` the pattern on its sides: `brick`, `stone`, `plank`, `rib`, `cone`, `felt` or `plain` (the default).
`inset` and `face` need a `height`. Two cells side by side of the same height join: a row of tables is one table top,
a lamp in a wall is one wall. A tile with no `height` stands as the rules say: a blocking cell that blocks sight is a
wall (1.15 tall), another blocking cell a low block (0.45), the rest is flat. `dark` gives its walls 1.15, its bar
counter 0.5, its tables 0.38, its pool tables 0.42 and its speakers 1. Like `liquid`, the shape changes no rule.

A tileset's optional `marks` styles the [marks on the ground](map.md#marks-on-the-ground): `opacity` (0 to 1, default
0.65; 0 draws none), the `blood` and `scorch` colours (`#rrggbb`) and `glyphs`, a kind (`drip`, `blood`, `spray`,
`pool`, `scorch`, `singe`) to a list of two-character glyphs picked from per mark (a scorch's first one is drawn at the
middle of a burst). A key left out keeps its default: `"marks": {"opacity": 0.4}` only draws them fainter.

The editor's **Tilesets** group edits them: every tile drawn in its own look with its fields, the rules, the colours
and a preview. A new tile can go into every tileset at once (a pool table needs a look in dark and in light), and a
renamed tile is renamed in the tilesets, their rules and the maps that name it. New tileset copies the open one under
a new name; the shipped three can't be deleted ([The editor](editor.md#tilesets)).

## Checks

The editor checks a map as you paint it. **Errors** stop it from being saved: rows of different lengths, a character
missing from the legend, no cell to stand on, a hidden entry that blocks, a level of another size than the ground,
open air on the ground level, a stair on the top level or under a cell nobody can stand on. **Warnings** don't: no
exit (nobody can run for it), floor cells that can't be reached from the rest, a level no stairs reach, a legend entry
no cell uses, a tile the tileset lacks, a tag no action asks for. The right panel also sums the map up: its size, the cells to stand on and the blocking ones, its
exits, and which tile each entry is drawn with.
