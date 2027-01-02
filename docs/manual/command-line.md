# The command line

The command line, `uv run fights-resolve`, resolves one action at a time, for narrators who run a fight themselves (or let
another program run it) and turn each outcome into prose. It rolls the dice, keeps everyone's state and prints the
outcome as JSON. It never decides when a fight ends: it raises flags, and you decide.

A sheet is given by its fighter's name (any case, quoted when it has a space) or by its file: `"Aida Grassi"`,
`"aida grassi"` and `data/settings/modern-city/fighters/<file>.json` are the same sheet, and globs such as `data/settings/modern-city/fighters/*.json` work. Maps
(`--map`) are found by name too. The examples use Aida Grassi and Zoie Ross; any sheets do.

Every program works in one setting ([Settings](settings.md)): `--setting NAME` on `fight`, `editor`, `fights-resolve`,
`fights-rating`, `fights-balance`, `fights-world` and `fights-web` (the id or the name, any case), else the `FIGHTS_SETTING` environment variable,
else the default in `data/settings.json`. Names are looked up in that setting's library, its parent's included.

```bash
uv run fights-resolve --setting base creatures
FIGHTS_SETTING=base uv run fight --creature wolf --creature wolf
uv run fights-balance --lint          # the settings and every setting's library: errors and warnings
```

Three more environment variables tune the AI of the fight screen (they change its speed, never its picks):

- `FIGHTS_AI_JOBS`: how many worker processes play out the AI's moves in a big fight (more than six fighters near
  the one whose turn it is), side by side. The default is one less than your computer's cores, at most 4; `1` (or
  `0`) keeps all the thinking in the fight screen's own process. The workers start when a big fight opens.
- `FIGHTS_AI_PROCESS`: `0` (or `false`, `off`) makes the fight screen think in its own process. By default the AI's
  picks are computed in a process of their own (which holds the `FIGHTS_AI_JOBS` workers), so the screen stays quick
  to answer your keys while the AI thinks in a crowded fight.
- `FIGHTS_AI_CHECK_CACHE`: `1` makes the AI check every value it takes from its memory of the fight against a fresh
  one, and stop with an error naming the fighter when they differ. A debugging switch: it makes the AI slower.

```bash
FIGHTS_AI_JOBS=1 uv run fight --resume <saves>/<folder>   # the AI's playouts in one process
FIGHTS_AI_PROCESS=0 FIGHTS_AI_JOBS=1 uv run fight --resume <saves>/<folder>   # all the thinking in the screen's
```

The narrator in prose (`N` on the fight screen) reads `FIGHTS_ANTHROPIC_API_KEY` or `FIGHTS_ANTHROPIC_PROFILE`, the
game's own credential, else the key in the key file: `FIGHTS_ANTHROPIC_KEY_FILE` names it, by default
`anthropic-api-key` in the user data folder (`%APPDATA%\fights\` on Windows, beside the saves' default); and `FIGHTS_NARRATOR_MODEL`, a model instead of the one `data/settings.json` names: see [Playing](playing.md#the-narrator-in-prose-n).

Where the fights are saved: `FIGHTS_SAVES`, the saves root (the default of every `--logs` and of `fights-resolve`'s
`--fight`, `<saves>/cli`). Without it, `%APPDATA%\fights\saves` on Windows, the user data folder elsewhere; with
`FIGHTS_DATA` set and no `FIGHTS_SAVES`, `logs/` in that data folder. `<saves>/` in the examples is that folder.

```bash
FIGHTS_SAVES=D:/saves uv run fight            # this run's saves in D:/saves
```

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
pins, holds) and the objects on the ground live in the fight's state, `<saves>/cli/fight.state`, and every change is also noted in `fight.commands` beside
it (what was done, the dice it rolled), which is what `undo` reads (one entry at a time; the fight screen's `turn` and
`say` entries, which keep whose turn it is and the narrator lines, are taken back like the rest, and `u` there takes a whole turn back). `--fight DIR`, before the command, uses another fight's folder:
a fight the fight screen saved in `<saves>/<date>_<time>/`, for example, so you can go on with it by hand.

```bash
uv run fights-resolve --fight <saves>/<date>_<time> status "Aida Grassi" "Zoie Ross"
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

An area action ([Actions](actions.md#area-actions)) takes `--aim X,Y` (`X,Y,LEVEL` above the ground level): the
burst's centre, or the cell a line or a cone points at; an `around` takes none, and `--aim` with an action that isn't
an area is refused ("jab takes no aim"). The area catches whoever is in the scene the command is given, so name
everyone it may catch with `--with` (or as the defender). The outcome's `area` lists everyone caught with their
result, margin, damage and the conditions they got:

```bash
uv run fights-resolve act "Aida Grassi" lob_firebomb --aim 5,5 --with "Zoie Ross" --with "Marco Bianchi"
uv run fights-resolve act "Aida Grassi" sweep --with "Zoie Ross"
```

An action of several hits that may spread them ([Actions](actions.md#several-hits)) takes `--targets A,B,...`: each
hit's target in order, by name or id, each in the scene (the defender, or `--with`); the hits left out go to the
first. A spread area takes `--aims X,Y;X,Y;...`, each shell's cell (the ones left out fall on the first; `--aim` may
be left out then). The outcome's `events` have a `HitBegins` before each hit, and a `HitLost` for one that found
nobody:

```bash
uv run fights-resolve act "Aida Grassi" flurry "Zoie Ross" --targets "Zoie Ross,Marco Bianchi" --with "Marco Bianchi"
uv run fights-resolve act "Mortar 1" barrage --aims "10,4;14,4" --with "Zoie Ross" --with "Marco Bianchi"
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
| `status FILES...` | everyone's state as the fight has it, with `range`, `pinned_by` and `hold` (`{by, progress, locked}`) read from the grapples, and `pack` (the items) with its `load` ("3/10") (`--prose`: in words) |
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
- `--item N` or `--item NAME`: the pack item a draw, a use from the pack or `wear` takes: its index in the actor's
  pack, or the first one of that name (any case); for `take_off`, the worn piece (its index among what they wear). A
  name not there stops with what is.
- `--compel-target NAME`: who a compulsion that lets the compeller choose sends the defender after.
- `--spot WORDS`: where on the body the blow is aimed (`--spot "the jaw"`), for an action with `hit_spot`: the summary
  says it, and the [clothes](map.md#torn-clothes) are torn there; no rule changes.
- `--targets A,B,...`: each hit's target of an action of several hits that spreads them (names or ids, in the
  scene); the ones left out go to the first. `--aims X,Y;X,Y;...`: each shell's cell of a spread area.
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

### Event types

`events` is the turn's record, one entry per fact, each with a `type` and its fields (fighters by id, cells as `[x, y]`). Every event the program can write:

<!-- generated: event-types -->

### `AreaStruck`

An area action came down: its shape, where it came from, its cells and whom it caught, in catch order.

Fields: `actor` (fighter id), `shape` (text), `origin` (cell), `cells` (list of cell), `caught` (list of fighter id), `aim` (cell, or none), `landed` (cell, or none), `precision` (object, or none).

### `Attacked`

The attack against the defence, with what counted in them (only a rolled action has one).

Fields: `actor` (fighter id), `target` (fighter id), `attack` (roll total), `defense` (roll total), `margin` (number), `result` (text), `flanked_by` (fighter id, or none), `high_ground` (text, or none), `high_ground_level` (text, or none), `on_stairs` (text, or none), `dark` (yes / no), `range_mod` (number, or none), `escape_penalty` (number, or none), `cover` (object, or none).

### `BackUp`

`who` was healed over 0 HP: up again, weakened.

Fields: `who` (fighter id).

### `CaughtBreath`

`who` gained `stamina`; `exposed` when someone was near enough to drop their guard for it.

Fields: `who` (fighter id), `stamina` (number), `exposed` (yes / no).

### `Charged`

A straight run of two cells or more ended next to the defender.

Fields: `who` (fighter id), `target` (fighter id).

### `Checked`

A check of `who`.

Fields: `who` (fighter id), `check` (text), `roll` (roll total), `needed` (number), `passed` (yes / no).

### `Compelled`

`who` must use `what` (against `target`) for `turns` of their turns, as `by` made them.

Fields: `who` (fighter id), `by` (fighter id, or none), `what` (text), `target` (fighter id, or none), `turns` (number).

### `CompulsionEnded`

`who`'s compulsion ran out.

Fields: `who` (fighter id).

### `ConditionApplied`

`who` got `condition` for `turns` (None: until removed) from the action, a cell, a hold or waking up.

Fields: `who` (fighter id), `condition` (text), `turns` (number, or none), `cause` (text), `by` (fighter id, or none).

### `ConditionRemoved`

`who` lost `condition` (cause "cancel": `wet` and `burning` undo each other).

Fields: `who` (fighter id), `condition` (text), `cause` (text).

### `Contested`

One contest of a self action against someone holding the actor down (scramble up).

Fields: `actor` (fighter id), `vs` (fighter id), `attack` (roll total), `defense` (roll total), `margin` (number).

### `Cushioned`

Soft ground (`feature`) took the sting out of the blow for `who`.

Fields: `who` (fighter id), `feature` (text).

### `DamageResisted`

`who` was spared `prevented` of a hit's `damage_type`: an immunity or a halving, a worn `item`'s if not None.

Fields: `who` (fighter id), `damage_type` (text), `prevented` (number), `immune` (yes / no), `item` (text, or none).

### `Damaged`

`who` lost `amount` HP, from a `cause` (hit, bleeding, burning, poisoned, hold, terrain, fall, use, kill).

Fields: `who` (fighter id), `amount` (number), `cause` (text), `max_hp` (number), `parts` (list of list of text).

### `Died`

`who` is dead.

Fields: `who` (fighter id).

### `Disarmed`

`who` was disarmed of `item` by `by`.

Fields: `who` (fighter id), `by` (fighter id), `item` (text).

### `Down`

`who` went down (0 HP or less).

Fields: `who` (fighter id).

### `Dragged`

`by` dragged `who` along; the dragger ended on `to` (`place` in words).

Fields: `who` (fighter id), `by` (fighter id), `to` (cell), `place` (object).

### `Dropped`

`who` dropped `item` (down, out cold, prone, dead).

Fields: `who` (fighter id), `item` (text).

### `Fell`

`who` went over open air from `frm` and landed on `to`, `levels` down, taking `damage` (the AGI `check`).

Fields: `who` (fighter id), `from` (cell), `to` (cell), `levels` (number), `damage` (number), `prone` (yes / no), `check` (object), `edge` (text), `level` (text), `place` (object), `onto` (text, or none), `cushioned` (text, or none).

### `Fled`

`who` got away and left the fight, by `path` (the cells to the exit).

Fields: `who` (fighter id), `path` (list of cell).

### `Flew`

What `by` let fly, over these cells (a throw or a shot).

Fields: `by` (fighter id), `cells` (list of cell).

### `Healed`

`who` recovered `amount` HP.

Fields: `who` (fighter id), `amount` (number).

### `HitBegins`

One hit of an action of several hits begins: the events up to the next one (or the end) are this hit's.

Fields: `actor` (fighter id), `target` (fighter id, or none), `aim` (cell, or none), `hit` (number), `of` (number).

### `HitLost`

A hit after the first found nobody to strike, and rolled nothing.

Fields: `actor` (fighter id), `target` (fighter id, or none), `hit` (number), `reason` (text).

### `HoldSqueezed`

At the end of `who`'s turn the `hold` they are locked in takes its toll.

Fields: `who` (fighter id), `by` (fighter id, or none), `hold` (text).

### `Interrupted`

A cell on the way left `who` unable to go on: where, which feature, what it did, in which part of the turn.

Fields: `who` (fighter id), `at` (cell), `feature` (text), `text` (text), `during` (text).

### `ItemDrawn`

`who` took `item` out of their pack into the hand, putting `stowed` away in the same step (None: hands empty).

Fields: `who` (fighter id), `item` (text), `stowed` (text, or none).

### `ItemStowed`

`who` put `item` into their pack, from the hand or (a stash) from the ground: `source` "hand" or "ground".

Fields: `who` (fighter id), `item` (text), `source` (text), `count` (number), `money` (yes / no).

### `ItemTakenOff`

`who` took off `item`, a worn piece, into their pack.

Fields: `who` (fighter id), `item` (text).

### `ItemUsed`

`by` used the consumable `item` on `on` (themselves or someone else), `left` uses remaining (0: it is gone).

Fields: `by` (fighter id), `on` (fighter id), `item` (text), `left` (number), `stamina` (number).

### `ItemWorn`

`who` put on `item`, a piece of equipment from their pack.

Fields: `who` (fighter id), `item` (text).

### `Jump`

`actor` jumped from `origin` at `aim` (`length` cells) and came down on `landed`.

Fields: `actor` (fighter id), `origin` (cell), `aim` (cell), `landed` (cell), `length` (number), `short` (number), `scattered` (yes / no), `fell` (yes / no), `distance` (object, or none), `precision` (object, or none), `drop` (yes / no).

### `KeptDown`

`who` stays down: every opponent of `by` that beat their contest.

Fields: `who` (fighter id), `by` (list of fighter id).

### `Knockdown`

The hit put `who` on the ground (prone).

Fields: `who` (fighter id).

### `Landed`

`who` was thrown from `frm` and landed on `to` (`place` in words).

Fields: `who` (fighter id), `from` (cell), `to` (cell), `place` (object).

### `LastAct`

`who` died and its death action `action` fires by itself (death-actions): the area's own events follow.

Fields: `who` (fighter id), `action` (text), `name` (text, or none).

### `LockHeld`

The lock of `container` held against `who` (a lock_check missed): they can't open that lock.

Fields: `who` (fighter id), `container` (text).

### `Locked`

`who` is locked in the `hold` of `by`.

Fields: `who` (fighter id), `by` (fighter id), `hold` (text).

### `Looted`

`who` took `item` from `container` into their pack: `count` of a stack, `money` whether it is money.

Fields: `who` (fighter id), `container` (text), `item` (text), `count` (number), `money` (yes / no).

### `Mended`

`by` tended `who`'s wounds: `wounds` knockdowns taken off, `left` still carried (0: no longer wounded).

Fields: `by` (fighter id), `who` (fighter id), `wounds` (number), `left` (number).

### `Moved`

The actor's move, `phase` "before" or "after" the action: where from and to, and how it reads.

Fields: `who` (fighter id), `phase` (text), `from` (cell), `to` (cell), `path` (list of cell), `how` (text, or none), `place` (object, or none), `toward` (fighter id, or none), `away` (fighter id, or none), `feature` (text, or none), `ally` (fighter id, or none), `object` (text, or none), `dragging` (fighter id, or none), `up` (yes / no, or none), `level` (text, or none).

### `Note`

A line for whoever runs the fight, not the story: a `warning` or the reason a `forced` action was allowed.

Fields: `kind` (text), `text` (text).

### `NowhereToGo`

A slip-away with no cell to slip to.

Fields: `who` (fighter id).

### `ObjectBroke`

The object `by` hit with broke.

Fields: `by` (fighter id), `item` (text).

### `ObjectThrown`

`by` threw the object they held, to the cell `to` (hit or miss).

Fields: `by` (fighter id), `item` (text), `to` (cell, or none).

### `PackDropped`

`who` died and everything in their pack, then what they wore, `items` by name, fell on their cell.

Fields: `who` (fighter id), `items` (list of text).

### `PassedOut`

`who` is out cold for `turns` of their turns.

Fields: `who` (fighter id), `turns` (number).

### `PickedUp`

`who` picked `item` up from the ground into the hand.

Fields: `who` (fighter id), `item` (text), `count` (number), `money` (yes / no).

### `Pushed`

`who` was pushed `cells` cells by `by` (`blocked` cells of the push short), against the feature `against`.

Fields: `who` (fighter id), `by` (fighter id), `cells` (number), `blocked` (number), `from` (cell, or none), `to` (cell, or none), `against` (text, or none).

### `PutIn`

`who` put `item`, what they held, into `container`: `count` of a stack, `money` whether it is money.

Fields: `who` (fighter id), `container` (text), `item` (text), `count` (number), `money` (yes / no).

### `Released`

`who` was held by `by` and is pulled free.

Fields: `who` (fighter id), `by` (fighter id).

### `Resisted`

`condition` was kept off `who`: an immunity (`item` the worn piece, None for their own), or a check passed.

Fields: `who` (fighter id), `condition` (text), `item` (text, or none), `check` (text, or none).

### `ShookOff`

`who` shook off a compulsion: a `resist` check passed, or `damage` snapped them out of it.

Fields: `who` (fighter id), `cause` (text).

### `Skipped`

A turn with no action: `why` (is down, is out cold, can't bring themselves to ..., does nothing).

Fields: `who` (fighter id), `why` (text).

### `Slid`

`who` skidded on across these cells of sliding ground (`on`).

Fields: `who` (fighter id), `cells` (list of cell), `on` (text).

### `SpillDried`

Spills dried at the end of a turn (spills): the `cells` of `kind` that `by` laid, gone together.

Fields: `by` (fighter id), `kind` (text), `cells` (list of cell).

### `SpillLaid`

A `spill` step coated the floor (spills): `kind` on `cells` by `by`, for `turns` of their turns.

Fields: `by` (fighter id), `kind` (text), `cells` (list of cell), `turns` (number).

### `Split`

`who` went down or died and splits (creature-split): `pieces`, one template id per piece, in placement order.

Fields: `who` (fighter id), `pieces` (list of text), `names` (list of text), `text` (text, or none).

### `StanceAbsorbed`

The defender's stance (guarding, bracing) took part of the blow, and is spent.

Fields: `who` (fighter id), `stance` (text).

### `Steadied`

`who` calmed down (a passed `resist` check, or the `timer` ran out) and stays in the fight.

Fields: `who` (fighter id), `cause` (text).

### `SubmissionProgress`

One more step of a submission by `by` on `who`.

Fields: `who` (fighter id), `by` (fighter id), `progress` (number).

### `TerrainEffect`

A cell effect on `who`: what it did (`conditions`, `damage`), its `check`, when and in which part of the turn.

Fields: `who` (fighter id), `feature` (text), `at` (cell, or none), `when` (text), `during` (text, or none), `check` (object, or none), `conditions` (list of text), `damage` (number), `severity` (text, or none), `text` (text, or none), `sprung` (yes / no), `avoid_text` (text, or none), `cushioned` (yes / no), `push` (text, or none), `pushed` (number), `push_blocked` (number), `fell` (yes / no).

### `ThenBlocked`

The move after the action could not be made.

Fields: `who` (fighter id), `reason` (text).

### `TraitFired`

`who`'s trait `trait` reacted to `subject` (traits): `on` is "died" or "down", `condition` what it gave them.

Fields: `who` (fighter id), `trait` (text), `subject` (fighter id), `on` (text), `condition` (text), `text` (text, or none).

### `Unlocked`

`who` got the lock of `container` open (a lock_check met): it stays open for good.

Fields: `who` (fighter id), `container` (text).

### `WantsToYield`

`who` lost their nerve and wants out.

Fields: `who` (fighter id).

### `WokeUp`

`who` came to, groggy.

Fields: `who` (fighter id).

<!-- end generated -->

## Ratings

`fights-rating` measures sheets, parties and scenarios with fights the AI plays on every side
([Characters](characters.md#how-strong-are-they), [Scenarios](scenarios.md#how-hard-is-it)).

```bash
uv run fights-rating "Pete Rammer" --creature wolf --level 5 -n 30 -j 4 --report
uv run fights-rating "Aida Grassi" --roster data/settings/modern-city/fighters --match-tags --map Alley --env blinding
uv run fights-rating --creature wolf --pack
uv run fights-rating --party "Aida Grassi" --party creature:wolf
uv run fights-rating --party "Aida Grassi" --party "Zoie Ross" --scenario "Dogs in the Alley" --side players --quick
uv run fights-rating --scenario "Wolves in the Park" --size 2
uv run fights-rating --party-status <saves>/my_campaign --scenario "Dogs in the Alley"
```

| Option | Does |
| --- | --- |
| `FILES` | sheets to rate: files or fighters' names |
| `--creature ID` | rate a common creature (repeatable) |
| `--level N` | rate a reference fighter with every stat at N (repeatable) |
| `-n N` | duels per rung (60); the runs of a difficulty (48), the duels against each roster member (20), the skirmishes or runs per rung of a party's (40) or scenario's (16) level |
| `-j N`, `--jobs N` | fights played at once, in worker processes (the CPU count; the same result for any) |
| `--report` | one line per sheet: its tier and stat sum next to the level |
| `--roster DIR` | under each sheet: how many of DIR's sheets it beats |
| `--match-tags` | the level against reference fighters with the tags its moves ask for, next to the plain one |
| `--pack` | each creature's pack figure: how many make one level-5 person |
| `--party NAME` | a party member (repeatable): a sheet's name or file, or `creature:ID`; alone, the party's level |
| `--party-status DIR` | the party as it is: a campaign folder's living party with its carried statuses |
| `--scenario NAME` | with a party, its difficulty for them; alone, its level |
| `--side SIDE` | the scenario's party side (default: the side of its first slot) |
| `--size N` | the party size a scenario's level is for (default: the party side's slots) |
| `--quick` | compare the party's level with the scenario's, without playing it |
| `--map NAME` | duels and skirmishes on this map (default the arena) |
| `--env TAGS` | scene tags for every fight, comma separated |

## Campaigns from the command line

The fight screen plays campaigns ([Campaigns](campaigns.md)), not `fights-resolve`: `--campaign NAME` starts one (its
party screen, then its campaign screen), `--campaigns DIR` says where to find them, and `--resume` on a campaign's
folder goes on with it.

```bash
uv run fight --campaign "Night Shift" --campaigns data/settings/modern-city/campaigns
uv run fight --resume <saves>/2026-11-01_201500_campaign
```

## Worlds from the command line

The fight screen plays worlds too ([Worlds](worlds.md)): `--world NAME|PATH` starts a chronicle (the party screen,
then the world screen), `--worlds DIR` says where to find worlds, and `--resume` on a chronicle's folder goes on with
it, in the setting it was started in.

```bash
uv run fight --world "Harbor County" --auto "Aida Grassi"
uv run fight --resume <saves>/2026-11-02_201500_chronicle
uv run fight --dm <saves>/2026-11-02_201500_chronicle
```

`--dm` on a chronicle's folder opens it as its DM: the world screen's DM view, locked on, with the DM menu, the
overlays and the editor, and none of the players' keys ([Running a world as its DM](dm.md)).

## The DM's command line

`uv run fights-world <chronicle folder> COMMAND` changes a chronicle as its DM, one line of the chronicle per command:
`status`, `list`, `flag`, `give`, `take`, `hp`, `wounds`, `put`, `npc`, `reveal`, `hide`, `spawn`, `result`,
`forget`, `say`, `arc`, `roam-spawn`, `roam-move`, `roam-remove` and `undo`; every change takes `--hidden` and
`--note TEXT`, and `--json` prints what was written. The full list is in [Running a world as its
DM](dm.md#fights-world).

```bash
uv run fights-world <saves>/2026-11-02_201500_chronicle status
uv run fights-world <saves>/2026-11-02_201500_chronicle hp "Aida Grassi" -5 --note "the fall"
uv run fights-world <saves>/2026-11-02_201500_chronicle flag cellar_key --hidden
```

## In the browser: serving, ports and tabs

`fight` and `editor` run in your browser: the command starts a small server on this machine, prints its address and
opens a tab on it. The screens are web pages (the same panes with their titles and panel keys, the same words, colours
and font as before), answered with the keys and the mouse too (a click picks an option, presses a button or a map's
cell, the wheel and the scrollbars scroll a list or a log, hovering shows a tooltip). A text field is the browser's own: type, select,
paste and undo in it as in any page; text in a log or a note can be selected and copied.

- `--port N` serves on that port (default: a free one); the address is printed, and the browser opens on it unless
  `--no-browser` is given.
- `--lan` lets other devices on your network open it: the printed address carries a token, and a page without it is
  refused. Without `--lan` only this machine can open it.
- The command ends when its program does (ctrl+q, after a question when something is unsaved), with that program's
  status; ctrl+c in the console stops it at once (status 130). A closed tab ends nothing by itself: reloading the
  page, or opening the address again within the hour, finds the screen where it was.
- A setup error (an unknown sheet, map or file, an `--auto` name that isn't in the fight) is printed before anything
  is served, and the command ends.
- Keys the browser keeps for itself (a new window or tab, closing one) never reach the page: a key bound to one of
  them has a second key, listed in the [key reference](keys.md) (the editor's New: `ctrl+n` or `alt+n`). The page
  stops the browser's own action for the keys it uses (`f5` doesn't reload it).

```bash
uv run fight
uv run fight --port 8766 --no-browser
uv run fight --lan --logs D:/shared-saves
uv run fight "Aida Grassi" "Zoie Ross" --map "Night Alley" --auto-place --seed 3
uv run fight --world Ashford
uv run fight --resume <saves>/2026-11-02_201500_chronicle
uv run fight --lan --dm <saves>/2026-11-02_201500_chronicle
```

### The fight screen and the start menu

`uv run fight` with nothing to play opens the start menu: the home, the New and Resume lists, the setting picker, the
Load box and the keys screen (`?`). Whatever it starts plays in the same tab (the fighter picker, the map picker and
placement, the scenario picker and its slots, a fight; the bracket and its matches; the party picker and the campaign
screen; the party picker, the world screen, its places and their fights); quitting what it started (ctrl+q, Esc on the
party picker) brings the menu back, its Resume list read again. Each tab has a menu (and its fights) of its own.

- **Given something to play**, `fight` plays it instead of opening the menu: the sheets and `--creature`s given,
  `--resume` of a fight's, a tournament's, a campaign's or a chronicle's folder, `--scenario` (its slot screen first
  for the slots the sheets given don't fill), `--tournament`, `--campaign` or `--world`, with the other options
  (`--map`, `--place`, `--zone`, `--auto-place`, `--seed`, `--auto`, `--delay`, `--motion`, `--motion-speed`,
  `--callouts`, `--env`, `--tiles`, `--no-log`). Each new tab of a fight starts a fight of its own (a new fight
  folder); ctrl+q ends it.
- **A chronicle at the table.** The save keys (`F5`, `F9`, `ctrl+s`, `ctrl+l`) work in the tab, the browser's own
  action for them prevented. Each tab of a resumed chronicle plays that chronicle: tabs and devices on one server, and
  several servers, sit at one table, each move on the others' screens within a second
  ([The DM app](dm.md#the-dm-app-a-second-seat)).
- **The DM app.** `fight --dm DIR` serves the DM app of the chronicle in `DIR` on a server of its own (its own port,
  and its own token with `--lan`, so the players' address never opens it): every tab on it is the DM app
  ("Brawl · DM"). Its heartbeat is kept while a tab is connected; a closed tab frees the players' `D` a minute later,
  and stopping the server (ctrl+c) removes it.

### The editor

`uv run editor` opens the editor in a tab: the tree, tools, Form and JSON tabs, help line, checks and figures.
Actions, fighters, creatures and objects (Export of a fighter too), maps (the painter, the glyphs, the legend, the
layers and levels), tilesets (their tiles, rules and colours), scenarios (the placer, the entries, the briefing, the
difficulty), tournaments, campaigns and worlds (the world placer, the roads, the groups, the people, the stories, the
map picker) are edited there, with New, Copy, Delete and Export of each, and the tree's folder tools (Folder, Rename,
Move, marking with `m`) work on every kind. It takes the editor's own folder options, `--open world:NAME[/ID]` (the
world's form at that place, entry or NPC), `--port`, `--lan` and `--no-browser`. Each tab edits on its own until
ctrl+s writes.

```bash
uv run editor
uv run editor --port 8767 --no-browser
uv run editor --open world:Ashford/anchor
```

## The replay viewer in the browser

`uv run fights-web --replay <fight folder>` shows a fight in the browser as the fight screen shows it, one entry of
its log at a time: the fighters' bar, the map, the log of the narrator's lines, the header saying which entry is shown. It
only reads the folder, never writes it. Nothing can be played in it yet, but its map answers the keys and the mouse.

- `←` / `→` step one entry back and forward, `home` goes to the opening and `end` to the last entry. A fight opens at
  its last entry; reloading the page keeps the entry you were on. `→` onto a played turn plays its animation on the
  map, then shows its callouts for a moment (a key or a click ends both at once); `←` never animates.
- `m` (or a click on the map) puts the keys on the map: the arrows (or `h` `j` `k` `l`)
  move the cursor over the cells the fighter whose turn it is can reach, and the line under the map says the cell
  and what is there; `H` `J` `K` `L` (or shift+arrows) and PgUp / PgDn move the window; `c` centres it again, `[` / `]` go to the previous / next fighter, `<` / `>` change level on a
  map with levels, and `z` (or `0`) shows the whole map (again: as it was); ctrl+plus and ctrl+minus zoom it, the middle button
  drags it. Enter changes nothing: the viewer never writes. Esc gives the keys back to stepping; `home` and
  `end` step either way.
- Hovering a cell of the map says what it is in a tooltip (its terrain and what it does, who stands there, what lies
  on the ground), with the fight screen's words.
- `--port N` serves on that port (default: a free one); the address is printed, and the browser opens on it unless
  `--no-browser` is given.
- `--lan` lets other devices on your network open it: the printed address carries a token, and a page without it is
  refused. Without `--lan` only this machine can open it.
- `--setting NAME` as for the other programs (a fight folder opens in the setting it was played in).

```bash
uv run fights-web --replay <saves>/2026-11-02_201500
uv run fights-web --replay <saves>/2026-11-02_201500 --port 8765 --no-browser
uv run fights-web --replay <saves>/2026-11-02_201500 --lan
```

## The icon preview in the browser

`uv run fights-web --icons` shows one fighter's icon in the browser exactly as a fight draws it (on a map, in their
side's colour, with every look a label can have), and draws it again the moment its SVG file is saved: keep the
page open beside your editor while you make or tune an icon ([Settings](settings.md), "Icons"). It never writes
anything. `--replay` and `--icons` can't be given together.

- `--map NAME` the map (a name or a file; default: the setting's first map by name); `--fighter NAME` a sheet or
  `--creature ID` a common creature (default: the first creature with an icon); `--icon PATH` any SVG file, shown
  instead of the sheet's own icon and watched the same way (a new icon before a sheet names it). A bad name or path
  stops with the same words as `fight`.
- The controls on the left change the same things: the map, the fighter, the icon file, the size (the sheet's, or
  1 to 4 cells a side: a 4 is bigger than anything shipped), the side colour (one of the tileset's, or any `#rrggbb`
  typed; a malformed one is shown invalid and the colour stays), and the states: Active (reversed, as on their
  turn), AI-played (underlined), Bleeding, Lying, Dead (a body; Lying and Dead exclude each other). Hit and Crit
  play the fight's flash on the figure. Guides draws the cell grid and the line each figure stands on (the bottom
  row's baseline, where `data-baseline` lands) over every map.
- Under the map, the zoom strip shows the figure and a cell round it at 0.75, 1, 1.5, 2 and 3 times the size, side by
  side, so seams and rounding show at once; ctrl+plus and ctrl+minus zoom the main map only.
- The problems pane says what is wrong as you save: the loader's message (the file and the element), a fighter that
  doesn't fit on the map, a fighter with no icon (the map then shows their label). While a save is broken the last
  good figure stays, and the map's subtitle says "stale"; the next good save clears it ("reloaded" and the time).
- `--port`, `--lan`, `--no-browser` and `--setting` as for the replay viewer.

```bash
uv run fights-web --icons --creature cyclops
uv run fights-web --icons --map Arena --fighter "Aida Grassi" --icon ~/icons/aida.svg
```

## Portraits from a picture

`uv run fights-portrait NAME [PICTURE]` makes a fighter's portrait, the picture on their card in the
[3D view](map.md#the-3d-view-and-the-tactical-view), from a picture of them. It writes `portraits/<name>.json` in the
setting the fighter's sheet belongs to and names it in the sheet's `portrait`; run again, it replaces it.

A good picture shows the whole body, standing, on a plain backdrop of one colour that isn't in the clothes (a render on
grey, or a PNG with a transparent background), with a little room all round, lit so that the face shows, and a thousand
pixels tall or more. The portrait is 128 pixels tall with at most 32 colours. The face is only suggested, by its light
and shade: no eyes or mouth are drawn.

- `--preview FILE` only writes an enlarged PNG of the result: look at it first; no portrait and no sheet changes.
- `--hints FILE` a JSON file that helps where colour alone can't tell. Without one the face is looked for at the top
  of the figure, and pale cloth and skin keep the colours they have. `face` is the face's rough box: left, top, right,
  bottom; `cloth` is a list of outlines, each a list of `[x, y]` points, round the cloth that is as pale as skin (a white
  shirt, white boots). For clothes of skin's own colour (a tan coat) say the opposite: `skin` is a list of outlines round the
  bare skin, hands included, and everything outside them and the face keeps its own colour; `own_skin`, `true` beside `skin`, keeps
  the skin's own colour as well, for a dark or a tanned skin, which would otherwise come out fair; `lit_skin`, `true`, for a skin so lit that the picture has it
  white in places: they become skin, so keep white cuffs out of the outlines; `face_outline` is one
  outline round the face, instead of the face found by colour; `face_light`, one number from 0 to 1, is how light a face in
  shade is made (0.8 without it): lower it if the face comes out paler than the body; `dark_hair` is a list of outlines round hair so black that it comes out flat: the
  sheen and the strands the picture has there are made light enough to see, and `sheen`, one number from 0 to 1, makes that less (1 without it); `shade`, outlines round cloth so bright that it comes out flat (a pure red): the faint
  folds the picture has there are made stronger; `plain_hair`, outlines round dark hair that the scalp or the backdrop
  shows through in thin lines or gaps: they become hair; `grey`, outlines round what is white, grey or black but came out tinted (laces, soles): it
  loses the tint. `crown`, one number,
  is how far down the figure the top of the head is, for an arm held over it: the fighter is then as tall as the others and
  the arm reaches over them. Everything is a fraction of the figure's own box, 0, 0 at its top left and 1, 1 at its bottom
  right. The hints are kept in the portrait, so the next import of the same fighter uses them unless it is given others.
- `--t-pose PICTURE` a second picture of the same fighter, from which their body is cut in parts: with it they go limp
  when they are killed in the 3D view. With `--preview` the image shows the parts and some falls. Without it, a portrait
  that has parts keeps them as long as its colours and its height stay the same.
- `--t-pose-back PICTURE` with `--t-pose`: the same T-pose seen from behind, from which the body's back is cut. A body dragged
  about in the grab mode can then be [turned over](map.md#dragging-the-fallen). With `--preview` the image shows the backs on a
  second row. A back goes with its front: import again with `--t-pose` alone and the portrait has none any more, and the
  command says so.
- `--layer PICTURE T_POSE T_POSE_BACK`, once for each further layer of clothes from the outside in: the same three pictures with one
  garment less. It adds what shows where the clothes are [torn](map.md#torn-clothes). It needs `--t-pose`, `--t-pose-back` and the hints
  [below](#layers-of-clothes). With `--preview` the image shows each layer, front and back. Import again without it and the portrait has no layers
  any more, and the command says so.
- `--face PICTURE` a close-up, or any sharp picture of the fighter facing the camera on a plain backdrop, from which their face for the
  [fighters' bar](fight-screen.md#the-fighters-bar) is made. It needs the hint `close_up` ([below](#the-face-on-the-fighters-bar)). It can be given
  without `PICTURE` to a fighter who has a portrait, and then changes nothing else. Importing the body again keeps the face. With
  `--preview` the image shows the face, its parts and the face with its eyes closed, and the same for each look.
- `--look LOOK PICTURE` with `--face`, and once for each: a picture of the same face with another expression ([below](#the-looks-of-a-face)). LOOK
  is `limp`, `shock`, `wince`, `spent`, `scream` or `fierce`. Without any the face has no looks, those it had included.
- `--setting` as everywhere.

A good T-pose shows the fighter from the front, whole, both arms held out level, the legs a little apart, in the same clothes,
light and kind of backdrop as the first picture. A skirt or a long coat needs the hints below, or it is cut as if it
were legs; with them it swings and folds with the body as it falls.

The T-pose has hints of its own, under `t_pose` in the same file, as fractions of its figure's box: `face`, `cloth`, `skin`, `own_skin`, `lit_skin`,
`dark_hair`, `sheen`, `plain_hair`, `grey`, `shade`, `face_outline` and `face_light` as above; `neck`, with `skin`, one outline round the bare neck and chest where a shade under the chin has the hair's colour and
is cut as hair; `joints`, a point for each joint that isn't where it is looked for (`neck`, `pelvis`, and `left_` or `right_`
`shoulder`, `elbow`, `hip`, `knee`; left is the picture's left); `outlines`, a list of points round each part cut badly (`head`,
`torso`, and `left_` or `right_` `upper_arm`, `lower_arm`, `upper_leg`, `lower_leg`); `stand`, how far in degrees each
part turns from the T-pose to stand as in the first picture, clockwise as you see it (without it the arms hang down). With `skin` given, the hair is what lies in the `head` outline
and has the colours seen beside the face: draw that outline down to where the hair ends.

What hangs over the legs goes in `garments`, a list from the back to the front. Each has an `outline` round it, and what it
hangs from in `follow`: `left`, `right` (that leg) or `both`. A skirt or a dress is one garment that follows `both`, with
`closed` true: it holds the knees together. An open coat is two, one for each side, and maybe its lining between
them: a garment that follows `both`, with `behind` true (drawn behind the legs) and `fill`, a small box (left, top, right,
bottom) where the lining's colour shows, since no picture shows it whole. `hem` says how far down the figure the cloth ends,
at its lowest: the legs under it are made up from what shows below, so some of the leg must show there.

A good picture from behind is the T-pose's own: the same model in the same pose, clothes and light, with the camera on the
other side. It is mirrored and cut along the outlines of the front, each part moved a little to cover its front best; a part that covers
less than half of it is refused, and the message names it. The colours are chosen from the pictures together, so a colour only the back has
takes the place of one of the front's.

It has hints of its own too, under `back` in the `t_pose`: `cloth`, `skin`, `own_skin`, `lit_skin`, `dark_hair`, `sheen`, `plain_hair`, `grey` and `shade` as above, and `hair`, one outline round the
hair that hangs down over the back (a ponytail, long loose hair). That hair is then a part by itself: it swings with the head, and what it
covered of the back is filled in. Short hair needs nothing. Give these places on the picture **mirrored**, as the front has them: a hand
at the picture's left in the T-pose is at the left here as well.

```json
{"face": [0.53, 0.03, 0.69, 0.13], "cloth": [[[0, 0.8], [1, 0.8], [1, 1], [0, 1]]]}
```

A ponytail:

```json
{"t_pose": {"back": {"hair": [[0.47, 0.14], [0.53, 0.14], [0.53, 0.34], [0.47, 0.34]]}}}
```

A skirt:

```json
{"t_pose": {"hem": 0.75, "garments": [
  {"outline": [[0.45, 0.4], [0.55, 0.4], [0.6, 0.74], [0.4, 0.74]], "follow": "both", "closed": true}]}}
```

### Layers of clothes

For clothes that tear, export the three pictures (the portrait, the T-pose, the T-pose from behind) once as they are, then again with the
outermost garment taken off, and so on to the last layer, the one that never tears: two to six sets. Between one set and the next
change nothing but the garment: the same pose, camera, light, backdrop and picture size, down to the pixel. Shoes go with the first
garment, so the second set is barefoot or in stockings (or says where they still are: `shoes`, below); if the figure then stands lower or higher, for want of the heels, the command moves it level by the head. The command refuses a layer in another pose, and names it. The portrait keeps its own 32 colours, and the layers add up
to 30 more.

The hints then need `layers`, one for each set and in their order, and `pose`:

- each of the `layers` may have a `name`, and has, but for the last, `covers`: outlines round what its garment covers in the portrait, and under its own `t_pose`
  the same for the T-pose (one set of outlines does for front and back). Only what the outlines hold can tear. If the colours need help it may have its
  own `cloth` or `skin`, in the portrait, in `t_pose` and in `t_pose`'s `back`; without them the first layer's are used.
- `pose`: where the fighter's joints are in the portrait: `neck`, `pelvis`, and `left_` or `right_` `shoulder`, `elbow`, `wrist`, `hip`, `knee`, `ankle`
  (left is the picture's left). A joint left out is worked out from the T-pose and `stand`.
- `shoes`, if the first layer has any: `from`, how far down the T-pose they start, and maybe `fit`, how firmly they sit (1: a slip-on; laced boots 1.8).
- If the second set (or a later one, but the last) still has the shoes on, its layer takes `shoes` of its own: outlines round them in the portrait, under its
  `t_pose` the same for the T-pose, and under that one's `back` for the back, if they differ there. The feet are then the next set's.

```json
{"layers": [
   {"name": "coat", "covers": [[[0.2, 0.15], [0.8, 0.15], [0.8, 0.6], [0.2, 0.6]]],
    "t_pose": {"covers": [[[0, 0.15], [1, 0.15], [1, 0.25], [0.65, 0.6], [0.35, 0.6], [0, 0.25]]]}},
   {"name": "shirt and trousers"}],
 "shoes": {"from": 0.92, "fit": 1.8},
 "pose": {"neck": [0.5, 0.15], "pelvis": [0.5, 0.45], "left_knee": [0.4, 0.7], "right_knee": [0.6, 0.7]}}
```

### The face on the fighters' bar

`--face` makes a face of 56 by 56 pixels and at most 32 colours, with its features, and works out what each pixel is (skin, neck,
hair, an eye, lips, the inside of an open mouth, glasses, cloth), since wounds keep to the part they are on, and how it looks with the eyes closed. Best is a picture in which the
head alone is some four hundred pixels tall or more, straight on, in even light. The hint `close_up` says where to look, in fractions of the figure's box as the others:

- `points`: `left_eye`, `right_eye`, `nose` (its tip), `mouth` and `chin`, each `[x, y]`; left and right are the picture's;
- `outline`: an outline round the face's skin, along the hair, the fringe and the jaw, neck left out;
- `glasses`: `true` if they wear dark frames, `"thin"` if theirs are wires too thin to show (they are drawn dark, a pixel wide);
- `tones`, `{"skin": "#d8a88c", "hair": "#2a211c"}` or one of the two: the colours to bring the face's skin and hair to, when the
  picture is lit differently from the others; each keeps its light and shade.

```json
{"close_up": {"points": {"left_eye": [0.479, 0.075], "right_eye": [0.523, 0.075], "nose": [0.5, 0.095], "mouth": [0.5, 0.111], "chin": [0.5, 0.129]},
              "outline": [[0.479, 0.037], [0.451, 0.066], [0.46, 0.101], [0.5, 0.131], [0.54, 0.099], [0.547, 0.068], [0.52, 0.054]]}}
```

Look at the parts in the preview first: where hair is taken for skin, or skin for hair, the outline is what to correct.

### The looks of a face

`--look` gives a face an expression for a moment of the fight ([the fighters' bar](fight-screen.md#the-fighters-bar) says when each shows):

| Look | The picture |
|---|---|
| `limp` | eyes closed, brow and jaw slack, lips just parted; its lids also close a black eye |
| `shock` | struck down: eyes rolled up so that only the white shows, mouth open |
| `wince` | eyes squeezed shut, brows down, teeth clenched |
| `spent` | lids half down, mouth open for breath |
| `scream` | mouth wide open, teeth showing, eyes open |
| `fierce` | brows down, a hard stare, jaw set or teeth bared |

Render the calm face and its looks as one set: the same camera, head and light, with only the face moving, hair and
shoulders still, and pictures of one size. Leave out blood, bruises and sweat: the game adds the wounds. The points and the outline of `close_up` are the calm
face's and serve for them all. Not all six are needed: `shock` falls back on `limp`, `scream` on `wince`, and the others on the calm
face. A `--look` without `--face`, one given twice or a picture of another size is refused, and nothing is written.

```bash
uv run fights-portrait "Zoie Ross" --face ~/renders/zoie_neutral.png --look limp ~/renders/zoie_limp.png \
    --look scream ~/renders/zoie_scream.png --hints zoie_face.json --preview face.png
```

In the preview check each row's parts: the inside of an open mouth has its own colour, and a closed mouth has none of it.

It needs Pillow, NumPy and SciPy, which the game doesn't: without them it says to run `uv sync --extra portraits`.

```bash
uv run fights-portrait "Hatsumi Masane" ~/renders/hatsumi.png --hints hatsumi.json --preview look.png
uv run fights-portrait "Hatsumi Masane" ~/renders/hatsumi.png --hints hatsumi.json
uv run fights-portrait "Hatsumi Masane" --face ~/renders/hatsumi.png --hints hatsumi_face.json --preview face.png
uv run fights-portrait "Hatsumi Masane" ~/renders/hatsumi.png --t-pose ~/renders/hatsumi_t.png --hints hatsumi.json
uv run fights-portrait "Hatsumi Masane" ~/renders/hatsumi.png --t-pose ~/renders/hatsumi_t.png \
    --t-pose-back ~/renders/hatsumi_back.png --hints hatsumi.json
uv run fights-portrait "Hatsumi Masane" ~/renders/hatsumi.png --t-pose ~/renders/hatsumi_t.png \
    --t-pose-back ~/renders/hatsumi_back.png --hints hatsumi.json \
    --layer ~/renders/hatsumi2.png ~/renders/hatsumi2_t.png ~/renders/hatsumi2_back.png
```

## The saves root: fights-saves

`uv run fights-saves` looks after the saves root and its own git repository (see [Your saves on another
machine](playing.md#your-saves-on-another-machine)). Every subcommand takes `--saves DIR` (default: the saves root).

```bash
uv run fights-saves where                       # the root, repo or not, its upstream, ahead / behind, dirty or clean
uv run fights-saves init                        # make the root a git repo: ignore rules, attributes, a first commit
uv run fights-saves init --remote URL           # ... with a remote, added as origin and pushed
uv run fights-saves clone URL                   # a new machine: clone into the root (missing or empty, else refused)
uv run fights-saves migrate                     # move the folders of the old data/logs/ in (one already there is skipped)
uv run fights-saves migrate --from D:/old-logs  # from another folder
uv run fights-saves sync                        # by hand, what fight does: commit and pull, then commit and push
```

`init` and `clone` write a `.gitignore` (the chronicle's lock and the DM's heartbeat, `*.tmp`, `load.tmp`, the
autosave slots, `/cli/`) and a `.gitattributes` (`* -text`: no line-ending conversion) when they are missing; they
never overwrite them. `fight` runs the first half of `sync` when it starts and the second when it stops; a
pull that can't fast-forward is never merged.

## File names

Sheets, maps, scenarios, tournaments, campaigns and tilesets live in files named by a random id (a uuid, such as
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
on it. Its interface is described for developers in [docs/dev/architecture.md](../dev/architecture.md).
