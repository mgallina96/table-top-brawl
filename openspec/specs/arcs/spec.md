# arcs Specification

## Purpose
TBD - created by archiving change arcs. Update Purpose after archive.
## Requirements
### Requirement: Arc records

A world SHALL accept an optional `arcs` list: each arc has an `id` (snake_case, unique among the world's ids), a
`campaign` (resolved like `--campaign`), an optional `start` (`"talk"`, the default; `"begin"`; `{"flag": name}`;
`{"enter": place id}`) and `places` (an object mapping every step id of the campaign to a place id of the world). The
campaign file SHALL stay unchanged and playable on its own.

#### Scenario: Night Shift in Harbor County

- **WHEN** a world's arc `night_shift` names the Night Shift campaign and maps `alley`, `park` and `mezzanine` to the
  places `back_alley`, `the_park` and `the_warehouse`
- **THEN** the world loads with one arc, and the Night Shift campaign still starts with `--campaign "Night Shift"`

### Requirement: Arc checks

The world lint SHALL refuse an arc whose campaign doesn't resolve or fails its own lint, a step missing from `places`,
a `places` key that is not a step, a place id the world doesn't have, a `start` naming an unknown place, and an arc id
that clashes with another world id; it SHALL warn when two arcs map steps to one place and when a world flag name
contains a dot.

#### Scenario: A step with nowhere to happen

- **WHEN** `night_shift`'s `places` has no `mezzanine`
- **THEN** the world lint has the error "arcs: night_shift: step 'mezzanine' has no place"

#### Scenario: Two stories in one bar

- **WHEN** two arcs map a step each to `the_lantern`
- **THEN** the lint warns "arcs: the_lantern hosts steps of night_shift and dock_war"

### Requirement: Starting an arc

An arc SHALL start once: with `begin` when the chronicle starts; with `{"flag": name}` after the entry that sets that
flag; with `{"enter": place}` on `enter` to that place, before the place is played; with `talk` only through a
dialogue's `start_arc`. Starting SHALL make the campaign's `start` step pending at its place (the clock noted as its
`since`), or end the arc at once if `start` is an ending.

#### Scenario: From the beginning

- **WHEN** a chronicle starts on a world whose arc has `"start": "begin"`
- **THEN** the arc is started and its first step is pending at its place

#### Scenario: Walking in on it

- **WHEN** an arc has `"start": {"enter": "back_alley"}`, its first step is at `back_alley`, and the party enters
  `back_alley`
- **THEN** the arc starts and the step's scenario is played at once

### Requirement: A pending step replaces its place

`enter` on an entry to a place with a pending arc step (the first arc in the world's order, when several) SHALL play
that step's scenario instead of the place's own, as a straight fight, even at a peaceful place or a done place, with
the step's side and briefing; its outcome SHALL be recorded as a `place_result` naming the arc and the step, and the
place's own state SHALL not change. Once no step is pending there, `enter` SHALL play the place as before.

#### Scenario: The alley tonight

- **WHEN** `night_shift`'s `alley` is pending at `back_alley` and the party enters it
- **THEN** the alley step's scenario is played with its briefing, and after a win `back_alley` is not marked done

#### Scenario: A brawl at the Lantern

- **WHEN** an arc step is pending at the peaceful `the_lantern`
- **THEN** entering it starts the step's fight at once, with no peace

### Requirement: Steps advance the arc

A step's result SHALL be the campaign's (`win` or `lose`), its `sets` SHALL set the arc's flags, its `joins` SHALL
join the party (skipped with a journal warning beyond six), and its `next` SHALL be followed as in a campaign: a step
becomes pending at its place, an ending ends the arc with that ending's result and text.

#### Scenario: Sparing the boss

- **WHEN** the alley is won with its preset `boss` alive, its `sets` are `[{"flag": "boss_spared", "when": {"alive":
  "boss"}}]` and its `next` goes to `park` with `"flags": ["boss_spared"]`
- **THEN** the world flags hold `night_shift.boss_spared` and `park` is pending at `the_park`

#### Scenario: An ending

- **WHEN** a step's `next` goes to the ending `dawn` (a win)
- **THEN** the arc is over with `dawn`'s text, and no step of it is pending anywhere

### Requirement: Deadlines

In a world, a step pending with a `deadline` of N days SHALL be late once the clock reaches its `since` plus 2 × N
half-days, checked in every command that moves the clock, after the clock moves and before an encounter is rolled; a
step whose fight is in progress SHALL never be late. A late step SHALL take the first `next` option with `"result":
"late"` whose flags hold, else end the arc at the built-in ending `too_late` (lose, "Too late."). The command's entry
SHALL record the lateness, so replay applies it and undoing the command takes it back.

#### Scenario: Two days to reach the park

- **WHEN** `park` has `"deadline": 2`, became pending at clock 4, and the party waits on the city map until the clock
  reaches 8
- **THEN** the arc takes `park`'s late option and goes to the ending `too_late_park`, and the wait's entry records it

#### Scenario: Just in time

- **WHEN** the party enters `the_park` at clock 7 with the same deadline
- **THEN** the step is played, and its fight lasting past clock 8 doesn't make it late

#### Scenario: Taking back the wait

- **WHEN** the wait that made `park` late is undone
- **THEN** `park` is pending again with its `since` at 4

### Requirement: Arc flags

An arc's flags SHALL be stored among the chronicle's flags as `<arc id>.<flag>`. In an arc's `sets`, `next` and
`joins`, a plain name SHALL mean the arc's own flag, `world.<flag>` a world flag and `<arc id>.<flag>` another arc's.
A `{"flag": ...}` hook SHALL use the full name.

#### Scenario: Reading a world flag

- **WHEN** a step's `next` has an option with `"flags": ["world.heard_about_alley"]` and the world flag
  `heard_about_alley` is set
- **THEN** that option matches

### Requirement: The journal

`j` on the world screen SHALL open the journal: per started arc its campaign's name, its story so far (each step
played with its place, result and text), then the pending step's briefing, its place's name and, with a deadline,
"until the night of day N", or the ending's text and result once over, or "stalled". In the player view an entry
leading to a place with a pending step SHALL be marked on the map when seen. The DM view SHALL add arc and step ids.

#### Scenario: Looking it up

- **WHEN** `night_shift` has the alley won and `park` pending with a deadline, and the player presses `j`
- **THEN** the journal shows Night Shift, the alley with its win text, the park's briefing, "The park" and the day it
  is due

### Requirement: Arcs survive an edited world

On load, an arc the world no longer has SHALL have its state dropped with a warning. An arc whose campaign doesn't
resolve, whose current step the campaign no longer has, or whose current step's place is gone SHALL be stalled (a
warning naming it; never pending, never late, "stalled" in the journal) until a load finds it whole, which SHALL clear
the stall and restart its `since` at that load's clock.

#### Scenario: The park was deleted

- **WHEN** a chronicle has `park` pending and the campaign no longer has that step
- **THEN** the load warns "arcs: night_shift: step 'park' no longer exists: stalled" and the journal shows the arc as
  stalled

#### Scenario: Back again

- **WHEN** the step comes back in the campaign and the chronicle is loaded at clock 12
- **THEN** the arc is no longer stalled and `park` is pending with `since` 12

### Requirement: The narrator tells arcs

The chronicle's words SHALL tell an arc starting ("A new story begins: Night Shift."), a step's result (its `win_text`
or `lose_text`, else the outcome's text), a late step ("Too late: " and the missed step's briefing) and an arc's end
(its name and the ending's text), with no digits and never "turn".

#### Scenario: Too late

- **WHEN** `park` becomes late
- **THEN** the narration has a line starting "Too late:" with no digit in it

