## Context

`ScenarioApp` (in `fight.py`) runs before `FightApp`. It shows `ScenarioPickScreen` (no sheets given) or goes straight to `SlotScreen` (`--scenario` with fewer sheets than slots). It returns `(scenario path, sheet paths)` or None, and writes nothing.

**Today's picker:**
- a muted one-line hint;
- an `OptionList` 40 wide with `height: auto`, so the box ends after the entries;
- a `Static` preview built by `scenario_preview()`: name, map name and size, briefing, `overview_text()` of the map with presets and slot cells, then text lists of presets and slots.

**Today's slot screen:**
- a hint;
- a `VerticalScroll` of rows: a `Static` taking `1fr` and a 40-wide `Select`, so they sit at the two edges;
- a `Button` for Start, and a message line.

**The fight screen's style, to match:**
- `Header()` and `Footer()`;
- panes with `border: round` and a `border_title` (`Fighters`, `Details`, the map's name);
- `$secondary` borders that turn `$warning` on focus;
- a map pane drawn by `ui/mapview.py`, with tiles at full size when they fit and the overview otherwise.

The editor shares that look.

## Goals / Non-Goals

**Goals:**
- Both screens look like part of the same app as the fight screen: the same frame, borders, titles, footer and map drawing.
- The picker tells you what the scenario is about: map, story, objectives, waves, who's there and the slots.
- The slot screen tells you who you picked and where they'll stand.

**Non-Goals:**
- No new behaviour: the same scenarios, refusals, keys (Enter, Esc, ctrl+q, `?`) and result.
- No strength rating on the Fighter pane: it costs seconds of simulation per sheet (the editor runs it in workers). A later change can add it.
- No mouse-only controls; everything stays reachable by keys.

## Decisions

### One frame

`ScenarioApp` gets `Header()` (title `Brawl`, subtitle per screen: `pick a scenario`, `<scenario>: fill the slots`) and `Footer()` on each screen. The muted hint lines go, because the footer shows the keys. Each screen declares its keys as bindings with descriptions (`enter` "Play" / "Start", `escape` "Quit" / "Back"), so the footer and the keys screen (`?`, `HELP_GROUP`) show them. A shared CSS block for the panes (`.pane { border: round $secondary; } .pane:focus-within { border: round $warning; }`) is used by both screens.

### The picker: list, map, briefing

- **Layout:** a `Horizontal` holding the `Scenarios` pane (an `OptionList`, width 32, `height: 1fr`) and a `Vertical` on the right with the map pane (`1fr`) and the `Briefing` pane (`height: auto`, `max-height: 50%`, scrolling).
- **List entries:** two lines each: the name in bold, then the sides of the presets and the slot count, dimmed (`pack · 3 slots`). A broken file reads `<file>  unusable`, dimmed, and selecting it says why in the footer area (as today).
- **Map pane:** a read-only `MapView` (from `ui/mapview.py`) on the scenario's grid, with stub fighters for the presets (`scenario_stubs()`) and no actor. It is sized like the fight screen's map, at full size when it fits and in the overview drawing otherwise. The slots' cells and zones are lit in their side's colour with the overlay mechanism the map already uses for zones and previews. Its title is `<map name>  <w>×<h>`.
  - Alternative: keep `overview_text()` only. Rejected: it's the thumbnail the user called empty.
- **Briefing pane:** `scenario_preview()` is split. `scenario_briefing(sc)` returns a `Text` with:
  - the briefing;
  - `Goals`: each objective's `text`, with its side, in the side's colour;
  - `Waves`: one line each, the trigger in words ("round 5", "when players enter 2,14–15,22") and what arrives (counts by creature);
  - `In the scene`: each preset's name, side, and AI or player;
  - `Slots`: label, side and place.

  The pane title is `Briefing`. The old `scenario_preview()` is removed and its tests are moved to the two new functions.

### The slot screen: slots, map, fighter

- **Layout:** the `Slots` pane on the left, width about 44: a block per slot, with `Lead  players  zone 16,1–21,3` on one line and the `Select` (full pane width) under it. On the right, the same map pane (`1fr`) and the `Fighter` pane (`height: auto`).
- **Map:** the map lights the focused slot's cell or zone, and shows the presets and the sheets already chosen for other slots, at their cells where a slot has one.
- **Fighter pane:** `sheet_card(path)` shows the sheet in the focused slot:
  - name;
  - tier and style;
  - the six stats on one line;
  - HP and stamina (the derived max values, as the roster shows them);
  - initiative and speed;
  - "N own actions".

  With no sheet chosen it reads "(choose a sheet)". Sheets are loaded with `R.load()` into a copy; nothing is written.
- **Start and messages:** Enter starts once every slot is filled. Otherwise it shows "fill every slot first" in the message line above the footer. The `Button` goes. The "already in the scene" refusal is unchanged, in the same message line.

### The keys screen's underline

`KeysScreen.compose()` starts each group with `Text(name + "\n", "bold underline")` and appends the rows to it. A `Text`'s constructor style is its base style, which applies to everything appended later. The group's text is built as `Text()` plus `append(name, style="bold underline")` plus `"\n"`, so the style is a span on the heading only. A test checks that no span covering a key row has underline.

### Tests and screenshots

- **Tests:** the picker and slot tests keep testing behaviour: the pick opens the slots, broken files are refused, duplicate names are refused, quitting writes nothing, filling starts the fight. Ids change, so their queries are updated. New tests check:
  - the picker's list fills its pane;
  - the Briefing pane shows Wolves in the Park's objectives and wave;
  - the map pane's title is "City Park  40×24";
  - the Fighter pane shows Aida Grassi's stats when she's chosen.
- **Screenshots:** the `scenario-picker`, `slot-screen` and `keys` recipes are rerun.

## Risks / Trade-offs

- [A `MapView` in the picker reacts to keys and the mouse as on the fight screen] → it is created read-only: no cursor, no pick callback, and it can't take focus, so the list keeps the keys.
- [Small terminals] → the Briefing pane is capped at half the height and scrolls; the map falls back to the overview drawing; at 80×24 everything still fits, which a test checks.
- [Wave triggers in words] → the trigger types are few (`round`, `entered`, `down`); one formatter covers them, with a test per type.
