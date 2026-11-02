# creatures Specification

## Purpose

Non-human fighters and generic opponents: creature types that gate which actions a character may use or be targeted by,
the common creature templates, and spawning numbered instances of a template as ordinary character sheets.
## Requirements
### Requirement: Creature types

Every character SHALL have a creature type, `humanoid`, `beast` or `construct`, and a sheet without `creature_type`
SHALL be humanoid. `requires.self_type` and `requires.target_type` SHALL list the types an action is open to, for the
actor and the defender (any of them).

#### Scenario: Default type

- **WHEN** a sheet has no `creature_type`
- **THEN** it is treated as humanoid

#### Scenario: Humanoid-only target

- **WHEN** `arm_bar` (target_type humanoid) is tried on a beast
- **THEN** it is refused ("defender is not humanoid")

#### Scenario: Not on a construct

- **WHEN** `arm_bar` is tried on the blade trap (a construct)
- **THEN** it is refused ("defender is not humanoid")

### Requirement: Pool by type

The common pool SHALL be filtered by the actor's type: common actions whose `self_type` excludes it are not in that
character's pool. The common pool SHALL tag hand, object and speech moves as humanoid only. Movement, `break_free`,
`guard`, `brace`, `catch_breath`, `get_up`, `wait`, `tackle`, `pin`, `press` and `fear` SHALL have no `self_type`, so
they are open to every type, construct included (a fixed creature still gets only its own actions). A character's own
action with a common id SHALL still replace the common one, whatever the type.

#### Scenario: A wolf's pool

- **WHEN** a spawned wolf's actions are listed
- **THEN** they include `close_in`, `back_off`, `flee`, `break_free`, `pin` and its own `bite`, and not `jab`, `choke`,
  `pick_up`, `shoot`, `help` or `taunt`

#### Scenario: A construct that isn't fixed

- **WHEN** the actions of a sheet with `creature_type: "construct"` and no `fixed` are listed
- **THEN** they include `close_in`, `guard` and `wait`, and not `jab`

### Requirement: Creature templates

Every `.json` file under `data/common/creatures/` (or the path given) SHALL hold a `creatures` list. Each template SHALL be
`{id, name, stats}` plus the optional `creature_type` (default humanoid), `actions` (default none), `description`,
`initiative`, `willing_to_yield`, `hp`, `stamina`, `speed`, `notes`, `tags`, `side`, `lethality` and `fixed`. Templates SHALL be validated on load: a snake_case id unique across
files, exactly the six stats, positive hp/stamina, and initiative ≥ 0. A template's own action SHALL not reuse the id of
a common action its type already has, and SHALL have a description.

#### Scenario: Unknown field

- **WHEN** a template has a `color` field
- **THEN** loading fails with "unknown fields ['color']"

### Requirement: Instance sheets

Spawning SHALL turn a template into a fresh character sheet. Max HP SHALL be 18 + 2 × END and max stamina 10 + END,
unless the template sets `hp` / `stamina`. The sheet SHALL have a fresh starting status and no `current_status` (its
status in a fight lives in that fight's state). The sheet SHALL record the template id (`creature`) and copy the type,
description, `willing_to_yield` (default true), stats, actions, and when present initiative, tags, side, lethality and
notes.

#### Scenario: Wolf HP

- **WHEN** the wolf template (END 5, no `hp`) is spawned
- **THEN** the instance has 28 max HP and 15 max stamina

#### Scenario: No status in the file

- **WHEN** a wolf is spawned into a fight's folder and then bitten in that fight
- **THEN** its sheet file has no `current_status` and the fight's state records its lower hp

### Requirement: Unique instance names

Spawned instances SHALL be numbered from 1 ("Wolf 1", "Wolf 2", ...), even when only one is spawned, and SHALL get
names unique against the names already in the fight and the sheets already in the output folder, so the narrator, the
log and the roster can tell them apart (their identity is their id, fight-state's Fighter ids). When the template's
bare name is already taken (a fight from before numbering), numbering SHALL continue from 2, so a bare name and its
"1" never meet. Each instance SHALL be written as its own sheet file in the output folder, named `<uuid4>.json`, so
its id is a fresh uuid. Instance files from before (`wolf_1.json`) SHALL still load, with their stem as id.

#### Scenario: Two wolves

- **WHEN** two wolves are spawned into an empty folder
- **THEN** they are named Wolf 1 and Wolf 2, each in its own `<uuid4>.json`, with two different ids

#### Scenario: A lone wolf

- **WHEN** one wolf is spawned into an empty folder
- **THEN** it is named Wolf 1

#### Scenario: More wolves later

- **WHEN** a wolf is spawned and "Wolf 1" is already fighting
- **THEN** the new one is Wolf 2

#### Scenario: An old fight with a bare name

- **WHEN** a wolf is spawned and "Wolf" (from a fight started before numbering) is already fighting
- **THEN** the new one is Wolf 2

#### Scenario: An old instance file

- **WHEN** a fight folder from before has `wolf_1.json` and is resumed
- **THEN** Wolf 1 loads with id `wolf_1`

### Requirement: Instances are ordinary characters

After spawning, an instance SHALL be an ordinary character sheet: loaded, saved, rated and fought like any other.
Spawned instances of one template SHALL be on the same side for the AI (`pack:<id>`) unless a side is set.

#### Scenario: Unknown template

- **WHEN** spawning "dragon" is requested and no such template exists
- **THEN** it fails, listing the known ids

### Requirement: Fixed creatures

The system SHALL treat a character with `fixed: true` (from its template, copied to instances, or on a sheet) as a
fixture: its pool SHALL be its own actions only; it SHALL never move (`move_block()` says "fixed") and SHALL never be
moved (a push moves it nothing and reports the whole push as `push_blocked`; a drag or a throw on it SHALL be refused
with "<name> can't be moved"); actions that clinch, pin, hold or submit it SHALL be refused with "<name> can't
be grappled" and compulsions on it with "<name> can't be compelled"; it SHALL hold no zone of control and SHALL not
flank; it SHALL make no low-HP nerve check (no die drawn) and SHALL never want to yield. It SHALL never act against
its own side: with no legal action against someone who isn't on its side, it SHALL skip its turn, and the AI SHALL
never suggest it a move on an ally (it has no `wait`, so the least bad shot at an ally would otherwise be its pick).

#### Scenario: Never on its own side

- **WHEN** two crossbow turrets on the side "traps" see each other and nobody else
- **THEN** each one skips its turn, and the AI suggests no bolt at the other

#### Scenario: Only its own actions

- **WHEN** the blade trap's actions are listed
- **THEN** they are exactly its own (`swing`), with no common action

#### Scenario: A shove does nothing

- **WHEN** A lands shove on the blade trap
- **THEN** the trap stays on its cell and the outcome reports push_blocked 1

#### Scenario: No grapple

- **WHEN** A tries tackle on the crossbow turret
- **THEN** it is refused with "Crossbow turret can't be grappled"

#### Scenario: Walking past

- **WHEN** A starts next to the blade trap, with no other enemy near, and asks for a cell 3 steps away
- **THEN** the move is legal: the trap holds no zone of control

#### Scenario: No nerve

- **WHEN** the blade trap falls below 30% HP with a scripted RNG
- **THEN** no nerve die is drawn and it doesn't want to yield

### Requirement: Shipped creatures that burn and poison

The `devil`'s `hellfire_claw` SHALL give `burning` (not bleeding) on a margin of 2 or more; the `plague_rat`'s `dirty_bite`
SHALL give `poisoned` on a margin of 2 or more, after its bleeding; the `kunoichi`'s `poison_needle` SHALL give `poisoned`
on a margin of 2 or more, after `slowed`.

#### Scenario: Hellfire

- **WHEN** the devil's `hellfire_claw` hits with margin 2
- **THEN** the defender has one burning instance and no bleeding from it

#### Scenario: The needle

- **WHEN** the kunoichi's `poison_needle` hits with margin 3
- **THEN** the defender is slowed and poisoned

### Requirement: Shipped creature sizes

The shipped creatures SHALL carry `size`: the rat, the plague rat and the swarm bot `small`; the cyclops, the devil and the
drake `large`; the dragon and the siege mech `huge`; every other creature medium (no `size`). An instance sheet spawned from a template SHALL take its size.

#### Scenario: Spawning the devil

- **WHEN** the devil is spawned into a fight on a free 2×2 square at 3,3
- **THEN** its sheet is large and it covers 3,3 to 4,4

#### Scenario: Nowhere to put the devil

- **WHEN** the devil is spawned on a map where no 2×2 square is free
- **THEN** it is refused with the reason that there is no room for a large creature

### Requirement: The dragon

The common creatures SHALL include the `dragon`, a huge beast that never yields, with its own bite, claw rake, a stomp
only the huge can use (`self_size: {"min": "huge"}`), a tail sweep (an area around it of 2 that pushes), a dreadful
roar that compels humanoids to back off or flee, and `dragonfire` (an area cone of 5, cost 6, burning on a hit,
refused while winded and winding the dragon after).

#### Scenario: Too big for the tunnel

- **WHEN** the dragon is placed on the Dragon's Lair map
- **THEN** it fits on its hoard, and no cell of the 2-wide tunnel or the cave's narrow end takes its 3×3 square

### Requirement: Ordinary people

The common creatures SHALL include the `man` and the `woman`, humanoid non-fighters (no stat above 5, NRV 3) tagged
`civilian`, willing to yield, each with one untrained strike of their own on top of the common pool.

#### Scenario: A bystander to protect

- **WHEN** a scenario brings a `woman` as a preset and a `protect` objective names her
- **THEN** she spawns as "Woman 1" with the `civilian` tag and every common action a person can use

### Requirement: The siege mech

The common creatures SHALL include the `siege_mech`, a huge construct that never yields, with its own piston fist, a
crusher claw that clinches and roots, a stomp only the huge can use (`self_size: {"min": "huge"}`), a `chaingun` (an
area line of 8), a `rocket_salvo` (an area burst of 1 aimed within 10, cost 6, burning on a hit, refused while winded
and winding the mech after) and a steam vent (an area around it of 1 that pushes).

#### Scenario: Too big for the service corridor

- **WHEN** the siege mech is placed on the Foundry Floor map
- **THEN** it fits in its assembly bay, and no cell of the 2-wide service corridor takes its 3×3 square

### Requirement: The drake

The common creatures SHALL include the `drake`, a large beast with its own `fire_breath` (an area cone of 3, cost 3,
END against AGI, 2d4 damage and burning on a hit, refused while winded and winding the drake after).

#### Scenario: Breath down the line

- **WHEN** a drake breathes a cone of 3 toward three foes standing within it
- **THEN** all three are caught, and each one hit is burning

#### Scenario: Out of breath

- **WHEN** the drake is winded
- **THEN** `fire_breath` is refused

### Requirement: A creature's attitude

A creature template SHALL accept an optional `attitude`, one of aggressive, defensive, passive, avoiding, follow
(an unknown value is a lint error), and every instance spawned from it SHALL carry it. The shipped `man` and `woman`
SHALL be `passive`.

#### Scenario: A passive bystander

- **WHEN** the `man` is spawned as "Man 1"
- **THEN** Man 1's sheet has `attitude: passive`

