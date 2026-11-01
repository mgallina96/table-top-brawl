# equipment Specification

## Purpose
TBD - created by archiving change worn-equipment. Update Purpose after archive.
## Requirements
### Requirement: Equipment pieces

An object SHALL accept `wear`: a `slot` (`head`, `body`, `hands`, `feet` or `accessory`) and at least one of `stats`
(a bonus or penalty per stat, −3 to +3, not 0), `soak` (per kind `blunt`, `sharp`, `shot` or `fall`, 1 to 5), `mods`
(`attack` and `defense`, each per action category, `shot` or `all`, −3 to +3), `immune` (a list of conditions) and
`resist` (a list of `{cond, check: {stat, dc}}`). An object with `wear` SHALL carry the tag `equipment`, the tag SHALL
need a `wear`, and an object SHALL not have both `wear` and `use`. Only conditions an action, an object or a cell can
give SHALL be accepted in `immune` and `resist` (not `down`, `wounded`, `pinned` or `compelled`).

#### Scenario: A helmet

- **WHEN** an object is `{"name": "motorcycle helmet", "tags": ["light", "equipment"], "weight": 2, "wear": {"slot":
  "head", "soak": {"blunt": 2}, "resist": [{"cond": "dazed", "check": {"stat": "END", "dc": 8}}]}}`
- **THEN** it is accepted

#### Scenario: Gear without the tag

- **WHEN** an object has a `wear` and tags `["light"]`
- **THEN** it is rejected, saying a `wear` needs the tag `equipment`

#### Scenario: Immune to being down

- **WHEN** an object's `wear` has `"immune": ["down"]`
- **THEN** it is rejected, naming `down` as a condition gear can't stop

### Requirement: Worn gear

A fighter's status SHALL have `worn`, a list of the equipment pieces worn, empty when a sheet's starting status has
none: at most one piece per slot and two for `accessory`. Worn pieces SHALL count toward the pack's load with the pack
(`character-inventory`'s capacity). A sheet whose starting `worn` holds something that isn't equipment, two pieces in
one slot, three accessories, or a load over capacity SHALL be a lint error.

#### Scenario: Dressed for the fight

- **WHEN** a sheet's starting status has `"worn": [leather jacket, motorcycle helmet]`
- **THEN** the fighter joins wearing both, and the load counts their weights (5)

#### Scenario: Two helmets

- **WHEN** a sheet's starting `worn` has a motorcycle helmet and a gas mask
- **THEN** the sheet lint has an error: two pieces for the head

### Requirement: Stats from gear

The rules SHALL read a fighter's stats with the `stats` of every worn piece added, each kept within 0 and 20: rolls,
damage stats, checks, speed and capacity included. Max HP and max stamina SHALL not change with gear.

#### Scenario: A heavy vest

- **WHEN** A with AGI 5 wears a kevlar vest (AGI −1) and dodges a jab defended with AGI
- **THEN** the defense roll's AGI part is 4

#### Scenario: A lucky charm and the nerve

- **WHEN** A with NRV 4 wears a lucky charm (NRV +1) and makes a low-HP nerve check
- **THEN** the check adds 5 for NRV

### Requirement: Soaking damage

A hit's damage SHALL have a kind: `shot` when the held object is `ranged`, `sharp` when the hit is with a held object
tagged `sharp` or with `bleeds`, or the action gives `bleeding` on the hit, else `blunt`; a fall's damage SHALL be
`fall`. After soft ground, the worn pieces' `soak` for that kind SHALL come off the damage, never below 0, and each
piece that took some SHALL be reported by a `Soaked` event. Damage over time, hold damage and cell damage SHALL not be
soaked.

#### Scenario: A jacket against a knife

- **WHEN** B wearing a leather jacket (soak blunt 1, sharp 1) is stabbed with a kitchen knife for 4
- **THEN** B loses 3 HP and the outcome has `Soaked` for the leather jacket with amount 1

#### Scenario: A vest against a pistol

- **WHEN** B wearing a kevlar vest (shot 3) is shot for 2
- **THEN** B loses no HP from the shot

#### Scenario: Still bleeding

- **WHEN** B wearing a leather jacket bleeds at the end of their turn
- **THEN** B loses 1 HP to the bleeding, nothing soaked

#### Scenario: Boots on the landing

- **WHEN** B wearing steel-toe boots (fall 2) falls one level for 5
- **THEN** B loses 3 HP

### Requirement: Gear in the rolls

The attack roll SHALL add, after the conditions' terms, a part named after each worn piece of the actor whose
`mods.attack` has the action's category, `all`, or `shot` for an action from 2 or more cells that isn't a move or a
closing one; the defense roll SHALL add the target's `mods.defense` the same way, after the stances. The parts SHALL
show in the log, the details and the AI's odds.

#### Scenario: Brass knuckles

- **WHEN** A wearing brass knuckles (attack strike +1) jabs B
- **THEN** A's attack roll has the part "brass knuckles" +1, and a grab's roll has none

#### Scenario: Gloves for the grab

- **WHEN** A wearing work gloves (attack grapple +1) grabs B
- **THEN** A's attack roll has the part "work gloves" +1

### Requirement: Immune and resistant

Giving a condition to a fighter SHALL be refused when a worn piece is `immune` to it, reported as `Resisted` naming
the piece. When a worn piece `resist`s it, the fighter SHALL roll the check (the roll `gear_check`: d10 + the stat),
reported as `Checked`, and meeting the DC SHALL refuse the condition, reported as `Resisted`. This SHALL hold for every
source of a condition: an action's steps, a held object's `inflicts`, a consumable's `gives`, a hold, a cell effect,
a spread.

#### Scenario: A gas mask in the smoke

- **WHEN** B wearing a gas mask is hit by a poisoned dagger whose `inflicts` gives poisoned
- **THEN** B is not poisoned and the outcome has `Resisted` for the gas mask

#### Scenario: A helmet against the daze

- **WHEN** B with END 4 wearing a motorcycle helmet (resist dazed, END dc 8) is dazed by a haymaker with a
  `gear_check` die of 5, and again with a die of 2
- **THEN** B is not dazed the first time and is dazed the second, each with a `Checked` of "gear_check"

#### Scenario: Gas on the cell

- **WHEN** B wearing a gas mask ends a turn on a cell whose `stay` effect poisons
- **THEN** B is not poisoned

### Requirement: Putting gear on and taking it off

The common actions SHALL include `wear` ("put it on": self, cost 2, humanoids, not in a clinch) taking pack item
`item` into `worn`, refused when it isn't equipment ("a brick isn't worn") or its slot is full ("take off the
motorcycle helmet first"), and `take_off` ("take it off": self, cost 2, humanoids, not in a clinch) putting worn piece
`item` into the pack. Neither SHALL change the load. Going down, prone, out cold or being disarmed SHALL not touch
worn gear; dying SHALL drop every worn piece on the fighter's cell with the pack, listed in the same `PackDropped`.

#### Scenario: Helmet on

- **WHEN** A has a motorcycle helmet in the pack, nothing on the head, and uses `wear` on it
- **THEN** A wears the helmet, the pack no longer has it, and A paid 2 stamina

#### Scenario: Slot taken

- **WHEN** A wears a gas mask and uses `wear` on a motorcycle helmet from the pack
- **THEN** it is refused ("take off the gas mask first")

#### Scenario: Disarmed but dressed

- **WHEN** A wearing brass knuckles and holding a bat is disarmed
- **THEN** the bat is on the ground and A still wears the brass knuckles

#### Scenario: Killed in a jacket

- **WHEN** A at 4,4 wearing a leather jacket with a bandage in the pack dies
- **THEN** the jacket and the bandage are on the ground at 4,4, and `PackDropped` lists both

