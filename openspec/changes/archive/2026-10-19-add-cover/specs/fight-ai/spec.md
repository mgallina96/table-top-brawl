## ADDED Requirements

### Requirement: Cover in the AI's judgement

The AI SHALL include the defender's cover in the hit odds of a move used from 2 or more cells away, judged from the
cell the actor will act from, and SHALL count a cell with cover against a shooter who can see it as safer than open
ground: the shooter's threat there reduced by `COVER_SHARE` (0.25) per point of cover. A cell out of the shooter's sight
SHALL stay safer than any cover.

#### Scenario: Shooting into cover

- **WHEN** the AI weighs shooting B, who has high cover, against shooting C, who stands in the open, with the same stats
- **THEN** the shot at B has the lower hit chance and the lower worth

#### Scenario: Ducking behind the bench

- **WHEN** a fighter facing a crossbow within throw range can reach either an open cell or a cell behind a bench (on the shooter's line), both equally far from the shooter
- **THEN** the cell behind the bench has the lower exposure
