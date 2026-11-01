## MODIFIED Requirements

### Requirement: Object record

An object SHALL be `{name, tags}` plus the optional `requires` (stats needed to pick it up, 1–10 each), `damage` (dice
from d4 to d12), `damage_stat` (a stat or "A|B"), `bleeds` (true/false), `inflicts` (a list of conditions a hit gives, each a name or
`{cond, min_margin, turns}`), `range_mod` (a to-hit modifier per distance,
−10 to +3), `use` (what using it does, at least one of: `heal` dice; `stamina` a non-zero number, negative taking
stamina; `remove` a list of conditions; `gives` a list of conditions, each a name or `{cond, turns, check}`; `hurt`
the HP it costs, a number of at least 1 or `{hp, check}`; a `check` is `{stat, dc}`) and `uses` (how many times it can
be used, at least 1, absent meaning 1). An object with `use` SHALL carry the tag `consumable`, and the tag
`consumable` or a `uses` SHALL need a `use`. The same record SHALL be used on the ground, in a character's hands and in common templates, and copying an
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

## ADDED Requirements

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
