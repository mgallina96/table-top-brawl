# Actions

An action is one move: a jab, a tackle, a taunt, picking up a bottle. Every fighter can use the **common pool** in
`data/settings/base/common/actions/` plus the actions in their own sheet; creatures carry theirs in their template. This page explains
how an action is put together; the [field reference](#field-reference) and the [step reference](#step-reference) at
the end list every field.

The easiest way to write one is the editor (`uv run editor`): every field has its help, mistakes are flagged
as you type, and the right panel shows how the action does against the common ones of its category. See
[The editor](editor.md).

## Anatomy of an action

An action is a few fields about who, when and what it costs, a `requires` object saying when it is usable, an optional
`roll`, and up to five lists of **effect steps** saying what it does. The common haymaker:

```json
{
  "id": "haymaker", "name": "haymaker", "category": "strike", "target": "opponent",
  "range": ["striking"], "cost": 3,
  "roll": {"attack": "STR", "defense": "AGI", "to_hit": -2},
  "requires": {"self_type": ["humanoid"]},
  "on_hit": [
    {"step": "damage", "dice": "1d8", "stat": "STR"},
    {"step": "condition", "cond": "dazed", "min_margin": 3}
  ],
  "on_miss": [{"step": "condition", "on": "self", "cond": "off_balance"}]
}
```

Read it as: a strike at an opponent next to you, costing 3 stamina; STR + d10 − 2 against their AGI + d10; on a hit
1d8 plus the STR bonus, and dazed if the margin was 3 or more; on a miss the swing leaves you off balance; people only.

### Who, what and when

- `id` (snake_case, unique) and `name` (the short label in the log and the narrator's line). On a sheet, an action
  with a common action's id replaces that common action for that character.
- `category`: strike, grapple, movement, defense, dirty, improvised or recovery. Stances react to it (covering up
  absorbs strikes, improvised and dirty moves; bracing absorbs grapples and movement), and compulsions can ask for one.
- `target`: `opponent` (aimed at someone), `self` (no defender) or `area` (everyone in an area: see
  [Area actions](#area-actions)).
- `description`: how this character does it, in the narrator's words; required for a character's own actions.
  `narration` replaces it in the narrator's line only. Neither may contain numbers or game words like "turn".
  The narrator's line shows that text in parentheses after the action's name, so keep it to 100 characters: a longer
  one gets a warning (never an error), and the fix is a short `narration`. The line shows it whether the action lands
  or misses, so it says what the character tries ("drives its claws at the gut"), never what happens to the target
  ("tears them open"): the events say that.
- `narration_hit` and `narration_crit` (optional): the narrator's words when it lands, said after how hard it hit, as
  a clause: `"narration_hit": "the claws tearing out sideways"` gives "...against Ana: a heavy hit, the claws tearing
  out sideways." `narration_crit` replaces it on a crit (without one, a crit says `narration_hit` after "perfectly
  placed"); a miss says neither. No numbers here either; the lint warns about a digit or over 100 characters.
- `finishers` (optional): ideas for the prose narrator (`N`) when this action kills and the death is made a finisher
  ([Settings](settings.md#narratormd)): `[{"text": "tears the throat out with its teeth", "chance": 30}]`. `chance` is the percent the idea is
  the one given (25 when absent). The action's ideas and the killer's own (a sheet's or a creature's `finishers`) are
  pooled with the setting's that fit the killer's tags ([Common finishers](settings.md#common-finishers)); if they add up to more than 80, they are scaled down, so there is always at least a one-in-five chance
  that none is given and the narrator invents the finisher. An entry can also name
  a common finisher by `id` instead of a `text` ([Exceptions](settings.md#common-finishers)). It never copies an idea: it keeps the gist and changes
  the words and the details. No digits.
- `hit_spot` (optional, yes or no): the player may say where on the body it is aimed when they take it
  ([The turn panel](fight-screen.md#the-turn-panel)). Turn it on for a blow that doesn't say where it goes (a punch, a
  kick); a leg kick already does. Only the narrator's words and the [torn clothes](map.md#torn-clothes) follow it, never the roll or the damage, and the AI never
  says where. Opponent actions only.

### Cost and roll

- `range`: the distances it works at (`apart`, `striking`, `clinch`; empty means any).
- `cost`: stamina, paid hit or miss. New actions stay within 0-6; everyone gets 1 back each turn.
- `charges`: how many times it can be played between two recharges, hit or miss, like a spell slot: "no charges left
  until a sleep" once spent. They come back at the start of a fight, between campaign steps and tournament rounds, and
  after a full sleep in a [world](worlds.md#resting); the action list shows what is left ("1/2"). A heal with no limit
  (no charges, no consumable, not only for the downed) gets a warning: give it charges.
- `roll`: `attack` and `defense` are the stats rolled, `"A|B"` for the better of two; `to_hit` a modifier, −3..3 for new
  actions (each point is about 10% of hit chance between equal fighters); `charge` +1 attack and damage after a
  straight run; `against: "clinchers"` makes a self action contest every opponent clinched with you (scrambling up).
  **No `roll` means the action just works**: no roll, never a crit (every self action but scrambling up).
- `allow_prone` and `allow_pinned` let an action be used from the ground or from under a pin.

### What it does: the step lists

Each list says when its steps apply:

| List | When |
| --- | --- |
| `before` | before the roll, whatever happens: a dash, stepping in to close |
| `always` | after the roll, hit or miss: a thrown object leaving the hand |
| `on_hit` | when it works: a hit, a crit, an action with no roll, a won contest against clinchers |
| `on_crit` | also, on a crit (a margin of 5 or more) |
| `on_miss` | on a miss: the price of a wild swing |

A step is `{"step": "<type>", ...}`; every step in `on_hit` or `on_crit` may carry `min_margin`: it applies only when the
roll's margin is at least that (so any step gets tiers: `{"step": "push", "cells": 2, "min_margin": 4}`).
The list order is for reading: the engine plays the steps in one fixed order (damage is rolled before anyone is moved
and dealt after, conditions go on together), so the file should list them in the order they play, which the editor
does for you. The [step reference](#step-reference) lists every type with its fields.

In short: `damage` and `heal` (and `kill`, a death with no wound: see below; `self_damage`, `catch_breath`),
`condition` and `remove` (on the defender, or `"on": "self"`), moving people (`clinch`, `unclinch`, `throw`, `slip_away`, `push`, `drag`, `disengage`, `dash`,
`close_in`, `flee`), objects (`pick_up`, `disarm`, `throw_held`, `break_held`) and the bigger mechanics below.

**A death with no wound.** A `kill` step kills whoever it lands on, whatever their HP, with no dice and no damage type:
nothing resists it, no blood is drawn on the map, and the prose narrator leaves the body whole and tells what the action's
`description` says it does (no finisher is rolled for it; one picked with `N` is still told). Write the description with
care, and say whom it works on with `requires` (`"target_type": ["humanoid", "beast"]` for a heart that stops). Huge
damage dice are the opposite: the further past death a hit goes, the less of the body the narrator leaves.

### What it needs

`requires` gates when the action is usable. The details pane says it in words ("Needs: defender: prone").

- stats: `min_stat` (`{"TEC": 5}`);
- conditions: `self_has`, `self_not`, `target_has`, `target_not`, `target_has_any`;
- types and tags: `self_type`, `target_type` (`humanoid`, `beast`, `construct`), `self_tags`, `target_tags` (all of
  them), `self_tags_any`, `target_tags_any` (one of them; an entry may be a list that must all be there),
  `self_tags_not`, `target_tags_not` (none of them);
- size: `self_size` and `target_size` (`{"min": "large"}`, `{"max": "medium"}`, both ends included, either may be
  left out) and `target_vs_self` (`smaller`, `not_larger`, `same`, `not_smaller`, `larger`: the defender's size
  against the actor's); see [Size](#size);
- the place: `env_tag` (a scene tag such as `blinding`, or `dark`: a world's fight that starts at night), `self_near` /
  `target_near` (a map feature with that tag on or
  next to their cell: `wall`, `tree`, `exit`);
- the grip: `clinched`, `not_clinched`, `target_pinned_by_self`, `target_pins_someone`, `not_in_reach`;
- objects: `holding_tag`, `not_holding`, `target_holding`.

Some steps add legality of their own, with their own reasons: a `throw_held` needs the target within throwing range, a
`close_in` needs room to step in, a `drag` a free cell, a `break_holds` a defender who is holding someone.

### Size

A fighter's size (small, medium, large, huge: [Characters](characters.md#optional-fields)) changes no roll. What it
changes is who can do what to whom:

- **The floor.** Whatever an action asks for, a throw, a push, a drag, a pin and a hold are refused against someone
  bigger than the actor ("Cyclops is too big to throw", "... to move", "... to pin", "... to hold"). Grabbing them,
  clinching and hitting stay allowed: you can hang on to a cyclops.
- **Requirements.** `self_size: {"min": "huge"}` makes a stomp only the huge can do ("needs you huge (you are
  large)"); `target_vs_self: "smaller"` a hold only on someone smaller ("needs a target smaller than you (Devil is
  large)"), as the common hold creature asks (`self_size: {"min": "large"}` too). Older actions that named sizes in
  their tag requirements (`self_tags: ["large"]`) are read with size requirements instead.

### Objects

A `pick_up` step makes it a pick-up; a `damage` step with `held: true` uses the held object's dice instead of the
action's; `throw_held` (in `always`) throws what is in the hand, `break_held` smashes it on a hit. See
[Objects](objects.md).

### Holds, compulsions and breaking a hold

Three steps switch on bigger mechanics:

- `submission`: each hit builds a hold that locks after `lock_at` hits; while locked, `hold` drains stamina, deals
  damage or adds conditions every turn, `escape_penalty` makes breaking free harder, `pass_out` can choke them out and
  `yield_check` tests their nerve when it locks. `{"step": "submission"}` alone means a hold that locks after 2 hits.
- `compel`: a hit makes the defender use only the given `category` or `actions`, against the compeller (`target:
  actor`), someone the compeller names (`choose`) or anyone (`free`), for `turns`; `fallback` says what happens when
  they can't comply, `resist` how they shake it off, `broken_by_damage` how hard a hit breaks it. Gate these behind a
  high WIT (`min_stat`).
- `break_holds`: usable only on someone holding another fighter; a hit frees whoever they hold.

### Area actions

An action with `"target": "area"` hits everyone in a shape on the map, friends included (never the actor). Its `area`
says the shape and how big it is:

| `shape` | The cells | Aimed |
| --- | --- | --- |
| `burst` | every cell within `size` of the aimed cell, which must be within `aim_range` cells of you and in your sight | yes |
| `around` | every cell within `size` of you (your own cells left out) | no |
| `line` | `size` cells in a straight line from you toward the aimed cell, stopping before a wall | yes |
| `cone` | the cells within `size` of you in a quarter turn centred on the aimed cell's direction | yes |

The common sweep and a firebomb lob:

```json
{"id": "sweep", "name": "sweep the crowd", "category": "strike", "target": "area",
 "area": {"shape": "around", "size": 1}, "cost": 3, "roll": {"attack": "STR", "defense": "AGI", "to_hit": -1},
 "on_hit": [{"step": "damage", "dice": "1d6", "stat": "STR"}], "on_crit": [{"step": "condition", "cond": "prone"}]}

{"id": "lob_firebomb", "name": "lob a firebomb", "category": "improvised", "target": "area",
 "area": {"shape": "burst", "size": 1, "aim_range": 6}, "cost": 2, "roll": {"attack": "AGI", "defense": "AGI"},
 "requires": {"holding_tag": "molotov"}, "always": [{"step": "throw_held"}],
 "on_hit": [{"step": "damage", "held": true}, {"step": "break_held"}]}
```

- **Walls stop an area.** A cell is in it only when the area's origin (the aimed cell for a burst, else you) can see
  it; a line stops at the first wall. People and objects don't stop it. A big fighter is caught once when any of their
  cells is in the area. An area with nobody in it is refused ("nobody in the area"); nothing stays on the cells.
- **One attack, a defense each.** You roll one attack (your own modifiers once, no flanking or charge); everyone caught
  rolls their own defense against it, nearest the origin first, with their own conditions, stance, and the cover, the
  dark and the height between them and where the area comes from. Each one's margin decides whether they are hit, crit
  and which `min_margin` tiers they get. The damage is rolled once and dealt to everyone hit (soft ground and worn gear
  each their own).
- **The steps.** `damage`, `heal`, `condition` and `remove` on the defender, and `push` (away from where the area comes
  from) apply to each one hit; steps on you (`"on": "self"`, `self_damage`) apply once; `on_miss` once when nobody was
  hit. `throw_held` works in a burst: the object lands on the aimed cell, hit or miss, and `break_held` breaks it when
  anyone was hit.
- **What an area refuses.** The steps that need one partner (`clinch`, `unclinch`, `slip_away`, `throw`, `drag`,
  `submission`, `break_holds`, `compel`, `disarm`, `flee`, `close_in`, `dash`, `disengage`, `pick_up`, `use_held`,
  `catch_breath`), a `range` (the area says where it reaches), and every requirement about one defender (`target_*`,
  `not_in_reach`, `clinched`). Requirements about you stay. An area action always rolls.
- **Precision (a burst).** An area aimed at a cell draws a precision check before its attack: d10 + the action's attack
  stat + its `precision` + the held weapon's `precision` (each -5 to 5, 0 when absent), against a DC that grows with
  the distance from your nearest cell to the aim: 2 + 2 a cell up to 4 cells, then +1 for every further 6 (2 cells:
  6, 12: 11, 24: 13, 40: 16). Met, it lands where you aimed. Missed, it lands on a random cell within its spread of
  the aim: 1 cell up to 15 cells away, then one more for every further 8 (24 cells: 3, 40: 5); any cell on the map
  and the aim's level that isn't a wall, whoever stands there, in sight or not, within `aim_range` or not. The area,
  its pushes, a thrown bottle and its scorch are then where it landed. Lines, cones and sweeps never drift. A jump's
  precision check uses the same distance rule ([The jump](#the-jump)). The narrator says when a shot lands wide.

**Its light.** In the browser, a fiery area (one whose steps set someone `burning`, or thrown from a bottle that
does) lights the dark map round its flames. An action can say how with `light`, an object of any of `brightness`,
`color` (`#rrggbb`) and `radius`:

- `radius` (above 0, at most 20) is each flame cell's light radius, like a map light's `N`: at brightness 1 it
  reaches 3.5 times that many cells (the usual 2.5: about 9 cells).
- `brightness` (0 to 100; 1 the usual) multiplies the flames' peak and stretches their reach by its square root, as a
  real light that many times brighter carries: brightness 9 lights three times as far, so a blast of radius 4 at
  brightness 9 lights a cell 40 cells away.

```json
{"id": "fire_breath", "...": "...", "light": {"brightness": 2, "color": "#ffd060"}}
```

A key it leaves out comes from the setting's `effects` in `lighting.json` ([Settings](settings.md#lightingjson)). It
changes only the picture, never who is lit for the rules. A `light` on an action that sets nothing burning gets a
warning: it lights something only when the actor holds a burning bottle. The editor's form doesn't show it; write it in
the file (the form keeps it).

On the fight screen you aim it with the map ([The fight screen](fight-screen.md#aiming-an-area)); on the command line
with `--aim X,Y` ([Command line](command-line.md)). The AI weighs it as the sum of what the blow would do to each one
caught, so it throws a firebomb into a crowd only when the foes outweigh the friends. A burst it may miss is weighed
where it may land: its precision chance times its worth on the aim, plus the rest spread over up to eight cells of
its spread, so a wild shot next to its own side is worth less than a sure one.

### Several hits

An action may carry `hits` (2 to 6): a flurry, a one-two, a barrage of shells. It plays that many hits one after
another, each by the rules of one hit, and pays its cost once. The common flurry and the Mortar's barrage:

```json
{"id": "flurry", "name": "flurry of blows", "category": "strike", "target": "opponent", "range": ["striking", "clinch"],
 "cost": 2, "hits": 2, "spread": true, "roll": {"attack": "TEC", "defense": "AGI", "to_hit": -1},
 "requires": {"self_type": ["humanoid"]}, "on_hit": [{"step": "damage", "dice": "1d4", "stat": "STR"}]}

{"id": "barrage", "name": "barrage", "category": "improvised", "target": "area",
 "area": {"shape": "burst", "size": 1, "aim_range": 40}, "cost": 4, "hits": 3, "spread": true,
 "roll": {"attack": "TEC", "defense": "AGI", "to_hit": -1}, "requires": {"holding_tag": "mortar"},
 "on_hit": [{"step": "damage", "dice": "2d8", "type": "piercing"}, {"step": "condition", "cond": "burning", "min_margin": 3},
            {"step": "condition", "cond": "prone", "min_margin": 3}]}
```

- **Each hit is a roll of its own.** Its own attack die (flanking, range, height and cover counted; a charge only for
  the first), its target's own defense, its own margin (hit, crit, `min_margin` tiers), its own damage roll and the
  steps on the defender (`damage`, `condition`, `remove`, `push`, `heal`), or its `on_miss`. The steps on you
  (`"on": "self"`) play once, after the last hit: those of `on_hit` when any hit landed, of `on_crit` when any was a
  crit. The turn's result is the best of the hits'.
- **`spread`** lets each hit go to a fighter of its own (one the action could be taken against); the hits you don't
  send anywhere go to the first target. Without it every hit goes to the one target ("this action strikes one
  target" for a second one).
- **A hit that finds nobody is lost.** Before each hit after the first, its target is looked at again: fled, or no
  longer within the action's range (pushed away by the hit before, say), the hit rolls nothing and the narrator says
  the blow found nobody. Someone down or out cold is still hit, and so is the body of someone an earlier hit of the
  same action killed: the blow rolls as usual and deals only its damage (nothing else happens to a corpse), driving
  them further past the death line. That counts toward the overkill, so a flurry that kills early leaves more gore.
- **An area of several hits** drops its whole area that many times (shells): each its own attack, a defense for each
  one it catches then, its own precision check, its own damage roll and pushes from where it fell. With `spread`
  each shell may fall on a cell
  of its own; without it every shell falls on the one aim ("this action strikes one place"). A later shell whose area
  catches nobody (everyone there dead or pushed out) is lost.
- **What several hits refuse**: an action on yourself, and the steps that change who holds what or where you are
  (`clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `submission`, `break_holds`, `compel`, `disarm`, `flee`,
  `close_in`, `dash`, `disengage`, `pick_up`, `use_held`, `catch_breath`, `throw_held`, `break_held`), naming it.

On the fight screen a spread action shows a line per blow after the first ([The fight screen](fight-screen.md#the-turn-panel)),
and a spread area is aimed shell by shell ([Aiming an area](fight-screen.md#aiming-an-area)); on the command line,
`--targets A,B` and `--aims X,Y;X,Y` ([Command line](command-line.md)). The map shows the hits one after another. The
AI weighs every hit on one foe, and for a spread action the hits shared between the two foes (or aims) it values most.

### Death actions

An action with `"trigger": "death"` is a **death action**: nobody takes it in play (the rules refuse it, "only as it
dies", the AI never picks it and the action list leaves it out); it fires by itself when its fighter **dies**. Going
down, passing out or wanting to yield fires nothing; a fighter who goes down and dies later fires it then. The
shipped blobling bursts into acid:

```json
{"id": "acid_burst", "name": "burst into acid", "category": "strike", "target": "area", "trigger": "death",
 "area": {"shape": "around", "size": 1}, "roll": {"attack": "AGI", "defense": "AGI"},
 "on_hit": [{"step": "damage", "dice": "1d3", "type": "acid"}],
 "always": [{"step": "spill", "kind": "acid", "turns": 2, "damage": "1d2"}]}
```

- **Its shape.** `target: "area"` with an `around` area, played from the cells the fighter died on, **those cells
  included** (where the puddle goes), so `size` may be 0: only them. No `hits` or `spread`, and nothing on the dead:
  no `self_damage`, `throw_held`, `break_held` or step with `"on": "self"`. The editor and the lint refuse the rest,
  naming the field or the step. A common action may not be one (everyone would explode).
- **Its roll.** It costs nothing and ignores `requires` and `charges`. Its one attack die is the die, the action's
  attack stat and `to_hit`, nothing else: being dead, prone or wounded doesn't weaken the blast. Everyone it catches,
  friend or foe, defends as against any area; walls shield as usual. When it catches nobody nothing is rolled and
  only its `always` steps play (the puddle).
- **When.** At the end of the turn the fighter died in, before the [traits](creatures.md#traits) and the
  [splits](creatures.md#splitting), in the order the deaths happened, each death action of the fighter in the order of
  its actions. A death it causes fires that fighter's death actions in the same pass (a chain of exploding mechs), and
  each fighter fires once. The traits and splits that follow hear every one of those deaths; a blob that bursts and
  splits lays its puddle before its pieces arrive.
- **In words.** The narrator says it as the fighter's last act ("As it dies, Blobling 1 bursts into acid"), then the
  area's line; name a death action with a verb so the line reads well. The kill is credited to the dead fighter.

The AI doesn't yet step back from a creature about to blow.

### Older files

Actions written before steps (`attack`, `damage`, `on_hit: ["prone"]`, `set_range`, `push: 1`, `submission: true`...)
still load: they are converted when read. `uv run fights-migrate-actions` rewrites the data folders in the new format
once, keeping each file's indent and line endings (`--dry-run` shows which files would change), and the editor opens an
old-format file converted and marked unsaved. After merging old action edits into a branch, run it on the merged files.

## Common actions and a character's own

`data/settings/base/common/actions/` holds the pool everyone shares. Organise it as you like: every `.json` file in it or its subfolders
is read, each with an `actions` list (keys starting with `_` are notes). An id may appear only once across the
folder. When you change the pool, the editor also copies the files into the `brawl-character` skill's
`references/common_actions/`, so new sheets don't duplicate the common moves (if you edit by hand, copy them yourself;
the tests check it).

A character's own actions go in their sheet's `actions`; a creature's in its template.

### The jump

The common `jump` (a `jump` step on a self action) leaps in a straight line to a cell you aim at, on your level: over a
gap of open air between two roofs, a table or a crate, a trap you know is there, an ally or someone on the ground. A
wall, a diagonal squeeze between two walls, or an enemy standing in the line stops it. On the fight screen you aim it
like an area action ([Aiming a jump](fight-screen.md#aiming-a-jump)); on the command line with `--aim X,Y`.

- **It spends your movement.** The move before it, the jump's length (cells, counted like any move) and the move
  after it share your speed: with speed 4, a step, a jump of 2 and a step. Next to an enemy who can act you move one
  cell in the whole turn (a jump of 1 and nothing else); landing next to one leaves only a move that stays in their
  reach.
- **Two AGI checks**, d10 + AGI (and a wet fighter's footing): **distance** against 4 x length + 1 (5, 9, 13, 17,
  21) and **precision** against 2 + 2 x length (the distance rule an aimed area's precision uses:
  [Area actions](#area-actions)). A cell is in jumping reach only while the distance check can still
  succeed on a 10: AGI 2 jumps 2 cells, AGI 3 to 6 jump 3, AGI 7 to 10 jump 4.
- **Short.** A missed distance check comes down one cell short for every 2 points missed (rounded up), never less than
  one cell out; a table or someone in the way puts you down on the cell before it (the table's `shoved` effects
  apply).
- **Off the mark.** A missed precision check lands you on a random free cell next to where you would have come down:
  open air and trap cells count, walls, obstacles and taken cells don't.
- **The landing** is entered like the last cell of a move: its `enter` effects apply (a chair can trip you, and that
  ends the turn), and open air drops you to the level below as a fall does (damage per level, an AGI check against
  prone), with no move after it. The cells flown over do nothing: a pressure plate you jump over stays hidden and armed.
- **Jumping down.** Aimed at open air on your level, the jump is a drop: the same length, speed and line rules, no
  distance or precision check, and you fall from the aimed cell (1d6 a level, the AGI check against prone, the
  `shoved` effects of where you land, spikes included), with no move after it. A runner who can't make a jump drops
  into the pit under it and walks to the way back up, paying in damage and turns.
- A fighter larger than medium can't jump, nor one who can't move (on the ground, clinched, pinned, rooted).
- The AI jumps when the expected landing pays: a gap on the way to its goal, a trap or a table between it and where it
  wants to be. It weighs every way the jump can end (short, off the mark, a fall, and the spikes a fall lands on)
  before it leaps. It drops on purpose only on the way to its goal, when going down is the shorter way there.

## Is it balanced?

The editor's right panel, for the highlighted action: reach, hit and crit chance, damage per use and per stamina point,
the chance of the conditions it gives, a grid of hit chances at stats 3, 5 and 7, and the common actions of the same
category for comparison. Pick the attacker and defender at its top (every stat at N, or a real sheet).

![The editor on the haymaker, with its figures](images/editor-action.png)

The same figures for the whole common pool, from the command line:

```bash
uv run fights-balance                                            # every common action, every stat at 5
uv run fights-balance --category grapple --attacker 7 --defender "Pete Rammer"
uv run fights-balance --sheet "Zoya Mitchell"        # her own actions too
```

The editor also lints actions: **errors** (an unknown field, a bad dice string, a duplicate id) block saving;
**warnings** are guidelines: the character builder's checks (a cost or to-hit outside the usual range), a tag no
fighter or map carries, a common action a sheet replaces.

## Field reference

Generated from the editor's action form by `uv run python docs/manual/generate.py`: each field as the form shows it,
with its help text.

<!-- generated: action-fields -->

### Basics

| Field | Kind | What it does |
| --- | --- | --- |
| `id` | snake_case id | Unique snake_case id. On a sheet, an id equal to a common action replaces that common action for this character. |
| `name` | text | Short label, used in beats and in the turn summary ("tries: rugby tackle"). |
| `category` | one of: strike, grapple, movement, defense, dirty, improvised, recovery | strike, grapple, movement, defense, dirty, improvised or recovery. Stances react to it: guarding absorbs strike/improvised/dirty, bracing absorbs grapple/movement (+3 defense, then consumed). Compulsions can ask for a category. |
| `target` | one of: opponent, self, area | opponent: aimed at someone (rolls attack vs defense unless auto). self: never rolls (except vs_clinchers) and needs no defender. area: one attack against everyone in an area (the Area section), allies included, each defending on their own; no range. |
| `description` | text | How this character does it, for the narrator (required for peculiar actions). Shown in the fight TUI. Over 100 characters without a narration: a warning (the narrator line shows it in parentheses). |
| `narration` | text | Optional: what the turn summary says about the move instead of description. No numbers, no game words like 'turn'. Keep it to 100 characters. |
| narration on hit (`narration_hit`) | text | Optional: what the turn summary adds when the move lands, after how hard it hit: a clause like 'the claws coming out sideways'. No numbers, no game words like 'turn'. |
| narration on crit (`narration_crit`) | text | Optional: the same on a crit, in place of narration on hit (without it, a crit says narration on hit and that it was perfectly placed). |
| `finishers` | JSON (a list of records, or one record) | Optional finisher ideas for the prose narrator (l) when this kills: [{"text": "tears the throat out with its teeth", "chance": 30}]. The chance is the percent the idea is given (absent: 25); the action's and the killer's ideas are pooled, and there is always a chance none is given and the narrator invents one. The narrator varies an idea, never copies it. No digits. An entry can name one of the setting's common finishers instead of a text, whatever its tags: {"id": "last_breath"}, with a chance of its own or that finisher's. |
| choose where it hits (`hit_spot`) | yes / no | The player may say where on the body it is aimed (the jaw, the ribs) when they take it. Only the narrator's words and the torn clothes follow it: the roll and the damage are the same. For a blow that doesn't say where it goes (a punch, a kick). Opponent actions only. |

### Area

| Field | Kind | What it does |
| --- | --- | --- |
| `area.shape` | one of: burst, around, line, cone | burst: every cell within size of an aimed cell (thrown). around: every cell within size of the actor (no aim). line: size cells straight from the actor toward the aimed cell, stopped by a wall. cone: the cells within size of the actor in a quarter turn toward the aimed cell. |
| `trigger` | one of: death | death: a death action, never taken in play; it fires by itself when its fighter dies (not when they go down, pass out or want to yield), as an `around` area from the cells they died on, those cells included (size 0: only them). It costs nothing, ignores requires and charges, and rolls on its attack stat and to_hit alone. Empty: an ordinary action. |
| `area.size` | number | How far the area reaches, in cells: the burst's radius, the ring around the actor, the line's length, the cone's depth. 1 or more; 0 only for a death action (its own cells alone). |
| `area.aim_range` | number | A burst only (and needed there): how many cells from the actor the aimed cell may be. |
| `precision` | number | Added to the precision check of an area aimed at a cell (-5 to 5): d10 + the attack stat + this + the held weapon's precision, against a DC that grows with the distance. Empty: 0. |

### Roll

| Field | Kind | What it does |
| --- | --- | --- |
| `range` | any of: apart, striking, clinch | Distances at which an opponent action is usable (empty = any). |
| `cost` | number | Stamina paid up front, hit or miss (0-6 for new actions). Everyone regains +1 at the start of their turn (not while winded); at 0 stamina, -2 attack and defense. |
| `charges` | number | How many times it can be played between two recharges (hit or miss), like a spell slot: they come back at a fight's start, between campaign steps and tournament rounds, and after a full sleep in a world. Empty: no limit. Give a heal charges, or the lint warns. |
| `hits` | number | Several hits in one action (2 to 6): each its own attack, defense and damage, the cost and the actor's own steps once. An area plays its whole area that many times (shells). Empty: one hit. |
| `spread` | yes / no | With hits: each hit may go to a fighter of its own (an area: each shell to a cell of its own), chosen when the action is taken; the ones not chosen go to the first. |
| rolled (`roll`) | section on / off | Ticked: the action rolls attack against defense. Unticked: it just works (no roll, no crit; a self action never rolls except against clinchers). |
| `roll.attack` | a stat, or `A\\|B` for the better of two | Attacker's stat: d10 + stat + to_hit + modifiers. 'A\|B' uses the better of the two. |
| `roll.defense` | a stat, or `A\\|B` for the better of two | Defender's stat: d10 + stat + modifiers. Ties go to the defender; a margin of 5+ is a crit (+2 damage and the on_crit steps). AGI defense is 2 lower when cornered. |
| `roll.to_hit` | number | Attacker modifier, -3..3 for new actions. Each point is about 10% hit chance at even stats. |
| `roll.charge` | yes / no | +1 attack and +1 damage when this turn's move covered 2 or more cells in a straight line and ended next to the defender (tackle, lunge, ram). |
| `roll.against` | one of: target, clinchers | target: the defender. clinchers: a self action rolling against every opponent clinched with the actor (scramble up); it works only if it beats them all. Needs requires.clinched. |

### Requirements

| Field | Kind | What it does |
| --- | --- | --- |
| `requires.min_stat` | stat minimums | The attacker needs at least these stats (empty = no gate). Use it for skilled moves (throw TEC 5, kick AGI 4, compel WIT 7). |
| `requires.self_type` | any of: humanoid, beast, construct | The attacker must be one of these creature types. A common action whose self_type excludes a character isn't in their pool at all. |
| `requires.target_type` | any of: humanoid, beast, construct | The defender must be one of these creature types. |
| `requires.self_size` | a smallest and a largest size (either may be empty) | The attacker's size must be within these (min and max both inclusive, either may be left empty): a stomp only the large can make, min large. |
| `requires.target_size` | a smallest and a largest size (either may be empty) | The defender's size must be within these (min and max both inclusive, either may be left empty). |
| `requires.target_vs_self` | one of: smaller, not_larger, same, not_smaller, larger | The defender's size against the attacker's: smaller, not_larger, same, not_smaller or larger (empty = any). Throws, drags, pushes, pins and holds already refuse anyone bigger than the attacker. |
| `requires.self_has` | any of the conditions | The attacker must have all of these conditions. |
| `requires.self_not` | any of the conditions | The attacker must have none of these. |
| `requires.target_has` | any of the conditions | The defender must have all of these (down: aim at someone at 0 HP; prone counts down and unconscious too). |
| `requires.target_not` | any of the conditions | The defender must have none of these. |
| `requires.target_has_any` | tag groups | The defender needs at least one group. Groups are separated by commas, conditions within a group joined with +: 'prone+dazed, unconscious'. |
| `requires.self_tags` | comma-separated words | The attacker must carry all of these tags (a fighter's or creature's `tags`: undead, armored, wolf...). Comma separated. |
| `requires.self_tags_any` | tag groups | The attacker needs at least one group of tags. Groups are separated by commas, tags within a group joined with +: 'undead+large, boss'. |
| `requires.target_tags` | comma-separated words | The defender must carry all of these tags. Comma separated. |
| `requires.target_tags_any` | tag groups | The defender needs at least one group of tags: 'undead+large, boss' = undead and large, or a boss. |
| `requires.self_tags_not` | comma-separated words | The attacker must carry none of these tags (a beast that won't bite its own: wolf). Comma separated. |
| `requires.target_tags_not` | comma-separated words | The defender must carry none of these tags (poison that does nothing to the undead: undead). Comma separated. |
| `requires.env_tag` | text | A scene tag that must be present (standard: wall, blinding, dark: a world's fight that starts at night; anything else must be passed with --env). |
| `requires.self_near` | comma-separated words | Map feature tags (wall, exit, tree...): the attacker stands on or next to a cell with every one of them. Comma separated; warned when no shipped map has the tag. |
| `requires.target_near` | comma-separated words | The same for the defender: next to every one of these features (wall_slam: wall). |
| `requires.holding_tag` | one of the conditions | The attacker must hold an object with this tag. |
| `requires.not_holding` | yes / no | The attacker's hands must be empty. |
| `requires.pack_tag` | one of the conditions | Something in the attacker's pack must have this tag (use_packed: consumable); the command names which item. |
| `requires.pack_not_empty` | yes / no | The attacker must carry something (draw). |
| `requires.clinched` | yes / no | The attacker must be in a clinch with someone. |
| `requires.not_clinched` | yes / no | The attacker must not be in a clinch. |
| `requires.not_in_reach` | yes / no | Nobody is within striking range or in a clinch with the attacker (flee). |
| `requires.target_pinned_by_self` | yes / no | The defender must be pinned by the attacker (pair with submissions). |
| `requires.target_holding` | yes / no | The defender must be holding something. |
| `requires.target_pins_someone` | yes / no | The defender is holding someone down (pin or submission). Implied by interrupt. |

### Stance

| Field | Kind | What it does |
| --- | --- | --- |
| `allow_prone` | yes / no | Usable while on the ground (prone, down). |
| `allow_pinned` | yes / no | Usable while pinned. |

<!-- end generated -->

## Step reference

Generated from the step registry by `uv run python docs/manual/generate.py`: every effect step type, what it does,
the lists it goes in and its fields (every step in `on_hit` or `on_crit` also takes `min_margin`).

<!-- generated: action-steps -->

### `damage`

Damage to the defender: the action's dice, or the held object's, plus a stat bonus (+2 on a crit).

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `dice` | dice (NdS) | Dice on a hit, 'NdS' (S in 4, 6, 8, 10, 12). Minimum 1 damage; +2 on a crit. With held: the dice used when nothing is held. |
| `stat` | a stat: STR, AGI, END, TEC, WIT, NRV | Adds (stat - 4) // 2 to the damage: +0 at 4-5, +1 at 6-7, -1 at 2-3. A single stat. |
| `held` | yes / no | Damage comes from the held object (its own damage, else its requirements, else light 1d6 / heavy 1d10). Heavy and margin 3 dazes, sharp makes them bleed. Needs requires.holding_tag. |
| `type` | one of: blunt, slashing, piercing, fire, poison, bleed, acid | The damage type: blunt, slashing, piercing, fire, poison, bleed or acid (empty: piercing for a ranged object, slashing for a sharp one or a hit that makes them bleed, else blunt). A held object's own type replaces it. |
| `also` | parts | Extra parts of other dice and types, {dice, type} each; the stat, the crit and the charge go on the first. A held object's own extra parts replace these. |

### `kill`

The defender dies outright, with no wound: no dice, no damage type, nothing resists it, no blood on the map.  The prose narrator tells it as the action's description has it, the body left whole.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `heal`

Hit points back for the targeted character (an ally), up to their maximum.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `dice` | dice (NdS) | Restores HP on a hit. Capped at max HP; a downed target pushed above 0 gets up but stays wounded. Keep it small (common help: 1d4). |

### `mend`

Wounds (knockdowns) taken off the targeted character, `wounded` dropped at none; once between two sleeps.

Goes in `on_hit`, `on_crit`; any action; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `wounds` | number | Knockdowns taken off (never below 0); `wounded` goes when none is left. Refused on someone with no knockdown, or mended since their last full sleep (the status key `mended`). |
| `check.stat` | a stat: STR, AGI, END, TEC, WIT, NRV | The actor's stat (d10 + stat, the roll 'mend_check'). |
| `check.dc` | number | Meeting it mends; below it nothing is mended. |

### `self_damage`

The actor loses hit points (never below 1).

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `hp` | number | The HP the actor loses (never below 1). |

### `catch_breath`

A self action: regain stamina.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `stamina` | number | Regain this + END // 4 stamina. Leaves them off balance if an opponent is in reach. |

### `condition`

A condition on the defender, or on the actor.

Goes in `on_hit`, `on_crit`, `on_miss`; any action.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `cond` | one of the conditions | The condition (dazed, prone, pinned, bleeding, ...). |
| `on` | one of: target, self | Who gets it: the defender (target), or the actor (self: the price of a miss, a stance). |
| `turns` | number | Overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding, burning and poison it sets that instance). List one twice for two instances. |

### `remove`

Conditions taken off the defender or the actor.

Goes in `on_hit`, `on_crit`; any action.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `conds` | any of the conditions | The conditions taken off. unconscious wakes the defender (dazed); compelled ends a compulsion; pinned on the actor releases the pin. |
| `on` | one of: target, self | From whom: the defender (target) or the actor (self). |

### `clinch`

The pair ends up in a clinch.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `unclinch`

Every grapple between the pair ends: they stand at striking range.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `slip_away`

The actor steps one cell out of reach (or stays put, out of the grip, when there is no room).

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `throw`

A throw: the grapple ends and the defender lands next to the thrower.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `close_in`

From 2 cells away the actor steps next to the defender before the roll.

Goes in `before`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `dash`

The action is the turn's movement: up to twice the speed, zone of control applies.

Goes in `before`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `disengage`

On a hit the actor gets away: up to the speed, free of the enemies next to them.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `push`

The defender is pushed straight away from the actor, stopping before a wall or someone else.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `cells` | number | How many cells the defender is pushed (shove: 1). |

### `drag`

A clinch action: the actor moves ahead and the defender follows into the cell behind, still clinched.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `cells` | number | How many cells the actor moves, to the chosen cell (drag: 2). |

### `flee`

On a hit the actor gets away and leaves the fight.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `jump`

A self action: the actor jumps to the aimed cell (the command's `aim`), spending the turn's movement.  On their level, within the speed left and agility's reach; two AGI checks (distance against 4 x length + 1, precision against 2 + 2 x length) say where they come down. The cells flown over apply nothing; open air under the landing falls. Aimed at open air it is a drop: no checks, a fall from there.

Goes in `before`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `disarm`

The defender drops what they hold (pair with requires.target_holding).

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `pick_up`

A self action: the actor picks up an object from the ground pool (or a new scene object).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `into` | one of: hand, pack | hand: the hands must be free (the default). pack: it goes into the pack whatever they hold, if it fits (not bulky, within 2 x STR + 2). |

### `stow`

A self action: what the actor holds goes into their pack, if it fits.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `draw`

A self action: the pack item the command names goes into the hand; what was held goes into the pack first.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `wear`

A self action: the pack item the command names, a piece of equipment, is put on (its slot must be free).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `take_off`

A self action: the worn piece the command names goes into the pack.

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `unlock`

A self action: the actor tries the lock of the container the command names (lock_check against its dc).  Met: the lock is gone for good. Missed: the actor can't open that lock (each fighter gets one try).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `loot`

A self action: the content the command names goes from an open container into the pack (as much as fits).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `put_in`

A self action: what the actor holds goes into the open container the command names (no capacity).

Goes in `on_hit`, `on_crit`; self actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `throw_held`

What the actor holds is thrown: it leaves the hand, hit or miss, and lies on the defender's cell.

Goes in `always`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |

### `break_held`

What the actor holds breaks on a hit when it is breakable.

Goes in `on_hit`, `on_crit`; opponent and area actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |

### `use_held`

The held consumable is used (its `use`): on the actor in a self action, on the defender otherwise.

Goes in `on_hit`, `on_crit`; opponent and self actions; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `from` | one of: hand, pack | hand: the held object (the default). pack: the pack item the command names (`item`), the hand untouched. |

### `submission`

A hold: each hit adds 1 to the defender's progress; at lock_at they are locked.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `lock_at` | number | Hits needed to lock it (default 2). |
| `escape_penalty` | number | To-hit penalty (0-6) on the defender's escape moves (any action that removes pinned) while locked. |
| `hold.stamina` | number | Stamina the locked defender loses at the end of each of their turns. |
| `hold.damage` | dice (NdS) | Damage the locked defender takes at the end of each of their turns (can down them). |
| `hold.damage_type` | one of: blunt, slashing, piercing, fire, poison, bleed, acid | The damage type: blunt, slashing, piercing, fire, poison, bleed or acid (empty: blunt). |
| `hold.damage_also` | parts | Extra parts of other dice and types, {dice, type} each; the stat, the crit and the charge go on the first. |
| `hold.conditions` | condition rows | Conditions the locked defender gets at the end of each of their turns. One entry per condition. 'min_margin' asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding, burning and poison it sets that instance). List one twice for two instances. |
| `pass_out.at` | number | From this hit on (at least lock_at), each hit forces a check: d10 + the check stat against dc + (progress - at). A fail knocks them unconscious. |
| `pass_out.turns` | number | How many of their own turns they stay unconscious (default 3). |
| `pass_out.check` | a stat: STR, AGI, END, TEC, WIT, NRV | Stat for the pass-out check (default END). |
| `pass_out.dc` | number | Difficulty of the pass-out check (default 10). |
| `yield_check` | yes / no | One nerve check (d10 + NRV against 8) the moment the lock closes; a fail makes them want to yield. |

### `break_holds`

The defender is holding someone down: everyone they hold is released.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `range` | one of: apart, striking, clinch | Distance between the holder and each released character (clinch breaks the hold but keeps the grapple). |

### `compel`

A mind game: the defender may only use the given kind of action on their next turns.

Goes in `on_hit`, `on_crit`; opponent actions only; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `min_margin` | number | The roll's margin needed for the step to apply (on_hit and on_crit); with no roll it applies. |
| `category` | any of: strike, grapple, movement, defense, dirty, improvised, recovery | Categories the defender may use. |
| `actions` | comma-separated words | Action ids the defender may use (close_in, back_off). |
| `target` | one of: free, actor, choose | free: any target. actor: must go after the compeller (provoking). choose: the compeller names who, when acting (never the defender). |
| `turns` | number | How many of the defender's turns it lasts (1-5). The first is always obeyed, so N turns give N-1 resist checks. |
| `fallback` | one of: free, skip | When nothing they are compelled to do is legal: free = act normally that turn, skip = lose it. |
| `resist.stat` | a stat, or `A\\|B` for the better of two | End of each compelled turn but the last: d10 + this stat against dc shakes it off (default NRV). |
| `resist.dc` | number | Difficulty to shake it off (default 8). A low dc makes a long duration fair. |
| `broken_by_damage` | number | A hit of this much damage snaps them out of it (empty = never). |

### `spill`

A spill (spills): every floor cell of the area coated, hit or miss, hurting whoever enters it for a while.

Goes in `always`; any action; at most once.

| Field | Kind | What it does |
| --- | --- | --- |
| `kind` | one of: acid | What is spilled: acid (eats at whoever steps in it). |
| `turns` | number | How many of the actor's own turns it lasts (1-20); once they are gone or dead, it dries a turn at the end of everyone's turn. Dried acid leaves an etch on the floor. |
| `check.stat` | a stat: STR, AGI, END, TEC, WIT, NRV | The actor's stat (d10 + stat, the roll 'mend_check'). |
| `check.dc` | number | Meeting it mends; below it nothing is mended. |
| `damage` | dice (NdS) | The damage of a failed check, 'NdS', through immunity and resistance. |
| `damage_type` | one of: blunt, slashing, piercing, fire, poison, bleed, acid | The damage type: blunt, slashing, piercing, fire, poison, bleed or acid (empty: acid). |
| `damage_also` | parts | Extra parts of other dice and types, {dice, type} each; the stat, the crit and the charge go on the first. |

<!-- end generated -->
