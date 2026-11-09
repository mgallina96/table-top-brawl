# objects Specification

## Purpose

Things characters pick up, swing, throw, shoot and drop: the object record, the shared pool of objects on the ground,
how much damage a held object does, and the common object templates a scene can spawn.
## Requirements
### Requirement: Object record

An object SHALL be `{name, tags}` plus the optional `requires` (stats needed to pick it up, 1–10 each), `damage` (dice
from d4 to d12), `damage_stat` (a stat or "A|B"), `bleeds` (true/false), `inflicts` (a list of conditions a hit gives, each a name or
`{cond, min_margin, turns}`), `range_mod` (a to-hit modifier per distance,
−10 to +3), `use` (what using it does, at least one of: `heal` dice; `stamina` a non-zero number, negative taking
stamina; `remove` a list of conditions; `gives` a list of conditions, each a name or `{cond, turns, check}`; `hurt`
the HP it costs, a number of at least 1 or `{hp, check}`; a `check` is `{stat, dc}`) and `uses` (how many times it can
be used, at least 1, absent meaning 1) and `weight` (at least 1; absent, it is derived: inventory, Weight and
capacity) and `wear` (what wearing it does: its `slot` and at least one effect, equipment, Equipment pieces). An
object with `use` SHALL carry the tag `consumable`, and the tag
`consumable` or a `uses` SHALL need a `use`. An object with `wear` SHALL carry the tag `equipment`, the tag
`equipment` SHALL need a `wear`, and an object SHALL not have both `use` and `wear`. The same record SHALL be used on
the ground, in a character's hands, in a pack, worn and in common templates, and copying an
object SHALL copy the whole record, its `uses` left included.

#### Scenario: A torch

- **WHEN** an object is `{"name": "torch", "tags": ["light", "swingable"], "damage": "1d4", "inflicts":
  [{"cond": "burning", "min_margin": 2}]}`
- **THEN** it is accepted

#### Scenario: Invalid object

- **WHEN** an object has `damage: "1d7"`
- **THEN** it is rejected ("damage must look like 1d8 ...")

#### Scenario: A bandage

- **WHEN** an object is `{"name": "bandage", "tags": ["light", "consumable"], "uses": 2, "use": {"remove":
  ["bleeding"]}}`
- **THEN** it is accepted

#### Scenario: Good and bad together

- **WHEN** an object is `{"name": "moonshine", "tags": ["consumable"], "use": {"stamina": 6, "gives": [{"cond":
  "poisoned", "check": {"stat": "END", "dc": 9}}]}}`, and another is `{"name": "bitter tea", "tags": ["consumable"],
  "use": {"stamina": -2, "remove": ["poisoned"]}}`
- **THEN** both are accepted

#### Scenario: A use without the tag

- **WHEN** an object is `{"name": "pills", "tags": ["light"], "use": {"heal": "2d4"}}`
- **THEN** it is rejected, saying a `use` needs the tag `consumable`

#### Scenario: An empty use

- **WHEN** an object is `{"name": "pills", "tags": ["consumable"], "use": {}}`, and another has `"use": {"stamina": 0}`
- **THEN** both are rejected, the first saying a `use` needs at least one of heal, stamina, remove, gives or hurt

#### Scenario: A heavy sack

- **WHEN** an object is `{"name": "sack of coins", "tags": ["throwable"], "weight": 6}`, and another has `"weight": 0`
- **THEN** the first is accepted and the second rejected

#### Scenario: Worn and used

- **WHEN** an object tagged `equipment` and `consumable` has both a `wear` and a `use`
- **THEN** it is rejected, saying an object has a `use` or a `wear`, not both

### Requirement: The ground pool

Objects on the ground SHALL be the fight state's `ground` (a tuple of entries in each state), saved as the `ground`
of the fight's `fight.state`, available to anyone, each entry lying on a cell (`at: [x, y]`). Whenever a character
loses a held object (knocked down, made prone, disarmed, knocked out, killed), it SHALL join the ground of the
resulting state on that character's cell. A broken object SHALL be destroyed instead. Entries loaded without `at`
SHALL be put on the free cells nearest the map's centre. Resetting the fight SHALL empty the ground. Objects SHALL
never block movement.

#### Scenario: Dropped on a knockdown

- **WHEN** a character at 4,4 holding a bottle goes down
- **THEN** the returned state's ground has the bottle at 4,4 and they hold nothing

#### Scenario: Each fight its own ground

- **WHEN** a bottle is dropped in a fight in `data/logs/a/` and a fight in `data/logs/b/` is opened
- **THEN** the ground of `data/logs/b/` has no bottle

### Requirement: Picking up

A pick-up action SHALL take an object: it is held by the actor (a copy), and if the command names it by its index in
the ground (not a new object, not just the same name) it SHALL be removed from the ground. A ground entry SHALL be on
the actor's cell or next to it after the turn's move, or the pick-up SHALL be refused ("bottle is out of reach"). A
new scene object SHALL leave the ground alone. Every stat in the object's `requires` SHALL be met, or the pick-up
SHALL be refused, naming the missing stats. The common `pick_up` SHALL need empty hands and no clinch. A pick-up with
`into: "pack"` SHALL put the object into the actor's pack instead of the hand, whatever they hold, refused when it
doesn't fit (inventory, Weight and capacity).

#### Scenario: Too heavy

- **WHEN** a character with STR 3 tries to pick up a big stone requiring STR 5
- **THEN** it is refused ("can't handle big stone: needs STR 5 (has 3)")

#### Scenario: Equal objects stay separate

- **WHEN** two stones are on the ground and the one of index 1 is picked up
- **THEN** the stone of index 0 is still on the ground

#### Scenario: Walk to the bottle

- **WHEN** a bottle lies 3 cells away and the actor moves next to it and picks it up
- **THEN** they hold the bottle

#### Scenario: Into the pack

- **WHEN** A holding a bat picks up a stone by its ground index with `into: "pack"`
- **THEN** A holds the bat, the stone is in A's pack, and the ground has no stone

### Requirement: Damage of a held object

An action whose `damage` step has `held: true` SHALL use the held object's dice instead of the step's own `dice`:

- the object's own `damage`; otherwise
- from its highest `requires` value: ≤1 1d4, ≤3 1d6, ≤5 1d8, more 1d10; otherwise
- from its tags: `heavy` 1d10, else 1d6.

The object's `damage_stat`, when set, SHALL replace the step's `stat`.

#### Scenario: From requirements

- **WHEN** a held chair requires STR 3 and has no damage
- **THEN** it hits for 1d6

### Requirement: Thrown objects

An action with a `throw_held` step (in `always`) SHALL throw the object: it leaves the hand whether the throw hits or misses, and
joins the pool on the target's cell. A throw SHALL reach at most 6 cells. A thrown object SHALL do one die step less
on the ladder d4, d6, d8, d10, d12 when it has its own damage. Without its own damage it SHALL do 1d4 / 1d6 / 1d8 by
requirement (≤1 / ≤5 / more), or 1d8 heavy / 1d6 otherwise.

#### Scenario: Thrown knife

- **WHEN** an object with damage 1d8 is thrown
- **THEN** it does 1d6

#### Scenario: Too far to throw

- **WHEN** a bottle is thrown at a target 7 cells away
- **THEN** it is refused ("too far to throw")

### Requirement: Breaking

An action with a `break_held` step SHALL destroy a held object tagged `breakable` on a hit, so it doesn't
join the pool.

#### Scenario: Bottle breaks

- **WHEN** a swung beer bottle hits
- **THEN** the bottle is gone

### Requirement: Heavy and sharp objects

A held object that is heavy (tagged `heavy` or requiring STR 5 or more) and isn't ranged SHALL daze the defender on a
hit with margin 3 or more. An object tagged `sharp`, or with `bleeds: true`, SHALL make the defender bleed on a hit. Each condition an object `inflicts` SHALL be given to the defender on a hit
(an entry's `min_margin` asks for a better roll, its `turns` overrides the duration), after the action's own
conditions and together with them.

#### Scenario: A torch needs a good hit

- **WHEN** a torch hits with margin 1, and another time with margin 2
- **THEN** the defender is not burning after the first and has one burning instance after the second

#### Scenario: A thrown bucket

- **WHEN** a `water bucket` (`inflicts: ["wet"]`) is thrown and hits
- **THEN** the defender is wet for 3 turns

#### Scenario: Heavy swing

- **WHEN** an iron bar requiring STR 5 hits with margin 3
- **THEN** the defender is dazed

### Requirement: Ranged objects

An object tagged `ranged` SHALL be fired with the common `shoot` action (TEC vs AGI, cost 1, from any distance,
unlimited ammunition). Its `range_mod` for the current distance SHALL be added to the attack and reported in the
outcome, the key `far` applying from 6 cells and taking precedence over `apart`. Ranged objects SHALL never daze.

#### Scenario: Bow in a clinch

- **WHEN** a bow with `range_mod: {"clinch": -5}` is shot in a clinch
- **THEN** the attack is 5 lower

#### Scenario: Far shot

- **WHEN** a sling with `range_mod: {"far": -2}` is shot at a target 7 cells away
- **THEN** the attack is 2 lower

### Requirement: Common object templates

Every `.json` file under `data/common/objects/` (or the path given) SHALL hold an `objects` list of templates, validated on
load. Names SHALL be unique, ignoring case, across all files. Spawning a template SHALL add independent copies to the
pool.

#### Scenario: Two baseball bats

- **WHEN** "baseball bat" is spawned twice
- **THEN** the pool has two separate bat records

### Requirement: Fire, water and poison objects

The common objects SHALL include a `torch` (light, swingable, 1d4, inflicts burning on margin 2 or more), a `molotov`
(light, throwable, breakable, tagged `molotov`, 1d4, inflicts burning), a `water bucket` (throwable, swingable, requires
STR 3, 1d4, inflicts wet) and a `poisoned dagger` (light, sharp, swingable, 1d4, inflicts poisoned on margin 2 or
more). The common actions SHALL include `throw_firebomb` (a thrown attack, AGI against AGI, cost 2, range apart or
striking, humanoids holding a `molotov`) which throws the object hit or miss and uses it up on a hit.

#### Scenario: A firebomb

- **WHEN** A holding a `molotov` throws it at B and hits
- **THEN** B has one burning instance, and the molotov is gone

#### Scenario: A miss

- **WHEN** the throw misses
- **THEN** B is not burning and the molotov lies whole on B's cell

#### Scenario: A poisoned blade

- **WHEN** A stabs B with the `poisoned dagger` and hits with margin 2
- **THEN** B has one bleeding instance (the dagger is sharp) and one poisoned instance

### Requirement: Using a consumable

A `use_held` step SHALL apply the held object's `use` to the actor in a self action and to the target in an opponent
action, benefits first and downsides after, in this order: `heal` (the roll `use`, capped at max HP, lifting a downed
person back up as a `heal` step does), `stamina` (capped at max stamina, never below 0), `remove` (each condition the
person has ends), `gives` (each condition is given, `turns` overriding its duration) and `hurt` (the HP lost, never
below 1). A `gives` entry or `hurt` with a `check` SHALL first roll the check for the person it is used on (the roll
`use_check`: d10 + the stat, the higher of `A|B`), each entry its own roll in list order and `hurt` last; meeting the
`dc` SHALL avoid that downside, and each check SHALL be reported as a `Checked` event. Then one use SHALL be spent: the
actor's held object has `uses` one lower, and when none is left it SHALL be gone from the hand, not dropped on the
ground. An `ItemUsed` event SHALL report who used what on whom and the uses left. On a dead person nothing SHALL happen
and no use SHALL be spent. Holding an object without a `use` SHALL make the step refuse ("nothing to use in hand"). The
step SHALL run after `heal` and before the damage dealt.

#### Scenario: Painkillers

- **WHEN** A at 6 of 20 HP holding painkillers (`use: {"heal": "2d4"}`) uses them on themselves with `{"use": 5}`
- **THEN** A has 11 HP, holds nothing, and the outcome has `Healed` and `ItemUsed` with `left` 0

#### Scenario: A bandage with a use left

- **WHEN** A holding a bandage with 2 uses uses it on B, who is bleeding
- **THEN** B is no longer bleeding and A holds the bandage with `"uses": 1`

#### Scenario: Back on their feet

- **WHEN** A holding painkillers uses them on B, who is down at 0 HP, with `{"use": 4}`
- **THEN** B has 4 HP, is no longer down, is still wounded, and the outcome has `BackUp`

#### Scenario: A field dressing slows

- **WHEN** A at 10 of 20 HP and bleeding uses a field dressing (`heal` 2d4, `remove` bleeding, `gives` slowed) with
  `{"use": 6}`
- **THEN** A has 16 HP, is not bleeding, and is slowed

#### Scenario: Moonshine shrugged off

- **WHEN** A with END 7 drinks moonshine (`stamina` 6, `gives` poisoned with an END check of dc 9) with
  `{"use_check": 3}`
- **THEN** A gains the stamina, is not poisoned, and the outcome has a passed `Checked` with `check` "use_check" and
  `needed` 9

#### Scenario: Moonshine taken badly

- **WHEN** A with END 2 drinks the same moonshine with `{"use_check": 5}`
- **THEN** A gains the stamina and is poisoned, and the outcome has a failed `Checked`

#### Scenario: An adrenaline shot can't down you

- **WHEN** A at 2 HP uses an adrenaline shot (`stamina` 4, `gives` hastened, `hurt` 2)
- **THEN** A has 1 HP, is hastened, has 4 more stamina (up to the maximum), and is not down

#### Scenario: Smelling salts clear your head

- **WHEN** A, dazed and rattled, uses smelling salts with 2 uses on themselves
- **THEN** A is neither dazed nor rattled and holds the salts with `"uses": 1`

#### Scenario: Stamina capped

- **WHEN** A at 9 of 10 stamina takes a sip from a hip flask (`stamina` 3, 3 uses) as a self action of cost 1
- **THEN** A has 10 stamina and the flask has `"uses": 2`

#### Scenario: Stamina taken

- **WHEN** A at 1 stamina uses an object with `"use": {"stamina": -2, "remove": ["poisoned"]}` as a self action of
  cost 1
- **THEN** A has 0 stamina and is not poisoned

#### Scenario: Dropped with what is left

- **WHEN** A holding a hip flask with 2 uses left goes down
- **THEN** the ground has the hip flask on A's cell with `"uses": 2`

#### Scenario: Nothing to use

- **WHEN** an action with a `use_held` step and no `holding_tag` is asked for an actor holding a brick
- **THEN** it is refused ("nothing to use in hand")

### Requirement: Common consumables and their actions

The common objects SHALL include:
- `bandage` (light, consumable, 2 uses): removes bleeding;
- `field dressing` (light, consumable): heals 2d4, removes bleeding, gives slowed;
- `painkillers` (light, consumable): heals 2d4;
- `antidote` (light, breakable, throwable, consumable): removes poisoned;
- `smelling salts` (light, consumable, 2 uses): removes dazed, rattled and unconscious;
- `hip flask` (light, throwable, consumable, 3 uses): 3 stamina;
- `moonshine` (light, throwable, breakable, consumable): 6 stamina, gives poisoned unless an END check meets 9;
- `adrenaline shot` (light, consumable): 4 stamina, gives hastened, hurts 2.

The common actions SHALL include `use_item` ("use what's in hand": recovery, self, cost 1, humanoids holding something
consumable) and `use_item_on` ("use it on them": recovery, an opponent action at striking or clinch distance, cost 2,
automatic, humanoids holding something consumable), each with a `use_held` step on a hit; `use_item_on` SHALL work on
a downed or unconscious person.

#### Scenario: Waking a friend

- **WHEN** A holds smelling salts next to an unconscious B
- **THEN** `use_item_on` B is legal and `use_item` is legal too, and a beast holding them has neither

#### Scenario: Too far to help

- **WHEN** A holds a bandage and B is 3 cells away
- **THEN** `use_item_on` B is refused for range

### Requirement: Bulky common objects

The common objects `chair`, `bar stool`, `water bucket`, `big stone`, `pool cue` and `basketball` SHALL carry the tag
`bulky`.

#### Scenario: A bulky chair

- **WHEN** the common chair is spawned
- **THEN** its tags include `bulky`

### Requirement: Common equipment

The common objects SHALL include, each tagged `equipment`:
- `leather jacket` (body, weight 3): defense +1 for strikes;
- `kevlar vest` (body, weight 5): resistant to piercing, AGI −1;
- `motorcycle helmet` (head, light, weight 2): defense +1 for strikes, resist dazed with an END check of dc 8;
- `gas mask` (head, light, weight 1): immune to poisoned and blinded, WIT −1;
- `work gloves` (hands, light, weight 1): attack +1 for grapples;
- `brass knuckles` (hands, light, weight 1): attack +1 for strikes;
- `steel-toe boots` (feet, weight 3): resist slowed with a STR check of dc 7;
- `lucky charm` (accessory, light, weight 1): NRV +1.

#### Scenario: The common pieces

- **WHEN** the common objects are loaded
- **THEN** the eight pieces are there, each with its slot, and every one passes the object lint

#### Scenario: The vest against a pistol

- **WHEN** B wearing a kevlar vest is shot for 8
- **THEN** B loses 4 HP

### Requirement: Mending supplies

A consumable's `use` SHALL accept `mend` (a number of wounds, at least 1), applied by `use_held` after `heal` and
before `stamina`, by the rules of the `mend` step (the once-per-sleep `mended` limit included; an object whose `use`
mends refuses on a target with nothing it can do: no knockdown and nothing else in its `use` that applies, or
`mended`). The common objects SHALL include `first aid kit` (light, consumable, 3 uses): mends one wound and removes
bleeding. The common actions SHALL include `patch_up` ("patch them up": recovery, an opponent action at striking or
clinch distance, cost 2, humanoids, automatic, on a hit a `mend` step with `"check": {"stat": "WIT", "dc": 8}`), legal
on a downed or unconscious person.

#### Scenario: A first aid kit

- **WHEN** A holding a first aid kit with 3 uses uses it on B, who has one knockdown, `wounded` and is bleeding
- **THEN** B has no knockdown, is neither wounded nor bleeding, has `mended`, and A holds the kit with `"uses": 2`

#### Scenario: Patched up by hand

- **WHEN** A (WIT 6) plays `patch_up` on B with two knockdowns, with `{"mend_check": 4}`
- **THEN** B has one knockdown and `mended`

#### Scenario: Nothing a kit can do

- **WHEN** A holds a first aid kit and B has no knockdown, isn't bleeding, or has `mended` and isn't bleeding
- **THEN** using it on B is refused, and no use is spent

### Requirement: Stackable objects

An object tagged `stackable` SHALL accept `count` (at least 1, default 1) and `bundle` (at least 1, default 1); either
on an object without the tag SHALL be refused. Two records SHALL be the same stack when both are stackable and they
are equal once `count` and `at` are set aside. A record added to the ground on a cell, to a pack or to a container's
contents that already holds the same stack SHALL merge into it (counts added) instead of adding an entry. A pick-up of
a stack into the hand SHALL take all of it; into the pack, the largest count that fits, leaving the rest where it was
with its count lowered. The events of a pick-up SHALL say how many were taken.

#### Scenario: Two piles become one

- **WHEN** money with `"count": 12` lies at 4,4 and a fighter dies at 4,4 with money `"count": 30` in the pack
- **THEN** the ground at 4,4 has one money entry with `"count": 42`

#### Scenario: Not stackable

- **WHEN** an object without the tag `stackable` has `"count": 3`
- **THEN** it is rejected, saying `count` needs the tag stackable

#### Scenario: Stashed into a purse

- **WHEN** A's pack holds money `"count": 10` and A stashes money `"count": 5` from the ground
- **THEN** A's pack has one money entry with `"count": 15`

#### Scenario: Only what fits

- **WHEN** A's pack has room for 2 and a stack of 50 bolts (weight 1, bundle 10, so 5) lies within reach, and A stashes
  it
- **THEN** A's pack has 20 bolts, and 30 bolts are still on the ground

### Requirement: Containers

An object tagged `container` SHALL have `contents` (a list of object records, possibly empty), and an object with
`contents` SHALL carry the tag; a container SHALL not be `breakable` or `throwable` nor have a `use` or a `wear`. A
container SHALL lie in the ground pool like any object and SHALL never be picked up, stashed or thrown ("the till
stays where it is"). A command SHALL name a container's content by its index (`content`).

#### Scenario: A till

- **WHEN** an object is `{"name": "till", "tags": ["bulky", "container"], "contents": [{"name": "money", "tags":
  ["light", "stackable", "money"], "count": 80, "bundle": 100}]}`
- **THEN** it is accepted

#### Scenario: Not to be carried off

- **WHEN** A next to a till picks it up
- **THEN** it is refused ("the till stays where it is")

### Requirement: Locks

A container SHALL accept `lock` (`{stat, dc}`, the stat a stat or `A|B`) and `tried` (fighter ids). An `unlock` step
SHALL take a container within reach that has a `lock`: the actor rolls `lock_check` (d10 + the stat, the higher of
`A|B`); meeting the `dc` SHALL remove the `lock` from the container for good and report `Unlocked`; missing it SHALL
add the actor's id to `tried` and report `LockHeld`. The step SHALL be refused on a container with no lock ("the
locker isn't locked") and for a fighter in its `tried` ("Aida Grassi can't open this lock").

#### Scenario: Forced open

- **WHEN** A (TEC 5, STR 7) tries a locker with `"lock": {"stat": "TEC|STR", "dc": 9}` with `{"lock_check": 3}`
- **THEN** the locker has no `lock`, and the outcome has `Unlocked`

#### Scenario: It holds

- **WHEN** A (TEC 5, STR 4) tries the same locker with `{"lock_check": 2}`
- **THEN** the locker keeps its lock, its `tried` holds A, the outcome has `LockHeld`, and A trying again is refused
  with "A can't open this lock"

#### Scenario: Someone else tries

- **WHEN** A failed the locker and B (STR 8) tries it with `{"lock_check": 1}`
- **THEN** the locker has no `lock`

### Requirement: Looting and putting in

A `loot` step SHALL move the content the command names from a container within reach with no `lock` into the actor's
pack (as much of a stack as fits, merging a stack) and report `Looted`; it SHALL be refused on a locked container
("the locker is locked"), on an index that isn't one of its contents ("no such thing in the locker"), and when nothing
of it fits ("no room for ..."). A `put_in` step SHALL move the held object into the contents of a container within
reach with no `lock` (merging a stack) and report `PutIn`; containers have no capacity.

#### Scenario: Emptying the till

- **WHEN** A next to an open till holding money `"count": 80` loots content 0
- **THEN** A's pack has money `"count": 80` and the till's contents are empty

#### Scenario: Locked

- **WHEN** A loots a locker that has a `lock`
- **THEN** it is refused ("the locker is locked")

#### Scenario: Stash the bat

- **WHEN** A holding a baseball bat puts it into an open locker
- **THEN** A holds nothing and the locker's contents end with the baseball bat

### Requirement: Common containers and their actions

The common objects of `base` SHALL include `money`, `till` (a bulky container with `"lock": {"stat": "TEC|STR", "dc":
7}`) and `locker` (a bulky container with `"lock": {"stat": "TEC|STR", "dc": 9}`), both with empty contents. The
common actions SHALL include `unlock` ("try the lock"), `loot` ("take from it") and `put_in` ("put it in", holding
something), each a self action of cost 1 for humanoids, not in a clinch, needing a container within reach. The AI
SHALL give these actions and picking up money no value.

#### Scenario: The AI leaves the till alone

- **WHEN** an AI fighter in a fight stands next to an open till with money in it and money lies on its cell
- **THEN** its suggestions value neither `loot` nor picking up the money

### Requirement: An object's value

An object SHALL accept a `value`: a whole number of at least 0, in the setting's currency, per unit for a stackable
object; an object without one SHALL be worth nothing. An object tagged `money` SHALL not have a `value` (lint error).
Every common object of `base` except `money` and the containers SHALL have a value.

#### Scenario: A stack's worth

- **WHEN** a stack of three bandages with `"value": 4` is priced
- **THEN** it is worth 12

#### Scenario: Money has no price

- **WHEN** an object tagged `money` has `"value": 1`
- **THEN** the lint has an error naming it

