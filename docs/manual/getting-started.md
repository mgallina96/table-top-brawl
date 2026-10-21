# Getting started

## Install

You need Python 3.14 or newer and [uv](https://docs.astral.sh/uv/). In the project folder:

```bash
uv sync
```

That installs the project, everything the fight screen and the editor need, and the commands this manual uses:
`fight` (the fight screen), `editor`, and `fights-resolve`, `fights-rating` and `fights-balance` for the command
line. Every command starts with `uv run`, which runs it with those packages. After updating the project (a `git
pull`), run `uv sync` again.

The screens draw the map with box-drawing and braille characters. If your terminal font shows boxes or question marks
instead, add `--tiles ascii` to the command (see [Maps](maps.md#tiles-and-tilesets)).

## Your first scenario

A scenario is a ready-made fight: a map, some opponents already standing on it, and slots for your fighters. Three
come with the project: **Dogs in the Alley**, **Wolves in the Park** and **Death Match**. Start the fight screen with
no sheets and it shows them:

```bash
uv run fight
```

![The scenario picker](images/scenario-picker.svg)

The list is on the left; on the right are the highlighted scenario's map (the slots lit in their side's colour) and
its briefing: the story, each side's goals, the waves of reinforcements, who is already there and the slots. Pick one
with the arrow keys and Enter. The slot screen asks you for a fighter per slot, from the sheets in `data/fighters/`
(Space opens a slot's list), and shows the one you chose; press Enter again and the fight begins.

To skip the picker, name the scenario and the fighters for its slots:

```bash
uv run fight --scenario dogs_in_the_alley data/fighters/aida_grassi.json data/fighters/zoie_ross.json
```

In Dogs in the Alley the three guard dogs are played by the AI; Aida and Zoie are yours. On your turn:

1. look at the target line at the top of the turn panel; `t` steps to the next opponent;
2. pick an action in the list with the arrow keys (the details pane says what it does and whether you can use it now);
3. press `x` to act, or `d` for a dry run that shows what would happen without playing it.

Not sure what to do? Press `i`: the AI picks a move for you and shows why, and you still press `x` to play it.
[Playing a fight](playing.md) goes through a turn in detail; `?` lists every key.

`ctrl+q` quits. The fight is saved after every turn, so you can come back to it later
([Resuming](playing.md#saving-and-resuming)).

## Your first free fight

You don't need a scenario: give the fight screen two or more sheets and it sets up a fight between them.

```bash
uv run fight data/fighters/aida_grassi.json data/fighters/pete_rammer.json
```

First comes the map picker (the maps in `data/maps/`): pick a room with Enter, or Esc for the plain arena. Then the
placement screen asks where each fighter stands; press `a` to let it place everyone. With no sides set, everyone
fights everyone.

Some variations:

```bash
uv run fight data/fighters/luz_avalos.json --creature wolf --creature wolf    # Luz against two wolves
uv run fight data/fighters/aida_grassi.json data/fighters/pete_rammer.json --map data/maps/bar.json --auto-place
uv run fight data/fighters/aida_grassi.json data/fighters/pete_rammer.json --auto "Pete Rammer"   # the AI plays Pete
```

`--creature ID` brings in a creature from `data/common/creatures/` (`uv run fights-resolve creatures` lists them),
`--map` skips the map picker, `--auto-place` skips the placement screen and `--auto NAME` lets the AI play a fighter.

## Where things are

| Folder | What is in it |
| --- | --- |
| `data/fighters/` | character sheets, one JSON file per character |
| `data/scenarios/` | scenarios |
| `data/maps/` | maps |
| `data/common/actions/` | the moves every fighter shares |
| `data/common/objects/` | weapons and other objects |
| `data/common/creatures/` | wolves, dogs, traps and other creatures |
| `data/tiles/` | how maps are drawn: the `dark`, `light` and `ascii` tilesets |
| `data/logs/` | every fight's folder: its log and narration log, statuses, settings, spawned creatures |

Next: [Playing a fight](playing.md), or [Characters](characters.md) to make your own fighters.
