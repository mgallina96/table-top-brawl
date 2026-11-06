# Settings

A setting is a library of content: common actions, objects and creatures, fighters, maps, scenarios, tournaments,
campaigns and tilesets. Every program works in one setting at a time. A setting can build on another one: it sees
everything its parent has, adds its own, replaces what it wants to change and hides what doesn't belong.

The project ships two:

- **Base** (`data/settings/base/`): the common actions, objects and creatures every setting shares, and the tilesets.
- **Modern City** (`data/settings/modern-city/`): extends Base with today's fighters, maps, scenarios, tournaments
  and campaigns. It is the default.

## A setting's folder

Each setting is a folder under `data/settings/`; the folder's name is the setting's id. It holds a `setting.json`
and any of the folders you know from the rest of this manual, laid out the same way:

```
data/settings/modern-city/
  setting.json
  common/actions/   common/objects/   common/creatures/
  fighters/   maps/   scenarios/   tournaments/   campaigns/   tiles/   icons/
```

A folder a setting doesn't need can be left out. `data/settings.json` names the default setting:
`{"default": "modern-city"}`.

### Icons

`icons/` holds the pictures the browser draws fighters as (a sheet's or creature's `icon` names one by its file name
without `.svg`; [Characters](characters.md)). Like the tiles, a setting sees its parents' icons, and one of its own
with the same name replaces theirs. The base setting ships `dragon`, `drake`, `cyclops` and `siege_mech`.

An icon is a small SVG on a 100 × 100 view box (`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">`),
made only of `path` (`d`), `circle` (`cx cy r`), `ellipse` (`cx cy rx ry`) and `rect` (`x y width height`, and `rx`)
shapes, optionally grouped in `g` elements with no attributes. Every shape has one class, which decides how it is
drawn (the file never sets a colour):

- `body`: the silhouette;
- `shade`: darker parts inside it;
- `line`: panel and bone lines, darker strokes;
- `cut`: holes (eyes, a cockpit, vents), where the cell's background shows.

A class may be followed by `dots` (`class="body dots"`): that shape is drawn in braille dots instead of blocks (the
dragon's wings, the cyclops's club, the mech's missile pod). The root may carry `data-baseline="90"`: the height, in
view box units from the top, where the icon stands (the bottom of its feet; 100 when it names none). The shipped
ones: dragon 90, siege mech 90, drake 85, cyclops 93.

Shapes are drawn in the file's order, so a `body` shape after a `cut` sits in it (the cyclops's pupil). Anything
else (another element or attribute, a `style`, a `transform`, a script, a missing or unknown class, a second class
other than `dots`, a `data-baseline` that isn't a number from 0 to 100) makes the icon invalid: the lint reports it
and nothing is drawn.

The browser draws an icon as text would: a mosaic of characters, 8 across a cell and 4 lines down it, the body in
full, shade and quadrant blocks (`█ ▓ ▒ ░ ▙`), thin parts, ragged edges and the `dots` shapes in braille dots, with
a dark rim round it. The icon covers the whole footprint and stands on the bottom row's baseline as a letter does:
what is below its `data-baseline` (a dragon's tail) hangs into the space under the line, as the tail of a `g` does.
It takes the look its fighter's label would have: their side's colour, faded as they get hurt, dimmed when they're
down, grey when dead; reversed (lit cells, dark figure) on their turn; the bleeding, burning, poisoned or held
background, the hit and crit flashes over the whole footprint; underlined along the bottom row when the computer
plays them.

To see an icon while you edit it, run `uv run fights-web --icons --creature <id>` (or `--fighter NAME`, or
`--icon PATH` for a file no sheet names yet; [The command line](command-line.md)): the page draws it on a map as a
fight does and draws it again a moment after each save, with the zoom strip (the figure at five sizes), the guides
(the cell grid and the line its baseline lands on) and a problems pane that says why a save is refused while the
last good figure stays on the map.

### `setting.json`

<!-- generated: setting-fields -->

| Field | What it does |
| --- | --- |
| `name` | The setting's name, shown on the start menu, in the editor's title and beside each saved run. The folder's name is its id (what `--setting`, `extends` and a save use); either picks it. |
| `extends` | The id of the setting whose library this one builds on: its items are this setting's too, unless this setting has an item with the same key (it replaces it) or hides it. Empty: a setting of its own. |
| `hide` | Inherited items this setting (and every setting built on it) leaves out, each `<kind>/<key>`: kinds `actions`, `objects`, `creatures` (key: the id, an object's name) and `fighters`, `maps`, `tiles`, `scenarios`, `tournaments`, `campaigns`, `worlds` (key: the file name without `.json`), `icons` (key: the name without `.svg`). |
| `currency` | The money's words, `{"one": "dollar", "many": "dollars"}`: screens say "37 dollars", the narrator "some dollars". Absent: the parent's, and coin/coins when no setting of the chain names one. |

<!-- end generated -->

Keys starting with `_` are notes, as in every other file. `currency` is two words, both needed (`{"one": "crown"}`
alone is an error naming `currency`); `base` uses coins and `modern-city` dollars.

```json
{
  "name": "Fantasy Town",
  "extends": "base",
  "hide": ["actions/pistol_shot", "creatures/siege_mech"]
}
```

## Building on another setting

- **Adding**: anything the setting has that its parent doesn't is simply there too.
- **Replacing**: a file with the same name as one of the parent's (a map, a sheet, anywhere under the kind's
  folder), or a common action, object or creature with the same id (an object: the same name), replaces the
  parent's. A replacement replaces the whole thing: copy the parent's and change what you want.
- **Hiding**: `hide` takes an inherited item out. A setting built on this one can bring it back by having its own.

Scenarios, tournaments and campaigns link to maps and sheets the usual way (`maps/<file>.json`): the link finds the
setting's own file first, then its parent's. So a map replaced in a setting is the one every scenario of that
setting plays on, and a hidden map is one no scenario of it can use.

## Choosing a setting

- `--setting NAME` on `uv run fight`, `uv run editor`, `uv run fights-resolve`, `uv run fights-rating` and
  `uv run fights-balance` (the id or the name, any case);
- else the `FIGHTS_SETTING` environment variable;
- else the default of `data/settings.json`.

```bash
uv run fight --setting base
uv run editor --setting modern-city
```

On the start menu the active setting is shown under the buttons; `s` lists the settings, each with what it extends,
and Enter makes the highlighted one active for the rest of the run (Esc goes back unchanged).

The folder options (`--maps DIR`, `--fighters DIR`, `--common DIR`, ...) still point one kind at one folder: that
folder alone, nothing inherited.

## Saves

Every run's folder stays in `data/logs/`, whatever its setting. A fight, tournament or campaign remembers the setting
it was started in: the start menu's Resume list shows it beside each run, and resuming opens that setting, whatever
is active. `--resume` with a `--setting` naming another setting is refused ("this run belongs to the setting base").
A run saved before settings existed belongs to the default setting, and finds its sheets and maps in their new
folders by their file names.

## Settings in the editor

The editor works in the active setting: see [The editor](editor.md#settings).

## The checks

`uv run fights-balance --lint` checks the settings, then each setting's whole library as the editor checks a file:

- errors: a `setting.json` that is malformed, an `extends` naming no setting, settings that extend each other in a
  circle, a `hide` entry that isn't `<kind>/<key>` with a known kind, a default naming no setting;
- warnings: a `hide` that hides nothing inherited, or an item the setting has itself.

A sheet, scenario or tournament that needs an item its setting hides fails its own check, as for any missing item.
