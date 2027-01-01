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
  lighting.json     (optional: how the light looks in the browser)
  narrator.md       (optional: the style of the narrator's prose, `N`)
  common/actions/   common/objects/   common/creatures/   common/finishers/
  fighters/   maps/   scenarios/   tournaments/   campaigns/   tiles/   icons/   portraits/
```

A folder a setting doesn't need can be left out. `data/settings.json` names the default setting:
`{"default": "modern-city", "gore": true, "gore_overkill": true, "gore_most_covered": 0.35,
"gore_spare_face": 0.6, "narrator_model": "claude-sonnet-5-6"}`.

### Gore

`"gore": true` in `data/settings.json` turns on the grittier look of the browser's map
([The map](map.md#gore)): lumps thrown by a crushing blow, a blade's cast-off, smears, tracked blood, debris, a char
where someone burned to death, the trails of the bodies you drag about, and more. It is a viewer's preference for every setting: the shipped file turns it on,
and `false` (or leaving the key out, or any other value) brings back the plain look. The marks behind it are kept
whatever the flag, so a fight replays the same either way; the rules and the AI never read it.

### `gore_overkill`

`"gore_overkill": true` lets a kill far past the point of death look the part: more lumps, more blood, thrown farther,
where the gore above stops growing ([The map](map.md#gore)), and in the 3D view it takes parts off the body. A blow within the usual limits looks exactly the same with
it on or off. It is a viewer's preference like `gore`, does nothing when `gore` is off, and the shipped file turns it
on; `false`, leaving it out or any other value is off. The narrator's prose doesn't depend on either.

### `gore_most_covered` and `gore_spare_face`

How the fighters' cards are stained in the 3D view ([The map](map.md#gore)), each a number from 0 to 1:

- `"gore_most_covered": 0.35`: how much of a fighter one kind of stain (blood, burns, acid, poison) covers when they have
  taken the most of it. All the kinds together cover up to 1.4 times that. 0 is no stains on the cards.
- `"gore_spare_face": 0.6`: how much the face is spared. 0 stains it like the rest, 1 nearly keeps it clean.

These are the shipped values, and what leaving them out or any other value means. They do nothing when `gore` is off, and never
change the tactical view's labels.

### `tearing` and `shoes_slip`

How the fight shows on what the fighters wear in the 3D view ([Torn clothes](map.md#torn-clothes)), each a number from 0 to 3:

- `"tearing": 2`: how much a hit tears. 0 is never, 1 half as much, 3 half as much again. However high, nobody is undressed:
  the innermost layer never tears, and no garment loses more than two fifths of a side.
- `"shoes_slip": 1`: how easily shoes come off, by a hit or as a body is dragged about. 0 is never, 2 twice as easily.

Leaving them out, or any other value, means the numbers above. They work with `gore` on or off, and change only the picture: the fight keeps
its hits whatever they are, so a fight opened again with another number shows its clothes torn by that one.

### `map_3d`

Fights open with the map in 3D in the browser ([The map](map.md#the-3d-view-and-the-tactical-view)); `"map_3d": false`
opens them on the tactical view (the flat map). The fight screen's `v` on the map writes it, keeping the file's other keys; leaving it out, or any
value but `true` or `false`, is the 3D view.
A viewer's preference for every setting, like `gore`.

### `narrator_model`

The Claude model that writes the narrator's prose (`N`), in every setting: any model id, read at every press, so a change
needs no restart. Left out, it is `claude-sonnet-5-6`. `N` offers the others for one fight without touching the file, and the
`FIGHTS_NARRATOR_MODEL` environment variable, when set, goes before it ([Playing](playing.md#the-narrator-in-prose-n)).

### Icons

`icons/` holds the pictures the browser draws fighters as (a sheet's or creature's `icon` names one by its file name
without `.svg`; [Characters](characters.md)). Like the tiles, a setting sees its parents' icons, and one of its own
with the same name replaces theirs. The base setting ships `dragon`, `drake`, `cyclops`, `siege_mech` and `war_colossus`.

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
ones: dragon 90, siege mech 90, drake 85, cyclops 93, war colossus 94.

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

### Portraits

`portraits/` holds the pictures on the fighters' cards in the [3D view](map.md#the-3d-view-and-the-tactical-view), each
a small JSON file of coloured pixels a sheet's `portrait` names (by the file name without `.json`;
[Characters](characters.md)). A setting sees its parents' portraits, and one of its own with the same name replaces
theirs. They are made from a picture by [`fights-portrait`](command-line.md#portraits-from-a-picture), not by hand; a
file that isn't valid is reported by the lint, and its fighter is drawn as without one. One made with a T-pose too also
holds the body in `parts`, which go limp when the fighter dies or is knocked down, and any skirt
or long coat they wear. One made with a close-up too holds the `face` their card on the
[fighters' bar](fight-screen.md#the-fighters-bar) shows, and with more pictures its `looks`, what changes of it when they are hurt, spent or down
([how to make them](command-line.md#the-looks-of-a-face)). The shipped ones are Hatsumi Masane's (`hatsumi_masane`), Marie-Claire Girardot's
(`marie_claire_girardot`, in a dress) and Julia Hartman's (`julia_hartman`, in an open coat).

### `setting.json`

<!-- generated: setting-fields -->

| Field | What it does |
| --- | --- |
| `name` | The setting's name, shown on the start menu, in the editor's title and beside each saved run. The folder's name is its id (what `--setting`, `extends` and a save use); either picks it. |
| `extends` | The id of the setting whose library this one builds on: its items are this setting's too, unless this setting has an item with the same key (it replaces it) or hides it. Empty: a setting of its own. |
| `hide` | Inherited items this setting (and every setting built on it) leaves out, each `<kind>/<key>`: kinds `actions`, `objects`, `creatures`, `finishers` (key: the id, an object's name) and `fighters`, `maps`, `tiles`, `scenarios`, `tournaments`, `campaigns`, `worlds`, `portraits` (key: the file name without `.json`), `icons` (key: the name without `.svg`). |
| `currency` | The money's words, `{"one": "dollar", "many": "dollars"}`: screens say "37 dollars", the narrator "some dollars". Absent: the parent's, and coin/coins when no setting of the chain names one. |
| `finisher_chance` | The chance, in percent (0 to 100), that the prose narrator (`N`) makes a death a finisher: the action breaks the victim, then the killer ends them in a way that fits who they are. Read on every press, so a change needs no restart. Absent: the parent's, and 40 when no setting of the chain names one. |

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

### `lighting.json`

An optional file beside `setting.json`: how the light looks when a fight is played (`uv run fight`). The eye that adapts to a dark map, the darkness where no light reaches, the glow and the tint of lights, and
how an action's flames light the map. Base ships one with the values the game is tuned to; a setting built on it
names only the keys it changes, and each key it leaves out comes from its parent (the code's defaults where no
setting names it):

```json
{"eye": {"key": 0.55}, "ambient": 0.08}
```

<!-- generated: lighting-fields -->

| Key | Default | What it does |
| --- | --- | --- |
| `eye.key` | `0.6` | The mean brightness the eye adapts to show: higher, a brighter picture (above 0, below 1). |
| `eye.min` | `0.05` | The eye's narrowest opening (above 0, at most max): how far a bright scene is dimmed. |
| `eye.max` | `16` | The eye's widest opening (at most 100): how far a dark scene is brightened. |
| `eye.open_s` | `0.8` | Seconds the eye takes to open up to a darker scene (above 0, at most 10). |
| `eye.close_s` | `0.15` | Seconds the eye takes to close down at a flash (above 0, at most 10). |
| `ambient` | `0.12` | How bright a dark map is where no light reaches: 0 black, 1 not darkened (0 to 1). |
| `glow` | `0.35` | How strongly lights glow over the map, in their colour (0 to 1). |
| `tint` | `0.5` | How much a light's colour tints the cells it lights: 0 white light, 1 its full hue (0 to 1). |
| `effects.brightness` | `1` | How bright the flames are: their peak times it and their reach times its square root (a light b times brighter carries sqrt(b) times as far); 1 the shipped look, 0 no light (0 to 100). |
| `effects.color` | `#ff8a30` | The flames' light, '#rrggbb'. |
| `effects.radius` | `2.5` | Each flame cell's light radius, like a map light's N: at brightness 1 it reaches 3.5 times it (above 0, at most 20). |

<!-- end generated -->

Keys starting with `_` are notes; any other key, a value of the wrong type or out of range is an error naming the
key, and the setting won't open until it's fixed ([The checks](#the-checks) list it too). An action can light its own flames
differently with its `light` ([Actions](actions.md#area-actions)).

The file changes only the picture. Who is lit for the rules (the reach of a light, how much cover lets through, the
level under which a cell counts as dark and the attack penalties that come with it) is the game's own light model and
isn't in this file: a brighter `ambient` makes a dark map easier to see, not easier to fight in.

### `narrator.md`

An optional text file beside `setting.json`: the style the narrator writes its prose in when you press `N` in a fight
([Playing a fight](playing.md#the-narrator-in-prose-n)). Write it as you would brief a writer: the tone, the
vocabulary, how graphic the violence is, what the places feel like, and a sample passage or two to show the voice
(the narrator imitates them and never quotes them). The rules every narrator keeps (only the facts, no numbers, never
ending the fight) are the game's own and needn't be written here. Go easy on examples of how people die: a reaction
named here, or shown in a sample, turns up in every death.

The nearest file wins: a setting's own `narrator.md`, else its parent's, and so on; nothing is merged. Base ships a
neutral style (plain, physical, unsentimental), Modern City a noir one. With no file anywhere the narrator writes in
its plain default voice. The editor doesn't edit it: any text editor does.

**Finishers.** When a fighter kills another, the narrator may make the death a finisher: the action breaks
the victim, then the killer ends them in a way that fits who they are (a ghoul tears in to feed, a brawler stamps
down), and that is what kills them.
How often is `finisher_chance` in `setting.json`, a percent (40 when no setting of the chain names one): set it to
100 to see one every time. Like `narrator.md`, it is read on every passage asked, so a change needs no restart. A
death with no killer (bleeding out, burning) is never a finisher; `narrator.md` can steer what finishers feel like.

### Common finishers

Besides the ideas an action, a sheet or a creature carries (`finishers`, [Actions](actions.md#who-what-and-when)), a
setting has finishers of its own, in `common/finishers/`: any number of JSON files, any names, each with a `finishers`
list.

```json
{"finishers": [
  {"id": "last_breath", "text": "bears down until the last breath is pressed out", "chance": 10},
  {"id": "feeds_first", "text": "feeds while they can still feel it", "tags": ["ghoul"]},
  {"id": "firing_line", "text": "ends it coldly", "tags_any": ["soldier", ["male", "resistance"]], "tags_not": ["civilian"]}
]}
```

- `id` (snake_case, unique), `text` and `chance` (25 when absent) as in the other ideas.
- Who may take it goes by the killer's `tags` (a sheet's or a creature's). With none of these keys it is
  generic: anyone may. Given together, they must all hold:
  - `tags`: every one of these (AND);
  - `tags_any`: at least one of these (OR); a list inside it is a group whose tags must all be there, so
    `["soldier", ["male", "resistance"]]` is "soldier, or male and resistance";
  - `tags_not`: none of these.

Only `tags` count, not the creature type, the size or the style: to aim at all beasts, tag them.

**Exceptions.** An action, a sheet or a creature can take a common finisher its tags don't fit: name it by `id` in its
own `finishers`, beside the ideas it writes itself:

```json
"finishers": [{"id": "feeds_first"}, {"id": "last_breath", "chance": 40}, {"text": "drags them close and finishes it with a headbutt"}]
```

The tags aren't looked at, and a `chance` there replaces the finisher's own, for that action or fighter only (handy also
for one the tags do fit: it still counts once). The text stays in the common file, so editing it there changes it
everywhere. An id the setting doesn't have is left out, and the editor warns about it.

A finisher that fits joins the pool with the action's ideas and the killer's own, by its chance. Those chances are
shares: when the pool adds up to more than 80 every one is scaled down, so many generic finishers make a creature's own
rarer. Keep the generic ones low. `N` lists them all. The files are read on every passage asked, so an edit needs no restart; a mistake in one is
said when you press it. A setting's finisher replaces its parent's with the same id, and `hide` takes one out
(`finishers/last_breath`). The editor doesn't edit them: any text editor does.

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

Every run's folder goes in the saves root (`<saves>/`, see [Your saves on another machine](playing.md#your-saves-on-another-machine)), whatever its setting. A fight, tournament or campaign remembers the setting
it was started in: the start menu's Resume list shows it beside each run, and resuming opens that setting, whatever
is active. `--resume` with a `--setting` naming another setting is refused ("this run belongs to the setting base").
A run saved before settings existed belongs to the default setting, and finds its sheets and maps in their new
folders by their file names.

## Settings in the editor

The editor works in the active setting: see [The editor](editor.md#settings).

## The checks

`uv run fights-balance --lint` checks the settings, then each setting's whole library as the editor checks a file:

- errors: a `setting.json` that is malformed, an `extends` naming no setting, settings that extend each other in a
  circle, a `hide` entry that isn't `<kind>/<key>` with a known kind, a default naming no setting, a `lighting.json`
  that is malformed or whose `eye.max` falls below the `eye.min` it inherits;
- warnings: a `hide` that hides nothing inherited, or an item the setting has itself.

A sheet, scenario or tournament that needs an item its setting hides fails its own check, as for any missing item.
