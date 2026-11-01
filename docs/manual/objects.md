# Objects

Bottles, chairs, pipes, knives, a katana, ninja tools (shuriken, kunai, a smoke bomb, a blowgun, a garrote wire), a pistol: anything a fighter can pick up, swing, throw or shoot, and supplies they use up (a bandage, painkillers, a hip flask). The
ready-made ones live in `data/common/objects/`; `uv run fights-resolve objects` lists them.

## An object

```json
{"name": "katana", "tags": ["sharp", "swingable"], "requires": {"TEC": 6}, "damage": "3d8", "damage_stat": "TEC"}
```

- `name` (unique across `data/common/objects/`, any case) and `tags`, which say what can be done with it:
  - `swingable`: **swing held object**; `throwable`: **throw held object** (up to 6 cells); `ranged`: **shoot**;
  - `sharp`: **stab with held object**, and it makes the target bleed;
  - `breakable`: smashed by a hit that breaks things (a bottle over a head);
  - `light`, `heavy`: for the damage when it has none of its own;
  - `consumable`: it has a `use` and is used up (see [Consumables](#consumables)).
- `requires`: the stats needed to pick it up (`{"STR": 7}`), all of them.
- How actions use it: a `pick_up` step takes one from the ground, a `damage` step with `held: true` swings or shoots
  it, `throw_held` (in `always`) throws it hit or miss, `break_held` smashes a breakable one on a hit
  ([Actions](actions.md)).
- `damage`: its dice when swung. A throw does one die step less (d8 becomes d6). Without `damage`, the dice come
  from its highest requirement (up to 1: 1d4, up to 3: 1d6, up to 5: 1d8, more: 1d10), or from its tags (`heavy`
  1d10, else 1d6).
- `damage_stat`: the stat whose bonus it adds instead of the action's (`"STR|TEC"` for the better).
- `bleeds`: `true` makes a hit bleed without being sharp (a bullet).
- `inflicts`: the conditions a hit with it gives, each a name or `{"cond": "burning", "min_margin": 2, "turns": 3}`
  (a torch burns on a hit by 2 or more, a bucket soaks, a poisoned dagger poisons on a hit by 2 or more); they come
  after the action's own.
- `range_mod`: a ranged weapon's to-hit by distance, `{"striking": -2, "clinch": -5}`, with `far` for 6 cells or more.

The ready-made fire, water and poison objects are the **torch**, the **molotov** (tagged `molotov`: **throw a
firebomb** hurls it, and it is used up when it hits; a miss leaves it whole on their cell), the **water bucket** and
the **poisoned dagger** ([Rules](rules.md#conditions)).

A heavy object (tagged `heavy`, or needing STR 5 or more) dazes on a hit with a margin of 3 or more, unless it is
ranged. A ranged weapon is fired with **shoot**: TEC against AGI, cost 1, any distance in sight, ammunition unlimited.

## Consumables

A consumable is an object you use up: on yourself with **use what's in hand** (`use_item`: cost 1, no roll) or on
someone next to you with **use it on them** (`use_item_on`: striking or clinch distance, cost 2, no roll; it works on
someone down or out cold, who can only be helped this way). Only people use them (not beasts), and not while prone:
get up first. It is tagged `consumable` and says what using it does in `use`, good and bad together:

```json
{"name": "moonshine", "tags": ["light", "throwable", "breakable", "consumable"],
 "use": {"stamina": 6, "gives": [{"cond": "poisoned", "check": {"stat": "END", "dc": 9}}]}}
```

- `heal`: dice of HP back, up to their maximum; it gets someone who is down back on their feet, as **help them up**
  does (wounds and all).
- `stamina`: stamina back, up to their maximum; a negative number takes stamina (to 0 at the least).
- `remove`: the conditions it ends (bleeding, poisoned, dazed; `unconscious` wakes them, and the salts then clear the
  grogginess too).
- `gives`: the conditions it gives, good (hastened) or bad (slowed, poisoned), each a name or
  `{"cond": "slowed", "turns": 2, "check": {...}}`.
- `hurt`: the HP it costs, never below 1 (it can't down or kill whoever takes it), a number or `{"hp": 2, "check":
  {...}}`.
- A downside (a `gives` entry, `hurt`) may carry a `check`, `{"stat": "END", "dc": 9}`: the person it is used on rolls
  d10 + the stat (`"STR|END"` takes the higher), and meeting the dc avoids that one. The narrator tells a pass as
  "Bruno shrugs off the moonshine".
- `uses`: how many times it can be used (absent: once). Each use takes one off; the last one leaves the hand empty (it
  is gone, not dropped). Dropped, thrown or knocked out of the hand, it keeps the uses it has left.

The benefits come first, in that order, then the downsides, so a field dressing heals and then slows. Otherwise a
consumable is an ordinary object: it lies on the ground, is picked up, a sheet can start with one, and a moonshine
bottle can still be thrown and breaks. The fight screen shows the uses left beside it ("bandage ×2"), and the details
of the two actions say what it does. The AI uses one when it is worth it: painkillers when it is hurt, a drink when
it is out of breath and sturdy enough for it, never smelling salts on an enemy.

The ready-made consumables:

| Object | Uses | What it does |
| --- | --- | --- |
| bandage | 2 | ends bleeding |
| field dressing | 1 | heals 2d4 and ends bleeding, but slows |
| painkillers | 1 | heals 2d4 |
| antidote | 1 | ends poisoned (breakable, throwable) |
| smelling salts | 2 | ends dazed, rattled and unconscious: nothing else clears your head |
| hip flask | 3 | 3 stamina a sip (throwable) |
| moonshine | 1 | 6 stamina, poisons unless an END check meets 9 (breakable, throwable) |
| adrenaline shot | 1 | 4 stamina and hastened, costs 2 HP |

## Adding objects

To add or change objects for every scene, use the editor: the **Objects** group lists them, highlighting one opens
its form (every field below, with help), New asks for a name and a file, Copy makes "<name> copy", Delete removes it
on the next save. Saving writes the file and copies it into the `brawl-character` skill's
`references/common_objects/` so the skill knows them. Scenarios name objects by name, so a rename or a delete shows
in their checks. ([The editor](editor.md#objects); by hand: edit or add files in `data/common/objects/`, any file name,
each with an `objects` list, and copy the folder into the skill's references, the tests check the two match.)

## The ground

Every fight has a ground: the objects lying on cells of its map. A fighter drops what they hold where they stand when
they are knocked down, made prone, disarmed, knocked out or killed; a thrown object lands on the target's cell; a
broken one is gone. Objects never block a cell.

To pick one up, a fighter with empty hands and not clinched uses **grab an object** on or next to its cell. On the fight
screen the object line under the actions lists what is in reach after the move, and `o` steps through it. `n` puts a
fresh common object on the ground.

A scenario can lay objects on its map (`objects` with a name and a cell), and a sheet can start a fight holding one
(`starting_status.holding`).

On the command line ([The command line](command-line.md)):

```bash
uv run fights-resolve spawn "baseball bat" -n 2 --at 4,4      # two bats on the ground of the CLI fight
uv run fights-resolve pool                                     # what lies on the ground
uv run fights-resolve act "Aida Grassi" pick_up --object "baseball bat"
uv run fights-resolve act "Aida Grassi" pick_up --object '{"name": "beer bottle", "tags": ["light", "throwable", "swingable", "breakable"]}'
```

(Any fighter does, by name or by sheet file.) `--object` takes a name from the ground, or a new object as JSON.

## Field reference

Generated from the editor's object form by `uv run python docs/manual/generate.py`.

<!-- generated: object-fields -->

### Object

| Field | Kind | What it does |
| --- | --- | --- |
| `name` | text | What it is called: in the narrator's words, the fight's ground list and a scenario's objects (by name, any case). Two objects can't share a name. |
| `tags` | comma-separated words | What it is, comma separated: light (one hand, quick), heavy (two hands, slow, dazes on a big hit), swingable (a club), throwable, breakable (breaks on a hit), sharp (makes them bleed), ranged (shot, not swung), consumable (used up: needs a Use). Actions ask for them (requires.holding_tag). |
| `requires` | stat minimums | Stats needed to pick it up at all (empty = anyone): a hard gate, an engine block for a heavy thing. |
| `damage` | dice (NdS) | Its own dice when swung (d4 to d12); thrown it is one die step lower. Empty: from its highest requirement (up to 1: 1d4, 3: 1d6, 5: 1d8, more: 1d10), else its tags (heavy 1d10, else 1d6). |
| `damage_stat` | a stat, or `A\\|B` for the better of two | The stat whose bonus, (stat - 4) // 2, it adds instead of the action's; 'A\|B' for the better of two. |
| `bleeds` | yes / no | Ticked: a hit makes the target bleed (sharp objects always do). |
| `inflicts` | condition rows | The conditions a hit with it gives, after the action's own (a torch burns, a bucket soaks). One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding, burning and poison it sets that instance). List one twice for two instances. |
| `range_mod` | to-hit per distance | A ranged object's to-hit change by distance, -10..3: apart, striking, clinch, and far for 6 cells or more; empty = none. |
| `uses` | number | A consumable: how many times it can be used (empty = once); the last use leaves the hand empty. |

### Use

| Field | Kind | What it does |
| --- | --- | --- |
| `use.heal` | dice (NdS) | A consumable (tag consumable): dice of HP back for whoever it is used on, capped at max HP; it lifts a downed fighter back up. The rows of Use together are what using it does; all empty = no use. |
| `use.stamina` | number | Stamina back (capped at the maximum); a negative number takes stamina (to 0 at the least). |
| `use.remove` | any of the conditions | Conditions it ends (bleeding, poisoned, dazed, unconscious wakes them, ...). |
| `use.gives` | gives | Conditions it gives, good or bad (hastened, slowed, poisoned): 'turns' overrides how long it lasts; a check (a stat and a dc: d10 + the stat meeting the dc) avoids that one. |
| `use.hurt` | hurt | HP it costs whoever it is used on (never below 1); with a stat and a dc, a check that avoids it. |

<!-- end generated -->
