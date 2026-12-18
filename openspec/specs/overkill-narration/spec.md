# overkill-narration Specification

## Purpose
How far past the death line a kill went, as the prose narrator hears it: the words it is given, and how they set the
severity of the injuries, a finisher's intensity and an autopsy.
## Requirements
### Requirement: The overkill of a kill

`marks.py` SHALL give, for a state and the outcome of a turn played from it, each victim killed by a hit their overkill:
the HP past the death line (−max HP ÷ 2) over max HP, the same action's later blows on the body included, and the
largest damage type of the killing hit. It SHALL be the same figure as the turn's `lumps` mark carries. A death no hit
caused (bleeding, burning, a hold, a fall) SHALL have none.

#### Scenario: A hard kill

- **WHEN** A hits B (max HP 30, at 30) for 75 blunt damage and B dies
- **THEN** B's overkill is 1.0 (30 HP past −15, over 30), by blunt harm

#### Scenario: A flurry on the body

- **WHEN** an action's first blow takes B (max HP 20) 5 HP past the death line and its second does 10 more
- **THEN** B's overkill is 0.75

#### Scenario: Bled out

- **WHEN** B dies of bleeding
- **THEN** B has no overkill

### Requirement: The narrator hears the overkill

The narrator's request SHALL say, for each death of the exchanges it narrates whose overkill is 0.25 or more, how far
past death the killing went, in words with no number, and the kind of harm: from 0.25 far more than it took, from 1.0
the body torn open or broken apart, from 2.5 little of it left whole. Under 0.25 it SHALL say nothing more than today.
It SHALL not depend on the gore flags. The system prompt SHALL tell the model to fit the injuries to it.

#### Scenario: The bands

- **WHEN** requests are built for kills with an overkill of 0.2, 0.25, 1.0 and 2.5
- **THEN** the first says nothing of it, and the others each carry their own band's words, the victim's name and the
  kind of harm, with no digit in that line

#### Scenario: Gore off

- **WHEN** `gore` and `gore_overkill` are false and a kill has an overkill of 1.2
- **THEN** the request still carries its line

#### Scenario: Several dead

- **WHEN** one area action kills B with an overkill of 1.2 and C with one of 0.1
- **THEN** the request carries a line for B and none for C

### Requirement: The overkill and the finisher

A death asked as a finisher, rolled or picked, SHALL stay one whatever its overkill, with its idea when it has one; the
request SHALL ask that the finisher be as devastating as the overkill says. A death with no finisher and an overkill of
1.0 or more SHALL be asked as one the blow itself finishes: a full paragraph of its own, and no further act by the
killer. A death with no finisher under 1.0 SHALL be told as today, its injuries fitted to its band if it has one. The
overkill SHALL NOT be written in the log's `narrate` entries.

#### Scenario: With a finisher

- **WHEN** a kill with an overkill of 1.4 is made a finisher with an idea
- **THEN** the request still asks for the finisher with its idea, says how intense to make it, and doesn't say that the
  blow itself finishes them

#### Scenario: Without one

- **WHEN** the same kill has no finisher
- **THEN** the request says the blow itself is the end, in a full paragraph, with no second act

#### Scenario: Without one, under the line

- **WHEN** a kill with an overkill of 0.6 has no finisher
- **THEN** the request carries its band's line, and doesn't say that the blow itself finishes them

#### Scenario: An older log

- **WHEN** a `narrate` entry recorded before this change, with a picked finisher, is told again
- **THEN** its finisher is read as before and the request carries the kill's overkill

### Requirement: The overkill in an autopsy

The autopsy of someone killed by a hit with an overkill of 0.25 or more SHALL be given the band's words with that blow,
among what they took through the fight, whether or not the turn that killed them is being narrated.

#### Scenario: An old body

- **WHEN** an autopsy alone is asked of B, killed three turns ago with an overkill of 2.6 by slashing harm
- **THEN** the line of the killing turn says that little of the body was left whole

### Requirement: A death with no wound

A death by a `kill` step SHALL be given to the narrator as one that leaves the body whole, with the action's description
as all the blow does, and as one the blow itself finishes. No finisher SHALL be rolled for it; one the player picked
SHALL replace that line. An autopsy SHALL say the same of the killing turn.

#### Scenario: The heart stops

- **WHEN** A kills B with a `kill` step and the finisher chance is 100
- **THEN** the request asks for no finisher, says the body is left whole and quotes the action's description

#### Scenario: A finisher picked by hand

- **WHEN** the player picks a finisher for the same death
- **THEN** the request asks for it, and doesn't say that the body is left whole

#### Scenario: A close look at them

- **WHEN** an autopsy of B is asked
- **THEN** the line of the killing turn says that the body is left whole
