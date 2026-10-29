# The command line

The command line, `uv run fights-resolve`, resolves one action at a time, for narrators who run a fight themselves (or let
another program run it) and turn each outcome into prose. It rolls the dice, keeps everyone's state and prints the
outcome as JSON. It never decides when a fight ends: it raises flags, and you decide.

A sheet is given by its fighter's name (any case, quoted when it has a space) or by its file: `"Aida Grassi"`,
`"aida grassi"` and `data/fighters/<file>.json` are the same sheet, and globs such as `data/fighters/*.json` work. Maps
(`--map`) are found by name too. The examples use Aida Grassi and Zoie Ross; any sheets do.

## A fight on the command line

```bash
uv run fights-resolve range "Aida Grassi" "Zoie Ross" striking   # place them next to each other
uv run fights-resolve initiative "Aida Grassi" "Zoie Ross"       # d10 + initiative each, the turn order
uv run fights-resolve options "Aida Grassi" "Zoie Ross"          # what Aida can do now, and why not the rest
uv run fights-resolve act "Aida Grassi" jab "Zoie Ross"          # Aida's turn: a jab at Zoie
uv run fights-resolve act "Zoie Ross" grab "Aida Grassi"         # Zoie's turn
uv run fights-resolve status "Aida Grassi" "Zoie Ross"           # where everyone stands
uv run fights-resolve reset "Aida Grassi" "Zoie Ross"            # fresh again, the ground emptied
uv run fights-resolve undo                                       # take the last change back
```

Each `act` is the attacker's whole turn: their stances end and they get a stamina point back at the start, the action
is resolved, and bleeding and timers tick at the end. You call the turns in whatever order your story needs
(`initiative` gives you one).

The sheets are never written. Everyone's status (HP, stamina, conditions, cell), the grapples between them (clinches,
pins, holds) and the objects on the ground live in the fight's state, `data/logs/cli/fight.state`, and every change is also noted in `fight.commands` beside
it (what was done, the dice it rolled), which is what `undo` reads (one entry at a time; the fight screen's `turn` and
`say` entries, which keep whose turn it is and the narrator lines, are taken back like the rest, and `u` there takes a whole turn back). `--fight DIR`, before the command, uses another fight's folder:
a fight the fight screen saved in `data/logs/<date>_<time>/`, for example, so you can go on with it by hand.

```bash
uv run fights-resolve --fight data/logs/<date>_<time> status "Aida Grassi" "Zoie Ross"
```

## The grid

Fighters stand on the cells of a map (the default arena, or `--map NAME` before the command: a map's name or file). Before acting, every
fighter has to be placed:

```bash
uv run fights-resolve place "Aida Grassi" 3,4 --with "Zoie Ross"   # put Aida on 3,4
uv run fights-resolve --map "The Bar" place "Aida Grassi" 3,4 --with "Zoie Ross"   # the same on another map
uv run fights-resolve range "Aida Grassi" "Zoie Ross" apart        # or: place them to match a distance
```

On a map with [levels](maps.md#levels) a cell above the ground level takes a third number, its level: `3,2,1` is 3,2
on level 1 (`3,2` and `3,2,0` are on the ground level). Every cell option (`place`, `--to`, `--then`, `--away`,
`--land`, `spawn --at`) takes it, and every cell the outcome and `status` give above the ground level has it
(`"position": [3, 2, 1]`). Once a fight has been saved on such a map, its state remembers the map: the next commands
use it without `--map`.

```bash
uv run fights-resolve --map "Two Level Loft" place "Aida Grassi" 3,2,1   # Aida up on the mezzanine
uv run fights-resolve act "Aida Grassi" shove "Zoie Ross"                # over the edge: `fell` says where she landed
```

`act` can move first: `--to X,Y` is the free move before the action, or where a dash or a back-off goes. `--then
X,Y` is the move after the action, within what the first move left of the speed; it is refused for an action that
carries the whole move (a dash, a back-off, a drag, a tackle), and dropped after the roll when the action left the way
closed (the outcome says why in `then_blocked`).

```bash
uv run fights-resolve act "Aida Grassi" jab "Zoie Ross" --to 4,5
uv run fights-resolve act "Aida Grassi" jab "Zoie Ross" --then 4,1         # jab, then step round them
uv run fights-resolve act "Aida Grassi" back_off "Zoie Ross" --away 6,5   # where a slip-away ends
uv run fights-resolve act "Aida Grassi" throw "Zoie Ross" --land 2,4      # where a thrown defender lands
```

`options` lists the cells the actor can reach. `status --prose` says where everyone is, in words; `--actor NAME`
keeps it to those within 6 cells of that fighter:

```bash
uv run fights-resolve status "Aida Grassi" "Zoie Ross" --prose
```

> Aida Grassi is near the wall, close to Zoie Ross; Zoie Ross is in the middle of the room, close to Aida Grassi.

## The commands

| Command | Does |
| --- | --- |
| `act ATTACKER ACTION [DEFENDER]` | resolve one action as the attacker's turn, save, print the outcome |
| `options ATTACKER [DEFENDER]` | the actor's state, every action usable now, and why each other one isn't |
| `upkeep FILE` | the turn of someone who can't act (down, out cold, compelled with nothing allowed): timers and bleeding |
| `range A B apart\|striking\|clinch` | place two fighters at that distance |
| `place FILE X,Y` | put a fighter on a cell |
| `initiative FILES...` | roll initiative, print the order |
| `status FILES...` | everyone's state as the fight has it, with `range`, `pinned_by` and `hold` (`{by, progress, locked}`) read from the grapples (`--prose`: in words) |
| `reset FILES...` | forget their state in this fight, empty the ground |
| `undo` | take the last change of the fight back (`{"error": "nothing to undo"}` when there is none) |
| `objects` / `pool` | the common objects / what lies on the ground |
| `spawn NAME [-n N] [--at X,Y]` | put copies of a common object on the ground |
| `creatures` | the common creatures |
| `spawn-creature ID --out DIR [-n N]` | write new creature sheets ("Wolf 1", "Wolf 2") into a folder |

Options of `act`:

- `--with SHEET` (repeatable, a name or a file): other sheets in the scene the action may touch, such as whoever the defender is pinning.
  When an action needs someone you didn't pass, it is refused with `"more sheets needed"`.
- `--env wall,blinding`: scene tags this action may need (the map's own tags count too).
- `--object NAME` or `--object JSON`: what a pick-up takes, from the ground or new
  (`'{"name": "beer bottle", "tags": ["light", "throwable", "swingable", "breakable"]}'`).
- `--compel-target NAME`: who a compulsion that lets the compeller choose sends the defender after.
- `--seed N`: repeatable dice; `--dry-run`: print the outcome, save nothing; `--force`: skip the legality checks.

Before the command: `--fight DIR`, `--map NAME` (or a file), `--common`, `--common-objects`, `--common-creatures` (other data
folders, or single files).

An action that isn't allowed now prints `{"error": "action not allowed", "reason": ..., "action": ...}`, exits with 1
and writes nothing. So does a scene with someone not placed (`"not placed"`).

## The outcome

`act` prints one JSON record per turn. Fighters in it are named by their **id**, the stem of their sheet file
(`aida_grassi` for `aida_grassi.json`, a uuid for the editor's sheets): `actor`, `target`, the ids in `moved`,
`flanked_by`, `released`, `contests`, the `range` keys in the states and the flags. `names` maps each id to the
fighter's name (`{"aida_grassi": "Aida Grassi"}`). `events` lists, in the order they happened, what the turn did
as typed facts (`{"type": "Damaged", "who": "zoie_ross", "amount": 3, "cause": "hit", ...}`, fighters by id): the
other keys below are read off them. The other commands do the same (`range`, `options`, `initiative`,
`status`, `spawn-creature` all print ids with `names`); their arguments still take a name, a stem or a path, and
`--compel-target` and `status --actor` a name or an id. The `summary` and the `beat` still say names.
The fields a narrator needs:

- `summary`: the turn in plain words, for someone who knows nothing of the rules: no numbers, no "turn", no stats.
  "Aida Grassi: jab against Zoie Ross, but it misses." It includes the move, the hit and how bad it was in words, what
  happened to each side, and the flags in words. This is the line to turn into prose.
- `beat`: one factual sentence for debugging ("Aida Grassi tries: jab on Zoie Ross; it misses.").
- `result`: `hit`, `miss`, `crit`, `auto`, or `interrupted` when a cell stopped the fighter on the way and the action
  was never taken (no rolls, no damage); `attack_roll`, `defense_roll`, `margin`, `damage`.
- `moved`, `moved_after`: the move before the action and the one after it (`from`, `to`, `how`, `place`, `path`);
  `then_blocked`: why a move after the action was dropped; `interrupted`: `{at, feature, text, during}` when a cell's
  effect stopped a move (`during`: `move`, `action` or `then`). A move up or down a stair has `how` `stairs`.
- `fell`: someone pushed or thrown onto open air fell to the level below: `{name, from, to, levels, damage, prone,
  check, edge, level, place}` (`check` the AGI roll that kept them on their feet, or not).
- `attack_parts`, `defense_parts`: how each roll was made, as `[label, value]` pairs that add up to the total:
  `[["d10", 5], ["AGI", 5], ["dazed", -2]]`. The die first, then the stat that counted (for `STR|AGI`, the higher),
  then every other term by name (`to hit`, each condition, `knocked down xN`, `out of stamina`, `range`, `charge`,
  `flanked by NAME`, `escape penalty`, `cornered`, `guarding` / `bracing`). Terms of 0 are left out. Each
  `contests` entry of a scramble carries its own pair, and every check (`nerve_check`, `yield_check`,
  `pass_out_check`, `resist_check`, a terrain record's `check`) has `parts` beside its `roll`.
- `target_conditions`, `actor_conditions`: what each side got.
- `actor_state`, `target_state`: HP, stamina, conditions, what they hold, their cell; with `hp_band` (fresh,
  hurt, badly hurt, barely standing, down, dead) and `stamina_band` (fresh, tiring, exhausted) for narration.
  `range` lists the fighters within reach of them (`striking` or `clinch`; someone left out is apart: it is worked out
  from the cells and the grapples each time, nothing stores it), `pinned_by` who pins them down, and `pinned` is among
  their `conditions` while someone does.
- `source`: `common` or `character` (the character's own move); `description` and `narration`: how they do it.
- `flags`: things to act on, `<id>:<event>` (`names` says who; sentences like "Zoie Ross loses 2 HP to bleeding" keep
  the name):

| Flag | Means |
| --- | --- |
| `<id>:down` | at 0 HP or below: can't act, still there |
| `<id>:dead` | dead |
| `<id>:back_up` | healed back up, weakened |
| `<id>:unconscious`, `<id>:woke_up` | passed out, came to |
| `<id>:wants_to_yield`, `<id>:steadied` | lost their nerve and wants out; got it back |
| `<id>:submission_locked`, `<id>:released` | locked in a hold; pulled free of one |
| `<id>:compelled`, `<id>:shook_off` | compelled to act a certain way; shook it off |
| `<id>:fled` | got away (the command line only reports it: take them out of your scene) |
| `<id>:driven_back` | pushed back against a wall |
| `knockdown` | the defender ended up on the ground (prone) |

Ending the fight, or letting someone yield, is up to you.

## File names

Sheets, maps, scenarios, tournaments and tilesets live in files named by a random id (a uuid, such as
`9b2c4e1a-7f3d-4c8e-a1b2-3c4d5e6f7a8b.json`), so renaming one never moves its file or breaks a scenario that links to
it. Use the names on the command line. To get a copy with a readable file name, use the editor's Export (ctrl+e; see
[The editor](editor.md#file-names-and-export)).

A file you drop into `data/` yourself (a sheet the `brawl-character` skill made, say) loads under any name. To give
it a uuid name like the rest, run:

```bash
uv run fights-uuid-names --dry-run   # what would be renamed
uv run fights-uuid-names             # rename, and fix the scenarios, tournaments and saved fights that link to them
```

## Using it from Python

`src/fights/engine/resolve.py` is also a library (`load`, `why_not`, `resolve`, `cleanup`...): the fight screen and the editor are built
on it. Its interface is described for developers in [docs/dev/cli.md](../dev/cli.md).
