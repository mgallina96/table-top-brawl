# dialogue Specification

## Purpose
TBD - created by archiving change npcs-and-shops. Update Purpose after archive.
## Requirements
### Requirement: Dialogue trees

An NPC's `dialogue` SHALL be `{start, nodes}`: each node has an `id` (unique in the dialogue), a `line` (what the NPC
says) and `choices`, each with a `text`, optional `needs`, optional `effects` and an optional `go` (a node id; absent:
the talk ends after the effects). Talking to an NPC with a dialogue SHALL show its `start` node; taking a choice SHALL
apply its effects and show its `go` node, or close the talk.

#### Scenario: A word with Vince

- **WHEN** Aida Grassi talks to Vince, whose start node says "What'll it be?", and takes "Nothing." (no `go`, no
  effects)
- **THEN** the talk shows his line, then closes, and the place is still in peace

#### Scenario: A choice going nowhere

- **WHEN** a choice's `go` names a node the dialogue doesn't have
- **THEN** the world lint fails with "npcs: vince: dialogue: choice 'Seen anything odd?' goes to unknown node
  'rumor'"

### Requirement: Conditions

A choice's `needs` SHALL accept `flags` and `not_flags` (the choice is hidden unless every flag of `flags` is set and
none of `not_flags` is), `items` (`[{object, count}]`) and `money` (an amount): unmet, those SHALL grey the choice out
with the reason ("you don't have it", "you don't have the money"), counting what the talking fighter carries.

#### Scenario: Already heard it

- **WHEN** `heard_about_alley` is set and Vince's "Seen anything odd?" has `"not_flags": ["heard_about_alley"]`
- **THEN** the choice is not shown

#### Scenario: Not enough money

- **WHEN** a choice needs 10 dollars and Aida carries 4
- **THEN** it is shown greyed out with "you don't have the money" and can't be taken

### Requirement: Typed effects

A choice's `effects` SHALL be applied in order, all or none: `set_flag {flag}`; `give {object, count}` (from the NPC
to the talking fighter's pack); `take {object | money, count}` (from the fighter to the NPC); `trade` (opens the trade
panel with the NPC); `join` (the NPC joins the party); `start_fight` (a fight starts, the NPC aggressive for it, no
opening blow); `reveal_place {place}` (every cell of the entry zones leading to that place becomes seen); `end`. When
any effect can't apply (the NPC hasn't the object, the pack has no room, the party is full), none SHALL apply and the
choice SHALL be greyed out with that reason. `trade`, `join` and `start_fight` SHALL end the talk.

#### Scenario: The rumour

- **WHEN** Aida takes Vince's "Seen anything odd?" with effects `set_flag heard_about_alley` and
  `reveal_place back_alley`
- **THEN** the flag is set, the back alley's entry cells are seen on the city map, and the chronicle's `talk` entry
  lists both effects

#### Scenario: He has none left

- **WHEN** a choice gives a hip flask and Vince carries none
- **THEN** the choice is greyed out with "he doesn't have it", and taking it is refused

#### Scenario: Let's see

- **WHEN** Aida takes Vince's "What's for sale?" (`trade`)
- **THEN** the talk closes and the trade panel opens between Aida and Vince

### Requirement: The provider interface

A talk SHALL get each node through a provider: `reply(ctx)` returns `{line, choices}` shaped as a tree's node, where
`ctx` holds the NPC (id, name, attitude, fate, what it carries, its shop's prices), the place and whether it is day or
night, the world flags, the talking fighter (name, money, items), the party's names, the talk so far and the authored
node when there is one. Every reply SHALL be validated before it is shown: effect kinds from the list above with valid
arguments (objects of the setting's library, `give` only of what the NPC carries, places of the world, snake_case
flags), at most six choices, a line of at most 400 characters. An invalid reply SHALL be replaced by the line "…" with
one choice that ends the talk, and a warning SHALL be logged. The authored provider SHALL serve the tree.

#### Scenario: A provider that lies

- **WHEN** a test provider replies with a choice whose effect is `give` of a katana Vince doesn't carry
- **THEN** the talk shows "…" with a single choice that ends it, and the log has a warning

#### Scenario: The tree as a provider

- **WHEN** Vince's dialogue is served by the authored provider
- **THEN** each reply is exactly the node the tree names, with its choices filtered by their conditions

### Requirement: Starting an arc from a talk

A dialogue choice's `effects` SHALL accept `start_arc {arc}` (an arc id of the world), which starts that arc as its
hook would. A choice with `start_arc` on an arc already started SHALL be greyed out ("you already know about it"). The
world lint SHALL refuse `start_arc` naming an arc the world doesn't have. Dialogue `needs.flags` and `not_flags` SHALL
accept arc flags by their full name (`night_shift.boss_spared`).

#### Scenario: Any work going?

- **WHEN** Aida takes Vince's "Any work going?" with the effect `start_arc night_shift`
- **THEN** `night_shift` starts, its alley is pending at `back_alley`, and the talk entry lists the effect

#### Scenario: Asked twice

- **WHEN** `night_shift` is already started and Vince offers "Any work going?" again
- **THEN** the choice is greyed out with "you already know about it"

#### Scenario: Gossip about the boss

- **WHEN** a choice needs `"flags": ["night_shift.boss_spared"]` and that arc flag is set
- **THEN** the choice is shown

