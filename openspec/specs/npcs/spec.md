# npcs Specification

## Purpose
TBD - created by archiving change npcs-and-shops. Update Purpose after archive.
## Requirements
### Requirement: NPC records

A world SHALL accept `npcs`: each with an `id` (snake_case, unique among the world's NPCs), a `name`, a `sheet` or a
`creature`, a `home` (`{place, preset}`, or `{place, at, side}`), an optional `attitude`, an optional `dialogue` and an
optional `shop`. A world without `npcs` SHALL load and play as before.

#### Scenario: The barman is a person

- **WHEN** a world has the NPC `vince` (a `man`, home `{"place": "tavern", "preset": "barman"}`, passive)
- **THEN** it loads with one NPC whose home is the tavern

#### Scenario: Two Vinces

- **WHEN** a world has two NPCs with the id `vince`
- **THEN** loading it fails with "npcs: duplicate id 'vince'"

### Requirement: An NPC at home

The system SHALL place every NPC whose home is the place the party enters and whose fate is neither `dead`, `gone` nor
`joined` there: in place of the preset its home names (that preset's cell and side), or at its own cell on
its own side. It SHALL be named by the NPC's `name`, built from its sheet or creature, with its `attitude` (else the
sheet's; `aggressive` when its fate is `hostile`) and a fresh status. It SHALL carry what its facts say it carries;
with none, its shop's stock and money; with no shop, the replaced preset's own pack; else its sheet's. The replaced
preset's greeting SHALL not be used. The scenario played on its own SHALL keep its plain preset.

#### Scenario: Vince behind the bar

- **WHEN** the party enters the tavern, whose scenario has the preset `barman` at 12,4, and `vince` is at home there
- **THEN** a fighter named Vince stands at 12,4 on the bar's side, passive, and no fighter named after the preset

#### Scenario: The scenario on its own

- **WHEN** the tavern's scenario is played with `--scenario`
- **THEN** the plain `barman` preset is there, not Vince

#### Scenario: Vince is dead

- **WHEN** `vince`'s fate is `dead` and the party enters the tavern
- **THEN** nobody stands at 12,4

### Requirement: World-wide fates

At every moment a place writes its facts (`calm`, `leave_place`, a place's result), each NPC present SHALL get its
fate and carry in the chronicle's `npcs`: dead → `dead`; fled → `gone`; alive with a party fighter in its
`provoked_by` → `hostile` (and stays hostile); and `carry`, its held object and its pack. A place's own facts SHALL
never list an NPC. A `hostile` NPC present SHALL make a peaceful visit open in a fight (`how: grudge`).

#### Scenario: Gone everywhere

- **WHEN** `vince` fled out of the tavern during a fight
- **THEN** his fate is `gone`, and the tavern's own `gone` doesn't list him

#### Scenario: Dez holds a grudge

- **WHEN** Aida Grassi jabbed `dez` and the fight calmed with him alive
- **THEN** his fate is `hostile`, and the next visit to the tavern opens in a fight with Dez aggressive

### Requirement: Joining the party

An NPC that joins (a dialogue's `join`) SHALL leave its home for good (`fate: joined`) and join the party at its end,
played by the player, with its status and what it carries. A join SHALL be refused when the party already has six
living fighters ("the party is full").

#### Scenario: Dez comes along

- **WHEN** the party has two fighters and Aida takes a choice with `join` in Dez's dialogue
- **THEN** the party has three fighters, the third Dez, and the next visit to the tavern has no Dez

