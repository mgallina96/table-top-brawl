## ADDED Requirements

### Requirement: Group fights

The rating SHALL play fights between two sides of any size (a skirmish): fresh copies of every fighter, each side on a
column of the arena (or the given map), the two columns 4 cells apart, members spread along their column from the
centre row, the columns swapped every other seed; initiative order; each turn by the duel's picker under neutral
styles, with upkeep for a fighter who can't act; a side out when every member is down, dead, out cold or fled, a win
for the other side; no end within 120 turns times the fighters over two a draw. A one-on-one rating SHALL still be
played by the duel, unchanged.

#### Scenario: A side is out

- **WHEN** a skirmish's last standing member of one side goes down
- **THEN** the skirmish ends as a win for the other side

#### Scenario: Two against one

- **WHEN** two level-5 baselines skirmish against one level-5 baseline over 20 seeds
- **THEN** the pair scores above one half

### Requirement: Party level

The rating SHALL rate a party as the level `L` of a same-size party of baselines with every stat at `L` that it ties
with in skirmishes on the arena, walking the ladder and interpolating as the duel rating does, with its range. A party
of one SHALL be rated by the duel rating. The result SHALL say "level L for N".

#### Scenario: A party of one

- **WHEN** a party of Aida Grassi alone is rated
- **THEN** its level and range equal Aida's duel rating

#### Scenario: Baselines rate themselves

- **WHEN** a party of three level-6 baselines is rated with 20 skirmishes a rung
- **THEN** it rates within 1 of 6, "for 3"

### Requirement: Scenario level

The rating SHALL rate a scenario as the level `L` at which a party of baselines with every stat at `L`, one per slot of
its party side (or the size given), wins it half the time (draws as half), playing it out as the difficulty does,
walking the ladder from level 5 and interpolating, with its range; it SHALL say "level L for N". A scenario with no slot
on its party side (and no size given) SHALL not be rated ("no party side").

#### Scenario: Wolves for three

- **WHEN** Wolves in the Park is rated with 8 runs a rung
- **THEN** the result is a level with a range, "for 3"

#### Scenario: No party side

- **WHEN** a scenario whose slots are all on other sides than the one given is rated for that side
- **THEN** it isn't rated, with "no party side"

### Requirement: Pack figure

The rating SHALL report how many copies of a creature (or any sheet) fight like one level-5 person: groups of 1 to 6
copies (named "Wolf", "Wolf 2", ...) skirmish against one level-5 baseline at the reference rung only, and the figure is
the smallest group scoring at least one half, or "more than 6".

#### Scenario: Strong alone

- **WHEN** a level-8 baseline gets a pack figure
- **THEN** the figure is 1

#### Scenario: Weak alone

- **WHEN** a level-2 baseline gets a pack figure
- **THEN** the figure is 2 or more, or "more than 6"

### Requirement: Quick comparison

The rating SHALL compare a party's level with a scenario's level for the same number of fighters without playing
anything: with `d` the party's level minus the scenario's, `trivial` when `d >= 2`, `easy` when `0.5 <= d < 2`, `hard`
when `-1 <= d < 0.5`, `deadly` when `d < -1`, called an estimate. For different numbers it SHALL refuse ("simulate: the
party has 2, the scenario rates for 3").

#### Scenario: Comfortably stronger

- **WHEN** a party of 3 at level 7.5 is compared with a scenario at level 5.2 for 3
- **THEN** the estimate is `trivial`

#### Scenario: Different sizes

- **WHEN** a party of 2 is compared with a scenario rated for 3
- **THEN** it is refused with "simulate: the party has 2, the scenario rates for 3"

### Requirement: Roster comparison

The rating SHALL be able to measure a sheet against a roster of sheets, the sheet itself left out (by path, else by
name): 20 fixed-seed duels against each member (overridable), every fighter fresh and playing their own actions and
tags; it SHALL report how many members it beats (a score of at least one half, draws as half) out of the roster's size,
and its overall score. The ladder level SHALL not change.

#### Scenario: Not its own opponent

- **WHEN** a sheet of the fixture fighters folder is rated against that folder
- **THEN** the roster size reported is the folder's sheet count minus one

#### Scenario: Strong beats more

- **WHEN** a level-9 baseline and a level-2 baseline are each rated against the fixture fighters folder
- **THEN** the level-9 baseline beats more members

### Requirement: Actions the reference opponent can't be the target of

Every rating SHALL report the character's own actions whose defender requirements the reference opponent (a medium
humanoid with no tags) can never meet (`target_tags`, every entry of `target_tags_any`, `target_type`, `target_size`,
`target_vs_self`), each with the requirement in words, and their share of the character's own actions.

#### Scenario: A move for beasts

- **WHEN** a character has an own action with `target_type: ["beast"]` among four own actions
- **THEN** the rating lists it as never usable against the reference opponent, and a share of 25%

#### Scenario: Nothing gated

- **WHEN** none of a character's own actions has a defender requirement
- **THEN** the rating reports no gated actions

### Requirement: Tag-matched ladder

The rating SHALL be able to walk the ladder against baselines carrying the tags the character's actions ask of a
defender (every `target_tags` entry and the first entry of each `target_tags_any`), never a tag one of its actions
excludes with `target_tags_not`, with the same seeds as the plain ladder, and report that level next to the plain one.
Without the option the plain ladder and its numbers SHALL be unchanged.

#### Scenario: Gated moves get used

- **WHEN** a character with an own action needing `target_tags: ["armored"]` is rated on the tag-matched ladder
- **THEN** that action is among the actions used in the breakdown

#### Scenario: An excluded tag is never given

- **WHEN** one of the character's actions asks for `armored` and another excludes it with `target_tags_not`
- **THEN** the baselines get no `armored` tag

### Requirement: Ratings on a map and in a scene

Duels and skirmishes SHALL accept a map (default the arena) and a set of scene tags (default none), given to every
fight's state and to the picker's legality checks. With neither, every result SHALL be identical to a rating without
them.

#### Scenario: Throwing dirt

- **WHEN** a character with `throw_dirt` (which needs the scene tag `blinding`) is rated with `blinding`
- **THEN** `throw_dirt` is among the actions used in the breakdown, and without `blinding` it never is

#### Scenario: Default unchanged

- **WHEN** a sheet is rated with no map and no scene tags given
- **THEN** its level, rungs and breakdown are identical to its rating before this change

### Requirement: Progressive group ratings

Party levels, scenario levels, pack figures and roster comparisons SHALL call the progress callback after every rung,
group or roster member, stop and return nothing when the stop callback returns true, and give the same result for any
number of jobs.

#### Scenario: A scenario level stopped

- **WHEN** the stop callback turns true during a scenario level's second rung
- **THEN** the rating returns nothing

## MODIFIED Requirements

### Requirement: Command line

The system SHALL rate sheet files, common creatures (`--creature ID`) and baselines (`--level N`) with `-n` duels
per rung, printing per character the level, range, beyond note, stat sum and tier, and a line with the level-5
breakdown (won/lost/drawn, damage per turn, top five actions). It SHALL also take: `--party NAME` (repeatable: a
sheet's name or path, or `creature:ID`), printing the party's level for its size; `--scenario NAME` with a party,
printing the difficulty (score, band and range, deaths, down share, knockdowns, HP left, rounds) and a line per fighter,
and without a party the scenario's level; `--side SIDE` and `--size N` for the scenario; `--party-status FOLDER`, the
party taken as it is from a campaign folder's `campaign.json` (its living party, its carried statuses); `--quick`,
the comparison of the party's and the scenario's levels instead of a difficulty; `--pack`, the pack figure of every
`--creature`; `--roster DIR`, a roster line under every rated sheet; `--match-tags`, the tag-matched level next to the
plain one; `--map NAME` and `--env TAGS` for every duel and skirmish. `-n` SHALL be the runs of a difficulty or a
roster comparison and the duels, skirmishes or runs per rung of a ladder.

#### Scenario: Rating a baseline from the CLI

- **WHEN** `uv run fights-rating --level 5 -n 6` runs
- **THEN** it prints a line for "baseline 5" and exits 0

#### Scenario: A party in a scenario

- **WHEN** `uv run fights-rating --party "Aida Grassi" --party "Zoie Ross" --scenario "Dogs in the Alley" -n 8` runs
- **THEN** it prints the score, the band with its range, the deaths, and a line each for Aida, Zoie and the dogs, and
  exits 0

#### Scenario: A scenario alone

- **WHEN** `uv run fights-rating --scenario "Wolves in the Park" -n 4` runs
- **THEN** it prints the scenario's level "for 3" and exits 0

#### Scenario: A pack

- **WHEN** `uv run fights-rating --creature rat --pack -n 6` runs
- **THEN** it prints the rat's level and its pack figure, and exits 0
