# Objects

Bottles, chairs, pipes, knives, a katana, ninja tools (shuriken, kunai, a smoke bomb, a blowgun, a garrote wire), a pistol: anything a fighter can pick up, swing, throw or shoot, and supplies they use up (a bandage, painkillers, a hip flask). The
ready-made ones live in `data/settings/base/common/objects/`; `uv run fights-resolve objects` lists them.

## An object

```json
{"name": "katana", "tags": ["sharp", "swingable"], "requires": {"TEC": 6}, "damage": "3d8", "damage_stat": "TEC"}
```

- `name` (unique across `data/settings/base/common/objects/`, any case) and `tags`, which say what can be done with it:
  - `swingable`: **swing held object**; `throwable`: **throw held object** (up to 6 cells); `ranged`: **shoot**;
  - `sharp`: **stab with held object**, and it makes the target bleed;
  - `breakable`: smashed by a hit that breaks things (a bottle over a head); with gore on, its bits lie where it
    broke, in its `debris` colour (`#rrggbb`) when it has one ([The map](map.md#gore));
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
- `precision`: -5 to 5, added to the precision check of a burst made with it in hand (a scoped launcher +2, a crude
  tube -1): where a shell aimed far off lands ([Actions](actions.md#area-actions)).

The ready-made fire, water and poison objects are the **torch**, the **molotov** (tagged `molotov`: **throw a
firebomb** hurls it, and it is used up when it hits; a miss leaves it whole on their cell), the **water bucket** and
the **poisoned dagger** ([Rules](rules.md#conditions)). Modern City adds military ones in its own
`common/objects/military.json`: the **rifle** (worse at a distance and in a clinch), the **sniper rifle** (tagged
`scoped`, better far off, poor up close) and the **mortar tube** (tagged `mortar`), the soldiers' weapons
([Creatures](creatures.md)).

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
| first aid kit | 3 | tends one wound (a knockdown; `wounded` goes with the last) and ends bleeding |
| field dressing | 1 | heals 2d4 and ends bleeding, but slows |
| painkillers | 1 | heals 2d4 |
| antidote | 1 | ends poisoned (breakable, throwable) |
| smelling salts | 2 | ends dazed, rattled and unconscious: nothing else clears your head |
| hip flask | 3 | 3 stamina a sip (throwable) |
| moonshine | 1 | 6 stamina, poisons unless an END check meets 9 (breakable, throwable) |
| adrenaline shot | 1 | 4 stamina and hastened, costs 2 HP |

A `use` can also `mend`: the wounds (knockdowns) it takes off, as the [`mend` step](actions.md#mend) does, once per
person between two full sleeps. A mending object with nothing it can do (no wound, or mended already, and nothing else
in its `use` that helps) is refused, and no use is spent.

## Inventory

Besides what is in their hand, a person carries a **pack**: a belt pouch, pockets, a bag. It holds whole objects, in
the order they went in, and a sheet can start a fight with some (`starting_status.pack`). Beasts and machines carry
none.

- **Weight and capacity.** An object weighs its `weight` when it has one; else 1 if it is light, 8 if it is heavy,
  else 1 + its STR requirement, at least 2 (a pocket knife 1, a kitchen knife or a katana 2, a baseball bat 5, a big
  stone 6, a dumbbell 8). The pack holds up to **2 × STR + 2**; what is in the hand doesn't count. The limit is hard:
  putting something away past it is refused, naming the weights ("no room for baseball bat (5): pack 7/10").
- **Bulky things** (tag `bulky`: a chair, a bar stool, a water bucket, a big stone, a pool cue, a basketball) can be
  held and swung but never put in a pack, whatever they weigh ("chair is too bulky to stow").

The pack's actions, for people only:

| Action | Cost | What it does |
| --- | --- | --- |
| **put it away** (`stow`) | 1 | what they hold goes into the pack |
| **draw from the pack** (`draw`) | 1 | the chosen item goes into the hand; what they held goes into the pack in the same move (refused when it doesn't fit) |
| **grab and stash** (`stash`) | 1 | an object on or next to their cell goes straight into the pack, whatever they hold (not in a clinch) |
| **use from the pack** (`use_packed`) | 2 | a consumable from the pack, used on themselves: the hand stays as it is |
| **use it on them, from the pack** (`use_packed_on`) | 3 | the same on someone next to them (striking or clinch distance, no roll) |

Drawing and putting away work in a clinch (a hand to the belt); none of them works while prone. Throwing and shooting
use only what is in hand: draw first. Using something from the pack costs one more than from the hand, and its uses
left are kept in the pack ("bandage ×2"); used up, it is gone from it.

Going down, passing out or going prone drops only what is in hand: the pack stays with them. Dying drops everything:
the pack spills on the cell where they fell ("Aida's things spill on the floor"), where anyone can pick it up. A
fighter who flees keeps the pack.

The fight screen shows the pack after what they hold ("pack: bandage ×2, kitchen knife · 3/10": the load against the
capacity), and for **draw** and **use from the pack** the object line under the actions lists the pack instead of the
ground (`o` steps through it; what the action can't take is dimmed). The AI draws a better weapon when it has one in
the pack (not a worse one), stashes what is worth keeping, and uses a bandage from the belt while keeping its bat in
hand. On the command line `--item N` or `--item NAME` names the pack item ([The command line](command-line.md)).

### Stacks and money

An object tagged `stackable` is a pile of the same thing: money, bolts, a stack of bandages. It carries a `count`
(empty: 1) and a `bundle`, how many of it weigh as one (empty: 1): a stack weighs its weight × count / bundle, rounded
up. Two stacks that are the same but for their count merge into one wherever one is added to the other: in a pack, on
a cell of the ground, in a container. Picking a stack up into the hand takes all of it; stashing or looting it into
the pack takes as much as fits and leaves the rest where it was, with its count lowered ("Aida grabs 20 bolts and
stashes them").

**Money** is the common object `money` (`light`, `stackable`, `money`, weight 1, bundle 100: a hundred weigh 1). It is
carried in the pack like anything else; a sheet or a creature starts with some by putting it in its starting pack
(`"count": 40`). Screens name it by its count and the setting's [currency](settings.md#settingjson) ("37 dollars",
"1 dollar"); the narrator never says a number: "a dollar", "a few dollars" (2 to 9), "some dollars" (10 to 99), "a fat
roll of dollars" (100 or more): "Aida Grassi picks up some dollars." A setting may hide `money` and define its own
object tagged `money` (gold pieces with another bundle).

Money changes hands by being picked up and by [trading](#value-and-trade): a fighter who dies drops their pack on
their cell, money merging with any already there; one who is only down keeps it. Nobody frisks or robs a living
fighter. The AI never values money: in a fight it never picks it up, and it never trades.

### Value and trade

An object's `value` is what it is worth in the setting's currency, a whole number, per unit of a stack (three bandages
at 4 are worth 12). An object without one is worthless. Money has no value: it is what values are counted in (the
checks refuse a `value` on an object tagged `money`). Every common object of `base` has one, except money and the
containers; `modern-city` reads the same numbers as dollars.

A party fighter **trades** in a [peaceful place](worlds.md#peaceful-places) (`B`) with a companion or with someone
who isn't hostile next to them, and on the [world map](worlds.md#the-world-screen) (`B`) with a companion. The trade
panel shows the two inventories side by side, each side's held object and pack (worn gear is taken off first), each
item with its price, and each side's money on top. Moving an item (the arrow towards the other column, or space) puts
it into the other side's pack; part of a stack asks how many. Between companions everything is free: that is giving,
and money moves like any stack. With anyone else, taking an item pays its value to them and giving one is paid its
value by them, from the payer's own money (pack first, then hand); money itself moves only as payment. An item is
greyed out, and the panel says why, when its payer can't afford it ("can't afford: 8 dollars, Aida Grassi has 5
dollars"), when it doesn't fit the receiver's pack ("no room: pack 10/10"; a bulky object never fits), or when it is
worthless on someone else's side ("not for sale": it can be given to them, never taken). Enter closes the panel and
settles the trade; Escape puts everything back.

![The trade panel: Aida Grassi buying a hip flask at the Lantern](images/trade.png)

## Containers and locks

An object tagged `container` holds others (`contents`, a list of objects, possibly empty): a till, a locker. It lies on
the ground like any object but is never picked up, stashed or thrown ("the till stays where it is"), and it is never
breakable or throwable, nor has a use or a wear. It may have a **lock** (`{"stat": "TEC|STR", "dc": 9}`). Three
common actions work on a container on or next to the fighter's cell, for people not in a clinch, cost 1:

| Action | What it does |
| --- | --- |
| **try the lock** (`unlock`) | rolls `lock_check`, d10 + the lock's stat (the higher of `A|B`), against its dc: met, the lock is gone for good ("Aida gets the till open"); missed, the lock holds and that fighter can't open it ("The till's lock holds against Aida"): each fighter gets one try, someone else may try |
| **take from it** (`loot`) | the chosen thing goes from an open container into the pack, as much of a stack as fits ("Aida takes some dollars from the till"); refused on a locked one ("the locker is locked") |
| **put it in** (`put_in`) | what they hold goes into an open container (a stack merges); containers have no capacity |

The common objects have a `till` (lock TEC|STR 7) and a `locker` (lock TEC|STR 9), both empty. A scenario's object
can have its own `contents`, `lock` and `count` over the common one's (`{"name": "till", "at": [14, 4], "contents":
[...]}`). The container remembers who failed its lock (`tried`), and since it lies on the ground a peaceful place
remembers it between visits: a looted till stays empty, an opened locker stays open. The AI never tries a lock, loots
or puts anything in a container.

On the fight screen the object line of **try the lock** and **put it in** says "Container" and lists the containers
in reach ("till (locked)"); for **take from it** it says "Take" and lists what each open one holds ("till: 80
dollars"). On the command line `--object NAME` names the container and `--content N` what to take from it.

## Equipment

Some things work by being worn: a helmet, a leather jacket, a gas mask, brass knuckles. An object tagged
`equipment` has a **`wear`**: where it goes and what it does while worn. A sheet can start a fight wearing some
(`starting_status.worn`), and a fighter puts a piece on from the pack during the fight.

- **The slot** (`slot`): `head`, `body`, `hands` and `feet` take one piece each, `accessory` two.
- **Stats** (`stats`, -3 to +3): every rule reads the stats with the bonuses: the rolls, the damage bonus, the checks,
  the speed and the pack's capacity. A kevlar vest's AGI -1 makes its wearer slower to dodge. Max HP and stamina
  don't change.
- **Resistant** (`resistant`, a list of damage types): that type's damage is halved, rounded down, at least 1, from
  any source ([Damage types](rules.md#damage-types)). A kevlar vest is resistant to piercing. Pieces don't stack.
- **Roll mods** (`mods.attack`, `mods.defense`, -3 to +3): a term by the action's category, `shot` (an action from 2
  or more cells away) or `all`, named after the piece in the roll ("brass knuckles +1"), like cover or a stance.
- **Immunity** (`immune`): conditions it stops outright ("the gas mask keeps Bruno from being poisoned"), whatever
  gives them: a hit, a held weapon, a drink, a hold, a cell, a fire spreading; and damage types it reduces to nothing,
  which also stops the condition that deals them (`fire`: burning). Down, wounded, pinned and compelled are never
  stopped.
- **Resistance** (`resist`): conditions the wearer rolls against, d10 + the stat meeting the dc
  (`{"cond": "dazed", "check": {"stat": "END", "dc": 8}}`); passed, the condition is shrugged off.

An object has a `use` or a `wear`, never both. Worn pieces weigh in the pack's load with the pack (a leather jacket
and a helmet: 5 of the 2 × STR + 2), so putting one on or taking it off never changes the load.

| Action | Cost | What it does |
| --- | --- | --- |
| **put it on** (`wear`) | 2 | a piece from the pack goes on, into its slot ("take off the gas mask first" when it is taken) |
| **take it off** (`take_off`) | 2 | a worn piece goes into the pack |

Both are for people, not in a clinch and not while prone. Going down, passing out, going prone or being disarmed
keeps what is worn; dying drops it on the cell with the pack ("Aida's things spill on the floor"). In a campaign the
worn gear goes on to the next step with the pack.

The common pieces:

| Piece | Slot | Weight | While worn |
| --- | --- | --- | --- |
| leather jacket | body | 3 | defense +1 for strikes |
| kevlar vest | body | 5 | resistant to piercing; AGI -1 |
| motorcycle helmet | head | 2 | defense +1 for strikes; resists dazed (END, dc 8) |
| gas mask | head | 1 | stops poisoned and blinded; WIT -1 |
| work gloves | hands | 1 | attack +1 for grapples |
| brass knuckles | hands | 1 | attack +1 for strikes |
| steel-toe boots | feet | 3 | resists slowed (STR, dc 7) |
| lucky charm | accessory | 1 | NRV +1 |

The fight screen shows what someone wears after their pack ("wearing: motorcycle helmet, leather jacket"); for
**put it on** the object line lists the equipment in the pack (a piece whose slot is taken dimmed), for **take it
off** what they wear. The AI reckons with gear through the rules it already asks (the roll terms, the damage after resistance,
the conditions that get through), puts on a piece from its pack when no enemy is within reach, and never takes one
off. On the command line `--item` names the piece, in the pack for `wear` and among the worn gear for `take_off`.

## Adding objects

To add or change objects for every scene, use the editor: the **Objects** group lists them, highlighting one opens
its form (every field below, with help), New asks for a name and a file, Copy makes "<name> copy", Delete removes it
on the next save. Saving writes the file and copies it into the `brawl-character` skill's
`references/common_objects/` so the skill knows them. Scenarios name objects by name, so a rename or a delete shows
in their checks. ([The editor](editor.md#objects); by hand: edit or add files in `data/settings/base/common/objects/`, any file name,
each with an `objects` list, and copy the folder into the skill's references, the tests check the two match.)

## The ground

Every fight has a ground: the objects lying on cells of its map. A fighter drops what they hold where they stand when
they are knocked down, made prone, disarmed, knocked out or killed; a thrown object lands on the target's cell; a
broken one is gone. Objects never block a cell.

To pick one up, a fighter with empty hands and not clinched uses **grab an object** on or next to its cell. On the fight
screen the object line under the actions lists what is in reach after the move, and `o` steps through it. `O` puts a
fresh common object on the ground.

A scenario can lay objects on its map (`objects` with a name and a cell), and a sheet can start a fight holding one
(`starting_status.holding`) and carrying more (`starting_status.pack`, see [Inventory](#inventory)).

On the command line ([The command line](command-line.md)):

```bash
uv run fights-resolve spawn "baseball bat" -n 2 --at 4,4      # two bats on the ground of the CLI fight
uv run fights-resolve pool                                     # what lies on the ground
uv run fights-resolve act "Aida Grassi" pick_up --object "baseball bat"
uv run fights-resolve act "Aida Grassi" pick_up --object '{"name": "beer bottle", "tags": ["light", "throwable", "swingable", "breakable"]}'
```

(Any fighter does, by name or by sheet file.) `--object` takes a name from the ground, or a new object as JSON.

```bash
uv run fights-resolve act "Aida Grassi" stash --object "bandage"          # into the pack, the bat still in hand
uv run fights-resolve act "Aida Grassi" draw --item "kitchen knife"        # out of the pack, the bat put away
uv run fights-resolve act "Aida Grassi" use_packed --item 0                # the pack's first item, used
```

## Field reference

Generated from the editor's object form by `uv run python docs/manual/generate.py`.

<!-- generated: object-fields -->

### Object

| Field | Kind | What it does |
| --- | --- | --- |
| `name` | text | What it is called: in the narrator's words, the fight's ground list and a scenario's objects (by name, any case). Two objects can't share a name. |
| `tags` | comma-separated words | What it is, comma separated: light (one hand, quick), heavy (two hands, slow, dazes on a big hit), swingable (a club), throwable, breakable (breaks on a hit), sharp (makes them bleed), ranged (shot, not swung), consumable (used up: needs a Use), bulky (held but never put in a pack: a chair, a pool cue), equipment (worn: needs a Wear), stackable (a count of them: money, bolts), container (holds Contents, lies on the ground: a till, a locker), money (what the purse counts). Actions ask for them (requires.holding_tag). |
| `requires` | stat minimums | Stats needed to pick it up at all (empty = anyone): a hard gate, an engine block for a heavy thing. |
| `damage` | dice (NdS) | Its own dice when swung (d4 to d12); thrown it is one die step lower. Empty: from its highest requirement (up to 1: 1d4, 3: 1d6, 5: 1d8, more: 1d10), else its tags (heavy 1d10, else 1d6). |
| `damage_type` | one of: blunt, slashing, piercing, fire, poison, bleed, acid | Its damage type (empty: piercing if ranged, slashing if sharp or it bleeds, else blunt). |
| `damage_also` | parts | Extra parts of other types, plain dice each (1d4 fire, 1d6 poison); bonuses go on the first. |
| `damage_stat` | a stat, or `A\\|B` for the better of two | The stat whose bonus, (stat - 4) // 2, it adds instead of the action's; 'A\|B' for the better of two. |
| `bleeds` | yes / no | Ticked: a hit makes the target bleed (sharp objects always do). |
| `debris` | text | The colour of the bits a breakable one leaves on the floor when it breaks, '#rrggbb' (blank: grey-green glass). Drawn only in the browser, with gore on: it changes no rule. |
| `inflicts` | condition rows | The conditions a hit with it gives, after the action's own (a torch burns, a bucket soaks). One row per condition. 'margin' (min_margin) asks for a better roll before it applies; 'turns' overrides how many of the owner's turns it lasts (ignored by conditions that last until removed, like prone or pinned; for bleeding, burning and poison it sets that instance). List one twice for two instances. |
| `precision` | number | Added to the precision check of an area aimed at a cell made with it in hand (-5 to 5): a scoped rifle +2, a crude tube -1. Empty: 0. |
| `range_mod` | to-hit per distance | A ranged object's to-hit change by distance, -10..3: apart, striking, clinch, and far for 6 cells or more; empty = none. |
| `uses` | number | A consumable: how many times it can be used (empty = once); the last use leaves the hand empty. |
| `weight` | number | How much it weighs in a pack (at least 1); a pack holds 2 x STR + 2. Empty: derived, shown in the box (light 1, heavy 8, else 1 + its STR requirement, at least 2). |
| `count` | number | A stack (tag stackable): how many there are (empty = 1). Equal stacks merge in a pack, on a cell and in a container. |
| `bundle` | number | A stack: how many weigh as one (empty = 1); a stack weighs its weight times count / bundle, rounded up (money: a hundred weigh 1). |
| `value` | number | What it is worth in the setting's currency, per unit of a stack (0 or more). A trade with someone outside the party pays it; empty: worthless (it can be given, and on someone else's side it is not for sale). Money has none. |

### Container

| Field | Kind | What it does |
| --- | --- | --- |
| `contents` | object names | A container (tag container): what it holds, common objects by name, comma separated (money, bandage); a personal object already in it is kept by its name. Empty: nothing in it. |
| lock stat (`lock.stat`) | a stat, or `A\\|B` for the better of two | A container's lock: the stat a fighter rolls with to open it (d10 + stat); 'A\|B' for the better of two. Empty: no lock. |
| lock dc (`lock.dc`) | number | The lock's dc: meeting it opens the lock for good; each fighter gets one try (a till 7, a locker 9). |

### Use

| Field | Kind | What it does |
| --- | --- | --- |
| `use.heal` | dice (NdS) | A consumable (tag consumable): dice of HP back for whoever it is used on, capped at max HP; it lifts a downed fighter back up. The rows of Use together are what using it does; all empty = no use. |
| `use.stamina` | number | Stamina back (capped at the maximum); a negative number takes stamina (to 0 at the least). |
| `use.remove` | any of the conditions | Conditions it ends (bleeding, poisoned, dazed, unconscious wakes them, ...). |
| `use.gives` | condition rows with a check | Conditions it gives, good or bad (hastened, slowed, poisoned): 'turns' overrides how long it lasts; a check (a stat and a dc: d10 + the stat meeting the dc) avoids that one. |
| `use.hurt` | hurt | HP it costs whoever it is used on (never below 1); with a stat and a dc, a check that avoids it. |
| `use.mend` | number | Wounds (knockdowns) it takes off, `wounded` gone at none: once per person between two full sleeps (mended); with nothing else it can do, it is refused on someone with no wound or mended already. |

### Wear

| Field | Kind | What it does |
| --- | --- | --- |
| `wear.slot` | one of: head, body, hands, feet, accessory | A piece of equipment (tag equipment): where it is worn, head, body, hands, feet (one piece each) or accessory (two). Empty removes the whole Wear. The other rows are what wearing it does (one at least). |
| `wear.stats` | a number per: STR, AGI, END, TEC, WIT, NRV | Bonuses or penalties to the wearer's stats, -3 to +3 (a kevlar vest: AGI -1); every rule reads them. |
| `wear.resistant` | any of: blunt, slashing, piercing, fire, poison, bleed, acid | Damage types halved, rounded down and at least 1; more than one source doesn't halve twice. A kevlar vest: piercing. |
| `wear.mods.attack` | a number per: strike, grapple, movement, defense, dirty, improvised, recovery, shot, all | To-hit terms by the action's category, shot (from 2 or more cells) or all, -3 to +3, named after the piece in the roll (brass knuckles: strike +1). |
| `wear.mods.defense` | a number per: strike, grapple, movement, defense, dirty, improvised, recovery, shot, all | Defense terms against an action of the category, shot or all, -3 to +3, named after the piece. |
| `wear.immune` | any of the conditions | Conditions it stops outright (a gas mask: poisoned, blinded), the log naming the piece, and damage types it reduces to nothing (fire also stops burning). |
| `wear.resist` | condition rows with a check | Conditions it lets the wearer resist: a stat and a dc each (the roll gear_check, d10 + the stat meeting the dc keeps it off); leave turns empty. |

<!-- end generated -->
