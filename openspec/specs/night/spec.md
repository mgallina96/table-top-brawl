# night Specification

## Purpose
TBD - created by archiving change night-that-matters. Update Purpose after archive.
## Requirements
### Requirement: Sight at night

On an overworld map whose turn is one half-day, the cells a move sees SHALL be those within the map's `night_sight`
when the move starts at night (the clock before the move is odd), else within its `sight`; arriving on such a map
(entering or leaving into it) SHALL see within `night_sight` when the clock is at night. A map's `night_sight` SHALL
default to half its `sight`, rounded down, at least 1. A long-turn map SHALL always use its `sight`.

#### Scenario: Seen less at night

- **WHEN** the party on a half-day map with sight 2 and no `night_sight` moves from 4,6 to 6,6 with the clock at 5
- **THEN** 7,6 is seen and 8,6 is not

#### Scenario: Seen as by day

- **WHEN** the same move starts with the clock at 4
- **THEN** 8,6 is seen

#### Scenario: A lit city

- **WHEN** a half-day map has sight 2 and `night_sight` 2, and the party moves at night
- **THEN** it sees as far as by day

#### Scenario: The region keeps its sight

- **WHEN** the party arrives on a long-turn map with sight 3 while the clock is odd
- **THEN** every cell within 3 of its cell is seen

### Requirement: People at night

When a peaceful place opens with the clock at night, a preset whose `night` is `absent` SHALL not be placed, and one
whose `night` is `asleep` SHALL be placed as usual, prone, and marked asleep (the status key `asleep`, saved with the
place's fight, so a resume keeps it). A preset with no `night` or `present` SHALL be placed as by day. By day `night`
SHALL change nothing. An absent preset SHALL not be a fact of the place: on a later visit by day it is there. A
sleeper SHALL not be offered for trading, and talking to them SHALL wake them (a `wake` entry, "<who> wakes up.", the
preset said as the chronicle says presets: "The barman", an NPC by its name), after which the talk goes on as usual;
undo in peace SHALL put them back to sleep. A fight starting in the place, by any trigger, SHALL wake every sleeper,
each starting the fight prone and with `dazed` for one turn ("<who> wakes with a start."). An NPC record
(`npcs-and-shops`) SHALL accept the same `night` (else its preset's) and follow the same rules at its home.

#### Scenario: Gone home

- **WHEN** the party enters the fixture tavern at night and its `regular` has `"night": "absent"`
- **THEN** the regular isn't on the map, and entering again by day she is

#### Scenario: Asleep behind the bar

- **WHEN** the party enters the tavern at night and the `barman` has `"night": "asleep"`
- **THEN** the barman is on his cell, prone, drawn with a "z" as his label's second character, and trading with him
  isn't offered

#### Scenario: Woken by a word

- **WHEN** Aida talks to the sleeping barman
- **THEN** the chronicle has a `wake` entry, the log says "The barman wakes up.", and his greeting follows; undo puts
  him back to sleep

#### Scenario: Caught napping

- **WHEN** at night Aida attacks the bouncer while the barman sleeps
- **THEN** the fight starts with the barman awake, prone and dazed, and the log says "The barman wakes with a start."

#### Scenario: Resumed in the night

- **WHEN** the party quits in the tavern at night with the barman asleep and resumes
- **THEN** the barman is still asleep

### Requirement: Fights in the dark

A fight that starts while the clock is at night SHALL have the scene tag `dark` among its tags: a straight place
entered at night, a peaceful place's fight started at night, and an encounter during a sleep. A fight that starts by
day, and a long turn's encounter, SHALL not. `dark` SHALL be a known scene tag, so `requires.env_tag: "dark"` is
accepted by the lint and the editor.

#### Scenario: A night in the alley

- **WHEN** the party enters the straight fixture place `anchor` with the clock at 3
- **THEN** the fight's scene tags include `dark`

#### Scenario: Ambushed in camp

- **WHEN** a sleep's encounter starts its fight
- **THEN** the fight's scene tags include `dark`

#### Scenario: A night-only action

- **WHEN** an action has `"requires": {"env_tag": "dark"}`
- **THEN** the lint accepts it, and it is legal only in a fight with the tag `dark`

### Requirement: Nightfall and daybreak

A `move` or `wait` entry whose clock goes from a day half to a night half SHALL be told with "Night falls." after its
own line, and one going from a night half to a day half with "Day breaks."; a sleep SHALL keep its own words. A long
turn SHALL tell neither.

#### Scenario: Walking into the night

- **WHEN** the party moves on a half-day map with the clock at 4
- **THEN** the chronicle's narration has the move's line, then "Night falls."

#### Scenario: Waiting for morning

- **WHEN** the party waits with the clock at 5
- **THEN** the narration has the wait's line, then "Day breaks."

### Requirement: Roaming groups at night

On an overworld map whose turn is one half-day, a roaming group's token SHALL notice the party at night (a command
that starts at night, and a sleep) only within half its sight, rounded down, at least 1; by day and on a long-turn map
within its sight. The player SHALL see a token within the party's sight now: the map's `night_sight` at night on a
half-day map, else its `sight`.

#### Scenario: Wolves notice less at night

- **WHEN** a wolf with sight 4 stands four cells from the party on a half-day map and the party waits at night
- **THEN** the wolf doesn't see the party and wanders (the roll `roam`), and the same wait by day makes it chase

#### Scenario: A token in the dark

- **WHEN** the party stands on a half-day map with sight 2 at night, a wolf next to it and another two cells away
- **THEN** the player sees only the one next to it, and by day both

