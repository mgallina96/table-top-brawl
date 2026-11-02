# world-rest Specification

## Purpose
TBD - created by archiving change rest-and-risk. Update Purpose after archive.
## Requirements
### Requirement: Short-turn and long-turn maps

An overworld map whose turn is one half-day SHALL be a short-turn map; one whose turn is longer SHALL be a long-turn
map. The clock SHALL be counted in half-days, `n`: day `n // 2 + 1`, the night half when `n` is odd.

#### Scenario: A city and a region

- **WHEN** a world's city map has a turn of one half-day and its region map a turn of fourteen
- **THEN** the city is a short-turn map and the region a long-turn map

### Requirement: Waiting

`wait` on an overworld map SHALL keep the party on its cell and advance the clock by the map's turn. On a short-turn
map, when the party's short rest is ready, it SHALL give every living party fighter half their max HP (rounded down)
on top of their HP, never above the max, and the short rest SHALL no longer be ready; when it isn't ready, the wait
SHALL only advance the clock. The short rest SHALL be ready when a chronicle starts and after every full sleep.

#### Scenario: A short rest

- **WHEN** Aida Grassi (max HP 28) is at 6 HP, the short rest is ready, the clock is at 4 (day 3, day half) on a
  short-turn map, and the party waits
- **THEN** she is at 20 HP, the clock is at 5 (day 3, night), and the short rest is not ready

#### Scenario: Never above the max

- **WHEN** a fighter with max HP 28 is at 20 HP and the party waits with the short rest ready
- **THEN** they are at 28 HP

#### Scenario: A second wait

- **WHEN** the party waits twice on a short-turn map after a full sleep
- **THEN** only the first wait heals, and the clock moved two halves

### Requirement: Sleeping

`sleep` SHALL be offered on any cell of a short-turn overworld map and refused on a long-turn map ("a long turn sleeps
already"). A sleep that isn't interrupted SHALL give every living party fighter their HP and stamina in full, remove
their conditions except `wounded`, keep their knockdowns, give them back every action charge, make the short rest ready, and set the clock to the next
day's day half, `2 * (n // 2 + 1)`, from either half.

#### Scenario: A full night

- **WHEN** Aida Grassi (max HP 28) is at 9 HP with two knockdowns and `wounded`, the clock is at 5 (day 3, night), and
  the party sleeps on a cell of risk `0`
- **THEN** she is at 28 HP with full stamina, two knockdowns and `wounded`, the short rest is ready, and the clock is
  at 6 (day 4, day half)

#### Scenario: Sleeping by day

- **WHEN** the clock is at 4 (day 3, day half) and the party sleeps undisturbed
- **THEN** the clock is at 6 (day 4, day half)

#### Scenario: No sleep on the region map

- **WHEN** the party is on a long-turn map and asks to sleep
- **THEN** it is refused with "a long turn sleeps already" and the chronicle is unchanged

### Requirement: Long turns include the nights' sleep

On a long-turn map, every move and every wait SHALL advance the clock by the map's turn, roll for an encounter (see
`world-encounters`), and then, unless an encounter was lost, apply a full sleep's effects to the living party (as
`sleep`, but without moving the clock again) and make the short rest ready.

#### Scenario: A week on the road

- **WHEN** a fighter (max HP 28) is at 10 HP and the party moves one turn on a region map with a turn of fourteen,
  with the clock at 4, and the encounter roll misses
- **THEN** they are at 28 HP, the short rest is ready, and the clock is at 18

### Requirement: No healing between fights in a world

In a world, a fight SHALL give the party no HP back when it ends: each living party fighter SHALL leave it with the HP
they ended with (the chronicle's floor applied), and only waiting and sleeping heal. Campaigns SHALL keep their
recovery between steps unchanged.

#### Scenario: Hurt after a fight

- **WHEN** Aida Grassi (max HP 28) ends a location's fight at 6 HP in a world
- **THEN** she is at 6 HP on the overworld map afterwards

### Requirement: Tending the party on the map

`use` on an overworld map SHALL let a living party fighter play a limited `recovery` action on themselves or on another
living party fighter, outside a fight. A limited action has `charges`, a `use_held` step (a consumable) or
`requires.target_has` including `down`; an unlimited one SHALL not be offered outside a fight, whatever it does. Charges
SHALL be spent as in a fight: the party stands together, so range is ignored, the action's cost and stamina are not
spent, and the action resolves through the rules with the chronicle's `Dice`, logged as one chronicle entry. A
consumable SHALL be used from the actor's hand or pack (taken from the pack for the use and put back while uses are
left). It SHALL not move the clock and SHALL not roll for an encounter. An action that the rules refuse SHALL be
refused with the rules' reason and leave the chronicle unchanged. A full sleep (uninterrupted, or a long turn's) SHALL
clear every living party fighter's `mended` and `charges_used`.

#### Scenario: A kit by the fire

- **WHEN** Aida Grassi has one knockdown and `wounded`, Zoie Ross has a first aid kit in her pack, and on the map Zoie
  uses it on Aida
- **THEN** Aida has no knockdown and isn't wounded, the kit is back in Zoie's pack with 2 uses, and the clock hasn't
  moved

#### Scenario: Tomorrow, then

- **WHEN** Aida was patched up on the map, and Zoie tries `patch_up` on her again before a sleep
- **THEN** it is refused with "already patched up today"; after the party sleeps it is legal again

#### Scenario: No free top-up

- **WHEN** Aria Calder has `field_dressing` without `charges` and the party is on the map
- **THEN** `use` doesn't offer `field_dressing`; with `"charges": 2` it is offered, twice, and again after a sleep

#### Scenario: Only recovery

- **WHEN** a party fighter picks `use` on the map
- **THEN** only their `recovery` actions (and consumables they carry) are offered, never a strike

