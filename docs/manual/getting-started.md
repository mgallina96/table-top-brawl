# Getting started

## Install

You need Python 3.14 or newer and [uv](https://docs.astral.sh/uv/). In the project folder:

```bash
uv sync
```

That installs the project, everything the fight screen and the editor need, and the commands this manual uses:
`fight` (the fight screen, in your browser), `editor`, and `fights-resolve`, `fights-rating` and `fights-balance` for the command
line. Every command starts with `uv run`, which runs it with those packages. After updating the project:

```bash
git pull
uv sync                    # the new version's commands and packages
uv run fights-uuid-names   # uuid file names for anything you added by hand, and the links to them fixed
```

`fights-uuid-names` is explained under [File names](command-line.md#file-names); `--dry-run` shows what it would do.

`fight` and `editor` open in your web browser: the command prints an address (`http://127.0.0.1:<port>/`) and opens a
tab on it; keep the command running while you play, and close it with ctrl+q in the tab (or ctrl+c in the console).
`--no-browser` only prints the address, `--port N` picks the port, and `--lan` lets another device on your network
open it ([In the browser](command-line.md#in-the-browser-serving-ports-and-tabs)). The screens draw the map with
box-drawing and braille characters in the page's own font; `--tiles ascii` draws it with plain characters (see
[Maps](maps.md#tiles-and-tilesets)).

## The start menu

Start the fight screen with nothing else and it opens the **start menu** in a browser tab:

```bash
uv run fight
```

![The start menu](images/start-menu.png)

Under the **TTBrawl** title are two buttons. **New** lists what you can start: **New fight**, **New scenario** and
**New tournament**. **Resume** lists the fights and tournaments you can go on with, newest first, each with when it
started and how far it got. In either list the pane on the right says what the highlighted entry is, Enter opens or
starts it and Esc goes back to the buttons. On the buttons, the arrow keys move between them and Enter presses one
(`n` and `r` press them too); ctrl+q quits and `?` lists the keys (a plain `q` does nothing). Whatever you start from the menu, the menu comes back
when it ends or you quit it.

Every command-line option below is a shortcut that skips the menu and goes straight in.

## Your first scenario

A scenario is a ready-made fight: a map, some opponents already standing on it, and slots for your fighters. Three
come with the project: **Dogs in the Alley**, **Wolves in the Park** and **Death Match**. Pick **New**, then **New
scenario** in the start menu and they are listed:

![The scenario picker](images/scenario-picker.png)

The list is on the left; on the right are the highlighted scenario's map (the slots lit in their side's colour) and
its briefing: the story, each side's goals, the waves of reinforcements, who is already there and the slots. Pick one
with the arrow keys and Enter. The slot screen asks you for a fighter per slot, from the sheets in `data/settings/modern-city/fighters/`
(Space opens a slot's list), and shows the one you chose; press Enter again and the fight begins.

To skip the picker, name the scenario and the fighters for its slots (by their names, any case; quote a name with a
space):

```bash
uv run fight --scenario "Dogs in the Alley" "Aida Grassi" "Zoie Ross"
```

In Dogs in the Alley the three guard dogs are played by the AI; Aida and Zoie are yours. On your turn:

1. look at the target line at the top of the turn panel; `t` steps to the next opponent;
2. pick an action in the list with the arrow keys (the details pane says what it does and whether you can use it now);
3. press `x` to act, or `X` for a dry run that shows what would happen without playing it.

Not sure what to do? Press `i`: the AI picks a move for you and shows why, and you still press `x` to play it.
[Playing a fight](playing.md) goes through a turn in detail; `?` lists every key.

`ctrl+q` quits the fight, back to the start menu. The fight is saved after every turn, so you can come back to it
later: it is at the top of the menu's list ([Resuming](playing.md#saving-and-resuming)).

## Your first free fight

You don't need a scenario: **New**, then **New fight** in the start menu lists the sheets in `data/settings/modern-city/fighters/` and the common
creatures. Tick two or more fighters with Space, add creatures with `+` (and `-`), and press Enter. Or give the sheets
on the command line:

```bash
uv run fight "Aida Grassi" "Pete Rammer"
```

First comes the map picker (the maps in `data/settings/modern-city/maps/`): pick a room with Enter, or Esc for the plain arena. Then the
placement screen asks where each fighter stands; press `a` to let it place everyone. With no sides set, everyone
fights everyone.

Some variations:

```bash
uv run fight "Luz Avalos" --creature wolf --creature wolf    # Luz against two wolves
uv run fight "Aida Grassi" "Pete Rammer" --map "The Bar" --auto-place
uv run fight "Aida Grassi" "Pete Rammer" --auto "Pete Rammer"   # the AI plays Pete
```

A sheet's file works as well as its name. `--creature ID` brings in a creature from `data/settings/base/common/creatures/` (`uv run fights-resolve creatures` lists them),
`--map NAME` (a map's name or file) skips the map picker, `--auto-place` skips the placement screen and `--auto NAME` lets the AI play a fighter.

## Where things are

Content lives in settings (see [Settings](settings.md)): `base` holds what every setting shares, `modern-city` builds
on it with the city's fighters, maps and scenarios, and is the one the programs open unless you say otherwise
(`--setting NAME`).

| Folder | What is in it |
| --- | --- |
| `data/settings/modern-city/fighters/` | character sheets, one JSON file per character |
| `data/settings/modern-city/scenarios/` | scenarios |
| `data/settings/modern-city/maps/` | maps |
| `data/settings/base/common/actions/` | the moves every fighter shares |
| `data/settings/base/common/objects/` | weapons and other objects |
| `data/settings/base/common/creatures/` | wolves, dogs, traps and other creatures |
| `data/settings/base/tiles/` | how maps are drawn: the `dark` and `ascii` tilesets |
| `<saves>/` | the saves root, outside the checkout (`fights-saves where` prints it): every fight's folder, its log and narration log, statuses, settings, spawned creatures; tournaments, campaigns, chronicles |
| `data/exports/` | readable copies the editor's Export writes |

The sheets, scenarios, maps, tournaments and tilesets are named by a random id (`9b2c4e1a-....json`), not by what they
are: a name can change without breaking what links to it. Use their names on the command line, the editor's Export
for a copy with a readable file name, and `uv run fights-uuid-names` to rename a file you added by hand
([File names](command-line.md#file-names)).

Next: [Playing a fight](playing.md), or [Characters](characters.md) to make your own fighters.
