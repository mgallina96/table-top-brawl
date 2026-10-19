# The editor

```bash
uv run python editor.py
```

One app for everything a fight is made of: the common actions, creatures, fighter sheets, maps and scenarios. It
edits the files in place, checks them as you type, and shows balance figures for actions and a strength rating for
characters. It never touches a running fight's state.

![The editor on an action](images/editor-action.svg)

## The layout

- **The tree** (left): Common actions (each file, its actions by category), Creatures, Fighters (each with their own
  actions under them), Maps, Scenarios. Highlighting a node opens it in the middle.
- **The form** (middle): a row per field, grouped in sections. Hover or focus a field and the help line under the form
  says what it does. The **JSON** tab shows the same record as JSON; edit it there and apply to change several things
  at once (or the fields the form doesn't have).
- **The right panel**: the checks (errors and warnings) and, depending on what is open, balance figures, the strength
  rating, or a map's or scenario's summary.
- **New**, **Copy** and **Delete** under the tree; ctrl+s saves, ctrl+q quits (asking first when something isn't
  saved).

## Saving

ctrl+s writes every changed file, each in its own format (indentation, line endings, layout), so an untouched file is
written back byte for byte. It refuses while any changed file has an error, and lists the first ones. Only what you
changed is written: browsing writes nothing.

Saving a common actions file also copies it into the `brawl-character` skill's `references/common_actions/` (the
mirror), so the skill knows the new moves. `--mirror DIR` sends the copies elsewhere, `--no-mirror` turns it off.

## Actions

Select an action in the tree. The form has a section per part of an action (Basics, Roll, Damage and effects,
Attacker, Requirements, Objects, Submission, Compel, Interrupt, Special); the submission, compel and interrupt
sections are switched on and off as a whole, and keep their values while off. Condition lists are rows of condition,
margin and turns, with `+ add condition`. [Actions](actions.md) explains every field.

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

The right panel rates the character a moment after your last change: the **strength** level, how they do against
each reference fighter, how they win and lose, what they use most. It takes a few seconds; while it runs the panel
says "fighting the ladder...". A character with errors isn't rated; a fixed creature isn't either.

![The strength panel](images/editor-strength.svg)

Renaming a fighter warns you: a saved fight knows them by their old name.

## Maps

Select a map under Maps. The form has its name, scene tags and size, the **painter**, the **palette** and the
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
| ctrl+z, ctrl+y | undo, redo |

Pick the glyph to paint in the palette. Each legend row edits a feature: its glyph (changing it rewrites its cells),
name, tags, cost, sight (as blocks, opaque, see-through), blocks, hidden, and its tile. `+ add feature` adds one;
removing a feature that is in use asks first and turns its cells into floor. Effects and lights are edited in the JSON
tab. Width and height are 1 to 120; shrinking asks before cropping anything that isn't floor.

New (with a map or the Maps group highlighted) asks for a name, a size and whether to put walls around: the new map
has a wall border and a door in the middle of the bottom row. Copy duplicates the open map. A new map's file is written
on the first save. [Maps](maps.md) explains every field and the checks.

## Scenarios

Select a scenario under Scenarios: its name, scene tags, map and briefing, then the **placer** (the map with the
presets, slots `S1`, `S2`... and objects drawn on it, slot zones shaded) and the list of its entries. The keys of the
placer: `f` adds a fighter (a creature or a sheet), `s` a slot, `o` an object on the cursor's cell; Enter or a click
moves the selected entry there; `z` marks the selected slot's zone (Enter on two corners); `c` clears a slot's cell
and zone; Delete removes the selected entry; `v` shows the overview. A wall or a taken cell is refused with the reason.
[Scenarios](scenarios.md) walks through making one.

The right panel shows the checks and a summary: who is in it by side, each zone's free cells against its slots, the
objects, the objectives and waves. Unsaved changes to a map count: paint a wall under a preset and the scenario's
check says so at once.

## Options

```bash
uv run python editor.py --fighters my_fighters --maps my_maps --scenarios my_scenarios --tiles light
```

`--common`, `--creatures`, `--fighters`, `--maps` and `--scenarios` choose the folders (or, for the first two, a single
file); `--tiles` the tileset the painter draws with ([Maps](maps.md#tiles-and-tilesets)).
