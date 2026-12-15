# The editor

```bash
uv run editor
```

One app for everything a fight is made of: the common actions, creatures, fighter sheets, common objects, maps,
scenarios and tilesets. It makes, edits and deletes the files, checks them as you type, and shows balance figures for
actions and a strength rating for characters. It never touches a running fight's state.

![The editor on an action](images/editor-action.svg)

## The layout

- **The tree** (left): Common actions (each file, its actions by category), Creatures, Fighters (each with their own
  actions under them), Objects, Maps, Scenarios, Tournaments, Campaigns, Tilesets. Fighters, maps, scenarios,
  tournaments, campaigns and tilesets can be grouped in folders (see [Folders](#folders)). Highlighting a node opens it in the middle.
- **The form** (middle): a row per field, grouped in sections. Hover or focus a field and the help line under the form
  says what it does. The **JSON** tab shows the same record as JSON; edit it there and apply to change several things
  at once (or the fields the form doesn't have).
- **The right panel**: the checks (errors and warnings) and, depending on what is open, balance figures, the strength
  rating, or a map's or scenario's summary.
- **New**, **Copy**, **Export** and **Delete** under the tree, and under them **Folder**, **Rename** and **Move**;
  ctrl+s saves, ctrl+q quits (asking first when something isn't saved). ctrl+b hides the tree and its buttons for more
  room, and shows them again (so does the tree's panel key, `t`).

## From the keyboard

Every panel has a key, written at the end of its border title (the form and JSON on their tabs). The keys are plain
letters, so they work whenever you are not typing in a text field; **Esc leaves a text field** (an input, a choice or
a text area) for the panel that holds it, and then the key works: Esc, then `t`. Esc changes nothing in the field, and
every edit already applied as you typed. An open choice closes on the first Esc; the JSON text and a scenario's
briefing, which hold no panel, send Esc to the tree.

| Key | Panel | Shown for |
| --- | --- | --- |
| `t` | Records, the tree | always |
| `F` | Form: opens the Form tab and focuses the form (for a map, scenario or tileset its first field) | always |
| `n` | JSON: opens the JSON tab and focuses the text | always |
| `i` | Figures, the right panel | always |
| `M` | Map: the painter or the scenario's placer | a map, a scenario |
| `g` | Glyphs, the palette | a map |
| `e` | Entries | a scenario |
| `d` | The selected entry's fields | a scenario |
| `b` | Briefing | a scenario |
| `p` | People | a tournament |
| `T` | Tiles | a tileset |
| `R` | The selected tile's rules | a tileset |

A key whose panel the open record doesn't have (`M` on an action) says so in a toast. The painter, the placer and the
tree keep their own Esc (drop the corner, cancel the zone, clear the marks).

## New, Copy and Delete

The three buttons (and ctrl+n for New) act on what is highlighted in the tree, else on what the form shows:

| Highlighted | New | Copy | Delete |
| --- | --- | --- | --- |
| an action, or a category | an action in that file or character (that category) | the action, with a new id | the action |
| a fighter, Fighters, or one of its folders | a fighter: a name, a tier and a style | "<name> copy", a file of its own | the sheet's file |
| a creature, or Creatures (or one of its files) | a creature: an id, a name, a type and a file | `<id>_copy`, next to it | the template |
| an object, or Objects | an object: a name and a file | "<name> copy", next to it | the object |
| a map, Maps, or one of its folders | a map: a name, a size, walls or not | "<name> copy" | the map's file |
| a scenario, Scenarios, or one of its folders | a scenario: a name and a map | "<name> copy" | the scenario's file |
| a tournament, Tournaments, or one of its folders | a tournament: a name | "<name> copy" | the tournament's file |
| a campaign, Campaigns, or one of its folders | a campaign: a name (a party of two, no steps yet) | "<name> copy" | the campaign's file |
| a tileset, Tilesets, or one of its folders | a tileset: a copy of the open one, renamed | "<name> copy" | the tileset's file |
| a folder (any of the above) | a record of its kind, in that folder | | the folder: its records move up |
| a tile, in the tileset form's list | a tile | `<name>_copy` | the tile |

A new or copied fighter, map, scenario, tournament or tileset gets a file of its own with a uuid name (see
[File names and Export](#file-names-and-export)). New puts it in the folder highlighted (on a record, that record's
folder; on the group, the kind's own folder); Copy puts the copy next to the original.

Nothing is written before ctrl+s: a new record is marked unsaved (`*`) and its file appears on the first save; a
deleted one leaves the tree and every list at once, and its file (or its entry in a file) goes on ctrl+s. Quit without
saving and the disk is as it was. Delete always asks first, and says what still uses the record: the scenarios that
name a sheet, a creature, an object or a map, the saved fights on a map, the maps that name a tile. Those scenarios
then show the error in their checks. The shipped tilesets (dark, light, ascii), a tileset's floor tile and a tile a
default rule names can't be deleted. A creatures or objects file whose last entry is deleted stays, empty.

## Folders

![The editor's tree with folders](images/editor-folders.svg)

Fighters, maps, scenarios, tournaments and tilesets each live in a folder of their own (`data/settings/modern-city/fighters/`,
`data/settings/modern-city/maps/`, ...), and those folders can hold subfolders: a cast per story, maps per setting. The tree shows each
subfolder as a node under its group, nested as on disk, folders first (by name), then the records; a folder says how
many records it holds, its subfolders included (`city (3)`). An empty folder is shown too. Common actions, creatures
and objects are files of lists and keep their tree as it is.

- **Folder** makes a new folder in the folder highlighted (on the group or on a record at the top, in the kind's own
  folder). It asks for a name; a name that is empty, holds a `/` or `\`, starts with a dot, or is already taken there
  is refused, saying why.
- **Rename** renames the highlighted folder; its records move with it.
- **Delete** on a folder asks first, saying how many records it holds, then moves every record and subfolder it holds
  up into its parent and removes it: no record is deleted. A subfolder meeting one of the same name in the parent is
  merged into it; a record whose file name is already taken there makes the delete refused, naming it.
- **m** marks (or unmarks) the highlighted record, shown `●` before its name; marks hold one kind at a time (marking
  a map clears the marked fighters), and **Esc** clears them all.
- **Move** asks for the target folder (the kind's own folder, `(root)`, and every folder by path, `city/harbour`) and
  moves the marked records there, or the highlighted one when nothing is marked. A move is refused, naming the record,
  when a file of the same name is already in the target. A moved record keeps its file name and its content.

Like every edit these happen on disk only on ctrl+s (a new folder, even empty, is made then; a folder a rename or a
delete leaves is removed once empty, and kept, with a warning, when it still holds files the editor doesn't know).
Quit without saving and nothing moved.

Links follow: on save the editor rewrites every link it holds to a moved file (a scenario's map, its presets' and
waves' sheets, a tournament's participants and team members), and the records whose links changed are saved with
it. A tournament's rounds name scenarios by file name and need nothing. A file moved by hand into another subfolder
is still found by its uuid name, by the scenarios, the tournaments and the fights and tournaments saved before the
move (a readable name such as `alley.json` is not searched for: two of those may coexist).

## Saving

ctrl+s writes every changed file, each in its own format (indentation, line endings, layout), so an untouched file is
written back byte for byte. It refuses while any changed file has an error, and lists the first ones. Only what you
changed is written: browsing writes nothing.

Saving a common actions file also copies it into the `brawl-character` skill's `references/common_actions/` (the
mirror), and a common objects file into `references/common_objects/`, so the skill knows the new moves and objects.
`--mirror DIR` sends the action copies elsewhere (the object copies go to its sibling `common_objects/`),
`--no-mirror` turns both off.

## Settings

The editor works in one setting (`--setting NAME`, else the default; see [Settings](settings.md)), and its title
names it. Its lists hold the setting's whole library: a record that comes from the setting it builds on is dimmed and
marked "from base"; one of the setting's own that replaces an inherited one is marked "overrides base".

- **New** records go into the active setting's own folders.
- **Saving an inherited record** never touches the parent's file: a fighter, map, scenario, tournament, campaign or
  tileset is written to the same place in the active setting's folder; a common action, object or creature goes into
  the setting's own `actions.json`, `objects.json` or `creatures.json` (made when missing). From then on it is marked
  "overrides base".
- **Deleting an override** removes the setting's copy, and the inherited record shows again.
- **Deleting an inherited record** asks "Hide ... in this setting?": yes adds it to the setting's `hide` on ctrl+s,
  and it leaves the lists. The parent keeps it.

Only the Base setting's common action and object files are mirrored into the `brawl-character` skill: in any other
setting, saving them writes no mirror. To change Base itself, open the editor with `--setting base`. A broken
`setting.json` is reported when the editor opens.

## File names and Export

Fighters, maps, scenarios, tournaments and tilesets are each a file of their own, named by a random id (a uuid, such
as `9b2c4e1a-7f3d-4c8e-a1b2-3c4d5e6f7a8b.json`). The name you see is the record's `name`: rename a fighter or a map
and its file stays where it is, so the scenarios and tournaments that link to it keep working. The tree shows names,
never the uuids. The command lines find these by name too (`uv run fight "Aida Grassi" "Zoie Ross" --map Arena`).

**Export** (the button, or ctrl+e) writes a readable copy of the open fighter, map, scenario, tournament or tileset,
to share or keep: it asks for a folder (`data/exports/` by default, created if needed; Esc cancels) and writes
`<its name>.json` there (`aida_grassi.json`, then `aida_grassi_2.json` when that one is taken), as the editor has it,
unsaved changes included, its links unchanged. Other records (actions, creatures, objects, tiles) live in shared files
and don't export.

A file you put in a data folder by hand loads whatever its name. `uv run fights-uuid-names` gives such files a uuid
name and fixes the links to them (see [The command line](command-line.md#file-names)).

## Actions

Select an action in the tree. The form has a section per part of an action: Basics, Roll (the roll is switched on and
off as a whole, and keeps its values while off), the five **step lists** (Before the roll, Always, On success, On a crit,
On a miss) and Requirements, then Stance. A step list shows a block per step: a title line (`▼`, the step's type in
bold, then what it does), its fields (every field has its help) and an `x` on the title line to remove it. The title
line folds the block like a section title: click it, or press Enter or Space on it, and only the title stays (`▶`);
again and the fields come back. Folding is only how the form looks: it isn't saved and doesn't make the action
unsaved, and every step starts open when you open an action. The `+ step` picker adds a step of a type the list and
the action allow, at the place the engine plays it. A step you remove and add back in the same session comes back with its values. The `margin`
box (`min_margin`) is there only where a roll decides: a step in On success or On a crit of an action that rolls. A
self action with no roll shows only On success. [Actions](actions.md) explains every field and every step.

A file in the old action format opens converted, marked unsaved, with a notice: save to rewrite it in the new format.

The right panel computes the action's figures in the background, a moment after your last change: hit and crit
chance, damage per use and per stamina, the chance of each condition, hit chances at stats 3, 5 and 7, and the common
actions of the same category against the same matchup. Choose the **attacker** and **defender** at the top: every stat
at a level, or a real sheet.

New adds an action to the highlighted file or character (in the highlighted category), Copy duplicates the open one
with a new id, Delete removes it after asking.

## Fighters and creatures

Select a fighter or a creature (the name itself, not one of its actions) and the form edits the sheet or template:
identity, stats, reasons, initiative, movement, equipment. A sheet's HP and stamina follow END while they are the
builder's formula. [Characters](characters.md) and [Creatures](creatures.md) list the fields.

Under equipment, **pack** is what the fighter carries besides what they hold: common objects by name, comma separated
("bandage, pocket knife"); a personal object the sheet already carries is kept by its name. Its help line under the
form says the load against the capacity ("Now: load 2 of 20"); a pack past 2 × STR + 2 or with something bulky is an
error, and the sheet isn't saved until it is fixed. Emptied, the field leaves no `pack` in the file. **worn** beside it
is the equipment they have on, the same way ("motorcycle helmet, leather jacket"); two pieces for one slot, three
accessories, something that isn't equipment or a load past the capacity is an error.

The right panel rates the character a moment after your last change: the **strength** level, how they do against
each reference fighter, how they win and lose, what they use most. It takes a few seconds; while it runs the panel
says "fighting the ladder...". A character with errors isn't rated; a fixed creature isn't either. After the level
come the own actions the reference fighters can never be the target of, then, for a sheet, the **roster** line (how
many of the other sheets it beats, unsaved edits counted) and, for a creature, its **pack** figure (how many of it
make one level-5 person); each is worked out after the level and starts over on your next change
([Characters](characters.md#how-strong-are-they)).

![The strength panel](images/editor-strength.svg)

Renaming a fighter warns you: a saved fight knows them by their old name.

**A new fighter** (New with Fighters highlighted) asks for a name, a tier and a style: every stat starts at the
tier's average, initiative, HP and stamina as the character builder computes them, no own actions yet. Its file is
a new uuid file in `data/settings/modern-city/fighters/`; a name another sheet has (in any case) is refused. Write the reasons and the stats, then
add their moves: highlight the "(no own actions)" line under them and press New. **A new creature** asks for an id
(snake_case, not taken), a name, a creature type and a file of the creatures folder, or a new file name; it starts
with every stat at 5 and no actions.

## Objects

Select an object under Objects. The form has its name, tags (comma separated), `requires` (the stats needed to pick
it up), `damage`, `damage_type`, `damage_also` (extra parts typed as `1d4 fire, 1d6 poison`), `damage_stat`, `bleeds`, `inflicts` (the conditions a hit gives, with a margin and turns), `range_mod` (the to-hit change at each distance), `uses` and
`weight` (what it weighs in a pack: empty is the derived weight, which the empty box shows);
for a consumable, the **Use** section's rows say what using it does: `heal` (dice), `stamina` (negative takes),
`remove` (the conditions it ends), `gives` (condition rows with turns and an optional check: a stat and a dc) and
`hurt` (HP, with an optional check), and together write its `use` (all empty: no `use`). For a piece of equipment,
the **Wear** section: `slot` (empty removes the whole `wear`), `stats` (a bonus per stat), `resistant` (damage
types, ticks), `attack` and `defense` (a term per category, `shot` or `all`), `immune` (conditions and damage types,
ticks) and `resist`
(condition rows with a stat and a dc); only the boxes you fill are written. [Objects](objects.md)
explains each one; a `use` without the tag `consumable`, or the tag without a `use`, is an error, and the same for a
`wear` and the tag `equipment`. The right panel shows its checks (a name another object has, in any case, is an error; an unknown
tag, damage on something you can neither swing, throw nor shoot, or a `range_mod` on something that isn't ranged are
warnings), what it does in a fight, and the scenarios that use it.

A `damage` step's block has `type` and `also` (extra parts, typed as `1d4 fire, 1d6 poison`), a hold has
`damage_type` and `damage_also`, a map legend's effect the same two boxes, and the sheet and creature forms tick
`resistant` and `immune` ([Damage types](rules.md#damage-types)).

![The object form](images/editor-object.svg)

Scenarios name objects by name: a rename or a delete shows in their checks at once (the rename's warning lists them).
A sheet starting with an object keeps its own copy.

## Maps

Select a map under Maps. The form has its name, scene tags, description (for the prose narrator) and size, the **painter**, the **palette** and the
**legend**.

![The map painter](images/map-painter.svg)

The painter draws the map with the app's tileset, hidden cells dimmed. Click it or tab to it, then:

| Key | Does |
| --- | --- |
| arrows, `h j k l` | move the cursor |
| space, Enter, a click | paint the selected glyph on the cell |
| `r` | fill a rectangle: press at one corner, move, press at the other |
| `o` | outline a rectangle, the same way |
| `-` | a straight line, the same way |
| Esc | drop the corner you started from |
| `e` | pick the glyph under the cursor |
| `<`, `>` | paint the level on the left, on the right (a map with levels) |
| ctrl+z, ctrl+y | undo, redo |

Pick the glyph to paint in the palette (a click, the arrows, or `e` on the map). Each palette line shows the
glyph, its name and, dimmed, what it does (blocks, slow or crossable and its cost, sight, cover, its effects, hidden),
cut to the width. The **legend panel** under the palette edits the feature you picked: its glyph (changing it rewrites
its cells), name, tags, cost, sight (as blocks, opaque, see-through), cover, ground (hard, soft 1, soft 2), blocks,
hidden, slide, its tile and the floor `under` it (a wet tile's: the dry tile the browser draws beneath a puddle's
film; unset, the tileset's floor; [Maps](maps.md#tiles-and-tilesets)) and, on the last line, its place **between
levels**: none, open air or stair up
([Maps](maps.md#legend-entries), [Levels](maps.md#levels)). The panel refuses what a map file can't hold, saying why:
open air with blocks, a cost, effects, cover, slide, soft or hidden ("open air can't give cover"), or with cells on the
ground level; a stair up that blocks or is hidden, or with cells on the top level. With the
floor `.` picked on a map whose legend has no `.`, the panel says it is plain floor (add a `.` entry in the JSON tab
to name or tag it). `+ add feature` adds one and picks it; `remove` in the panel removes the picked feature, asking
first when it is in use (its cells turn into floor). Width and height are 1 to 120; shrinking asks before cropping
anything that isn't floor. The `dark` tick next to them makes the map dark ([Maps](maps.md#darkness)); unticked, the
file has no `dark` key, and a slide or soft left at its default writes nothing either. The checks warn about a slide on
a blocking cell, soft ground on a blocking cell with no `shoved` effect, and a dark map with no light.

The panel's button before `remove` (`more…`, or `effects (2)`, or `light`) opens the feature's **effects and
light**: each effect as a row (when, an optional check stat and DC, conditions, damage, the narrator's text, once,
a push's cells and direction, the text when the check is met), `+ add effect`, the name once spent, and the light's
radius and colour (with a swatch). The dialog shows the checks for that feature as you type (an effect with no
conditions, damage or push, a push on a `shoved` effect, a digit in a text, a light colour with no light, a hidden
feature with a light) and Apply waits until there are none.
Apply is one undo step.

![The effects dialog](images/legend-effects.svg)

### Overworld layers

Above the painter, four buttons pick what it paints: **cells** (the map's glyphs, as always), **risk** and **areas**
(an overworld map's) and **ceiling** (any map's lights, below), beside the map's default **encounters** table.

- On the **risk** layer, the digits `0`-`9` paint that risk on the cursor's cell (the shapes paint the digit last
  pressed, or the one picked in the palette); the painter tints the cells with risk, warmer for higher digits, and the
  status line shows the cursor cell's chance.
- On the **areas** layer, the palette lists the map's areas; type a name and press **+ add area** (its glyph is the
  first letter of the name's last word: "the docks" is `d`), then paint it. Under the palette, the selected area's
  name and its encounter table.
- A table is one line: entries separated by `;`, each a scenario's name, then `xN` for its weight and `day` or `night`
  for when it comes: `Dogs in the Alley x2 night; Road Ambush`. It is saved by scenario file.

Undo covers both layers, and a layer never painted isn't written to the file.

### The ceiling layer

The **ceiling** layer paints [ceiling lights](maps.md#ceiling-lights): lights over the cells that block nothing. The
palette lists the map's ceiling lights (`.` erases); **+ add light** makes a new one, a lamp of radius 4 whose glyph is
the first free letter, and selects it. Under the palette, the selected light's **kind** (a fire, which flickers, or a
lamp), **radius**, **colour** (`#rrggbb`, empty for the default warm light) and, for a lamp, **blinks**; **remove**
takes it off every cell it hangs over. It paints the level shown, with the same keys and shapes as the cells. Only on
this layer does the painter draw each light's glyph over its cell, in its colour; on the other layers and in a fight
nothing marks them, only their light shows. A map saved with no ceiling light left has no `ceiling` in its file.

### Levels

The **level bar** above the painter has a button per level, the ground first (named by its `ground_name`); the one
marked is the level you paint. Click another, or press `<` / `>` on the painter, to paint the level on the left or the right.
The level painted shows the level below it faintly through its open-air cells (the onion skin), so a balcony's edge
and the stairs line up with what is under them.

![A map's levels in the painter](images/map-levels.svg)

`+` adds a level on top, all open air, the map's size: it uses the legend's open-air entry, and makes one ("open air",
`open: true`, a free glyph) when the map has none. Paint its floor where there is one. `level…` opens the level
painted: rename it (the ground's name is the map's `ground_name`), move it up or down among the levels above the
ground (the ground stays first), or remove it, after a confirmation. Every change is one undo step, as are a renamed
glyph, a removed feature and a new size, which apply to every level. Painting open air on the ground level warns you
(nothing is below it): the map's checks refuse it until it's gone.

New (with a map or the Maps group highlighted) asks for a name, a size and whether to put walls around: the new map
has a wall border and a door in the middle of the bottom row. Copy duplicates the open map. A new map's file (a uuid name) is
written on the first save. [Maps](maps.md) explains every field and the checks.

## Scenarios

Select a scenario under Scenarios: its name, scene tags, map and briefing, then the **placer** (the map with the
presets, slots `S1`, `S2`... and objects drawn on it, slot zones shaded) and the list of its entries: presets, slots,
objects, objectives, waves and each wave's fighters. The placer shows the whole map whenever it fits: beside the list,
or above it when the map is too wide for both. On a map with levels the placer shows one level at a time, its name
on the line above it: `<` goes to the level on the left and `>` to the one on the right (the ground first), and an entry placed on a level above the ground is written with its
level (`[x, y, 1]`, a zone with a fifth number). The keys of the placer:

| Key | Does |
| --- | --- |
| `f` | add a fighter (a creature or a sheet) on the cursor's cell; with a wave selected, a fighter of that wave |
| `s`, `o` | add a slot, an object on the cursor's cell |
| `w` | add a wave (round 1; write its message and add its fighters) |
| Enter, a click | move the selected fighter, slot or object there |
| `z` | mark the zone of the selected slot (every slot of its side), reach objective, wave trigger or wave fighter: Enter on two corners |
| `a`, `A` | mark the [goal](scenarios.md#goals) of the selected preset or wave fighter (where the AI walks them to and holds: Enter on two corners), clear it |
| `c` | clear a slot's or a wave fighter's cell and zone |
| `y`, `Y` | mark the party zone (where a world's random encounter places the party: Enter on two corners), clear it |
| `x`, `X` | mark a trigger zone (a peaceful place's fight starts when the party walks in: Enter on two corners), clear them all |
| Delete | remove the selected entry |
| `<`, `>` | the level on the left, on the right (a map with levels) |
| `v` | the overview |

While a zone is being marked (`z`, `a`, `y`, `x`), a mouse drag marks it too: press the button on one corner and release it
on the opposite one, exactly as Enter on each. Releasing on the cell you pressed is a click.

A wall or a taken cell is refused with the reason. Select an entry and its fields show under the list: a preset's
side, lethality, attitude, AI, `id` (what objectives call it; renaming it renames it in the objectives), greeting and
answers (what they say in a peaceful place, and the answers: `Two beers.; Or what? > fight`), where they are at night
(present, absent or asleep, in a peaceful place); for a creature, **creature** switches it to another one and keeps
everything else about the entry (a bigger one that wouldn't fit on its cell is refused with the reason); and for a
preset or a wave fighter what it starts with: **holding**
(a common object; a personal object already in the file stays as its own choice), **pack** and **worn** (common objects
by name, comma separated; a personal object stays by its name), each left blank or empty for the sheet's or creature's
own; a name that isn't an object yet writes nothing; an objective's type,
side, text and the fields its type takes (a `finish`, a course's finish line: its zone marked with `z` on the placer,
an optional count, and a side you may leave empty for a race everyone runs); a wave's trigger, message, how often it comes (`times`, `every`) and
fighters. `+ objective` and `+ wave` add
them, the arrows move the selected objective or wave, `x` removes the selected entry. [Scenarios](scenarios.md) walks
through making one.

![The objectives in the entry list](images/scenario-objectives.svg)

The right panel shows the checks and a summary: who is in it by side, each zone's free cells against its slots, the
objects, the objectives and waves. Unsaved changes to a map count: paint a wall under a preset and the scenario's
check says so at once.

Under the summary, a moment after your last change, the panel rates the scenario: its **level** ("level 6.2 for 2":
reference fighters with every stat at that level, one per slot of the party's side, win it half the time), filled in
rung by rung. Type fighters' names, comma separated, in the form's **rate for** field (it isn't saved in the
scenario) and the panel shows first its **difficulty** for them, after every batch of runs: the band, the score, the
deaths, how often someone went down, and a line per fighter. A name no sheet has is shown in red. Both play the
scenario with the AI on every side; [Scenarios](scenarios.md#how-hard-is-it) explains the numbers and the bands.

![A scenario's level and difficulty](images/scenario-difficulty.svg)

## Campaigns

Select a campaign under Campaigns (`--campaigns DIR`, default `data/settings/modern-city/campaigns/`): its name, briefing, party size and
roster, its start step, then one step at a time (picked in the step list, added, removed or moved) with its id,
scenario, side, briefing, texts, deadline (counted only in a world's story) and its rows of flags it sets, fighters who join
and ways on (a result can be `late`), then the endings.
[Campaigns](campaigns.md#in-the-editor) walks through the form and its checks. Saving refuses a campaign with errors
(a step with no way on after a loss, say) and shows its warnings in the right panel, beside a summary of every step
and where it can go.

![The campaign form](images/editor-campaign.svg)

## Worlds

Select a world under Worlds (`--worlds DIR`, default `data/settings/modern-city/worlds/`): its name, briefing, party
size and roster, its start (a map among its maps and a cell typed `x,y`, or `s` on the world placer), then its maps
one at a time (picked in the map list, added or removed) with the id (renaming it renames it where the world uses it:
the entries into it, the start, the road ends), a map file picked from the maps folder (one with errors or levels is
dimmed), `turn`, `sight` and night sight, and the **world placer** of the map shown; then its people and its stories.

The world placer draws the map shown (with its unsaved edits) and what lies on it: every entry's zone, every road
end's zone and every group's home shaded and numbered on its first cell, the start cell as `@@` on the start map.
Beside it (above it when the map is too wide for both) a list names each numbered thing: an entry by its name and
where it leads (`1 The Anchor → place anchor`, `2 To town → map town`), a road end by the road and the other end's
map (`coast_road → cove`), a group by its name (`group the wolves`). A map with no file yet says "Pick the map's file
first". The keys of the placer:

| Key | Does |
| --- | --- |
| `p` | a place: mark its zone, pick its scenario; the place and the entry into it are made together (ids from the scenario's name: `dogs_in_the_alley`, `dogs_in_the_alley_door`) |
| `m` | a map below: mark the zone of the way down, pick the map file; the world map and its entry are made together (`night_alley`, `to_night_alley`) |
| `r` | a road: mark its end on this map, choose the map at the other end, then pick the far end's zone and arrival there |
| `g` | a group: mark its home, pick its scenario |
| `s` | the world's start on the cursor's cell of this map |
| Enter, a click | select what lies on the cell (again: the next thing there); while marking, a corner |
| `z` | mark the selected thing's zone again (an entry's zone, a road end's zone, a group's home); for a selected unplaced place or map, a way into it here |
| Delete | take the selected thing off the map: an entry (its place or map stays in the world, unplaced), a road, a group |
| `>`, `<` | down into the map the selected entry leads to; up to the map above, its entry selected |
| `v` | the overview |
| Esc | cancel a marking |

A zone is marked with Enter on one corner and Enter on the opposite one (twice on one cell: a one-cell zone), or a
mouse drag from one corner to the other; the line above the placer says what is being marked and what Enter does next.
Esc at any step (the marking, a picker) makes nothing. Highlighting a row of the list selects that thing too.

The selected thing's zone is drawn highlighted, and its fields show under the placer and the list. An entry into a
place shows the entry (id, name, zone) and the place's own fields: id (renaming it renames it in its entry, the
people's homes and the stories), name, scenario, side, briefing, win, lose and done texts, `once`, `peace` (the place
opens in peace), and **remove place**, which removes the place and its entry for good. An entry into a map shows the
entry (id, name, zone, arrival) and the map it leads to. A road end shows the road: id, name, `turn`, `risk`, the
encounter table as a line of text (`Road Ambush x2 night; Wolves in the Park`, as an area's) and a row per end (a map
among the world's maps, its zone, its arrival). A group shows its id, name, scenario, home `x1,y1,x2,y2`, `at`,
`count`, `pace`, `sight`, `respawn`, `when` and `chase`. With nothing selected the details list the keys. Every field
edits the world at once, and the checks' messages show as you type.

Under the list, **Unplaced** names the places and the maps (but the start map) no entry leads to: a place whose entry
was deleted, say. Select one there and press `z` on the map to put a way into it; an unplaced place's details are its
fields and remove place. Deleting an entry is also how a place moves to another map: Delete, show the other map, `z`.

![The world placer](images/editor-world.svg)

Then its people one at a time (picked in the NPC list, `+ NPC` or `remove`: id, name, sheet or creature, home place
and preset, or home cell and side, attitude, pronoun, where they are at night, and a shop block: markup, discount,
money, haggle dc, the stock as one line, `painkillers x2; hip flask x3 daily`, and its hours (day, night or always);
`no shop` removes it), then its stories one at a time (picked in the arc list, `+ arc` or `remove`: id, a campaign
picked from the campaigns, how it starts, and one row per step of the campaign with a place picked from the world's
places; a step left without one is an error: "arcs: night_shift: step 'mezzanine' has no place"). A dialogue is
edited in the JSON tab; the form shows its outline. Saving refuses a world with errors (a map reached by two entries,
a road's end over an entry's zone, say) and shows its warnings beside a summary of its maps, where each entry leads
and the maps each road links.

Every cell and zone typed in the form has a **pick** button beside it: the start cell (on the start map); in the
details an entry's zone (on its own map) and arrival (on the map it leads to), a road end's zone and arrival (on that
end's map), a group's home and `at` (on the map shown). It opens the map in the **map picker**, with the world's
entries, road ends and group homes on that map shaded and numbered as on the placer and listed under it. For a cell,
Enter or a click picks the cursor's cell; for a zone, Enter on one corner and then on the opposite one, or a mouse
drag from one to the other; Esc cancels and leaves the field as it was. What is picked is written into the field,
which you can still type in. [Worlds](worlds.md#making-one) says what the checks are.

## Tilesets

Select a tileset under Tilesets (dark, light, ascii, and any you make). The form has its name, the floor tile, how
the legend shows a side, whether a big map's overview may use braille, a preview strip (the floor, every tile and the
object rules, each in its own look), the **tile list** and the selected tile's fields: glyph (two single-width
characters), fg, bg, variants, checker, join, lines, light, light colour, liquid (water or lava: the browser draws
the cells moving, and no mark settles on them) and wet (water or oil: a shallow puddle or spill, a still film over the
floor its legend entry names in `under`), with swatches. Below, folded: the
default rules (legend tags to a tile, the first that matches wins, the last one catches everything), the object rules
(object tags to a glyph) and the side and overview colours. Every edit is one undo step.

![The tileset form](images/tileset-editor.svg)

Under the tile list: `+ tile` asks for a snake_case name and, ticked by default, adds it to every tileset (each copy
starts from that tileset's floor colours and the glyph `??`); copy; rename (in every tileset that has it, their floor
and default rules, and the legends of the maps that name it, after one confirmation, all marked unsaved); delete. With
the list in use, New, Copy and Delete act on tiles too.

The checks: the schema's (a glyph that isn't two single-width characters, a colour that isn't `#rrggbb`, a rule naming
a tile that isn't there) block the save; a tile another tileset has and this one lacks, and a default rule an earlier
one always catches first, are warnings. When the editor draws with the tileset you edit (`--tiles`, or dark or light
by the theme), the map painter, the placer and the tile pickers show your unsaved changes.

## Options

```bash
uv run editor --fighters my_fighters --maps my_maps --scenarios my_scenarios --tiles light
```

`--setting NAME` picks the setting ([Settings](settings.md)). `--common`, `--creatures`, `--objects`, `--fighters`,
`--maps`, `--scenarios`, `--tournaments`, `--campaigns`, `--worlds` and `--tilesets` choose the folders, each replacing that
kind's folders of the setting
(or, for the first three, a single file); `--tiles` the tileset the painter draws with
([Maps](maps.md#tiles-and-tilesets)). `--open world:NAME/ID` opens a world's form at once, at its place, way in or NPC
with that id (the DM's `E` during play does this; [Running a world as its DM](dm.md)):

```bash
uv run editor --open "world:Harbor County/the_lantern"
```

An unknown world or id opens the editor as usual, with a warning naming it ("Harbor County has no place, entry or NPC
'nowhere'").

## In the browser

`uv run editor --web` serves the editor to a browser tab ([The editor in the browser](command-line.md#the-editor-in-the-browser)).
The tree, the tools, the Form and JSON tabs, the help line, the checks and the figures look and answer as they do in
the terminal, built as a web page (a field is the browser's text field: typing, selecting, pasting and undo are its
own): actions, fighters, creatures and objects are edited there, with their sections, step lists, condition
rows, matchup, figures and strength rating, New, Copy and Delete, Export of a fighter, the JSON tab (a text the
browser edits, then Apply JSON), ctrl+s and ctrl+q. The tree's folder tools (Folder, Rename, Delete of a folder,
marking with `m`, Esc, Move) work on every kind, maps and scenarios included, and saving moves the files and
rewrites the links to them. Maps are edited there too: the painter with its keys and clicks (space, Enter or a
click paint; `r`, `o`, `-` fill, outline and draw a line; `e` takes a glyph; the digits on the risk layer), the
palette and the legend panel with its legend dialog (`more…`), the layer and level bars, ctrl+z and ctrl+y, and New,
Copy, Delete and Export of a map. So are tilesets: the tileset's fields and preview, the tile list with `+ tile`,
copy, rename and x, the tile's fields with their swatches, the default and object rules and the colours, ctrl+z and
ctrl+y, and New, Copy, Delete and Export of a tileset. So are scenarios: the name, tags, map and "rate for" fields, the
briefing (its lines wrap as in the terminal), the status line, the placer with its keys, clicks and drags (`f`, `s`,
`o`, `w` add, Enter or a click moves the selected entry, `z`, `y` and `x` mark a zone by two corners or by dragging
from one to the other, `Y`, `X`, `c`, Delete, `v`, `<` and `>`), the entry list and the selected entry's,
objective's or wave's fields (the side fields suggest the scenario's sides), the difficulty in the right column,
ctrl+z and ctrl+y, and New, Copy, Delete and Export of a scenario. So are tournaments (the fields, the entrants with
their buttons and the participant picker, the rounds with their scenario picker and extra turns, the playoff),
campaigns (the fields, the roster, the step chosen with its rows, the endings, the step scenario picker) and worlds
(the fields, the roster and the start, the maps one at a time with the world placer and its keys, the details, the
unplaced places, the roads, the groups, the people and the stories, the map picker behind each `pick` button), with
New, Copy, Delete and Export of each. The whole editor is there: `--open world:NAME[/ID]` opens a world's form at
that place, entry or NPC, and `E` in the DM view of a world in the browser opens the world in the web editor in a
new tab.
