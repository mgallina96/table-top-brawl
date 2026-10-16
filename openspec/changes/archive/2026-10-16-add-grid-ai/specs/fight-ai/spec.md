## MODIFIED Requirements

### Requirement: Legal moves are listed per action, target, object and named character

The system SHALL list legal (destination, action, target, object, named character) moves for the actor using the
engine's legality check: self actions once per destination, a pick-up once per kind of object within reach of a
destination (by name), opponent actions once per living target other than the actor and destination. For each
action and target it SHALL keep at most 3 destinations from which the action is legal, the best by a positional score
(flanking, fewest other enemies adjacent, a wall next to the target for wall moves, a straight run-up for charges,
fewest steps), and it SHALL add pure movement moves: stay, the safest cell, toward the nearest exit, toward the best
object, next to an ally who is held. A free mode SHALL ignore any compulsion the actor is under.

#### Scenario: One pick-up per kind

- **WHEN** two small stones and a brick lie within reach
- **THEN** the pick-up is offered twice: one small stone and the brick

#### Scenario: Every suggestion is legal

- **WHEN** suggestions are listed for any scene
- **THEN** the engine's legality check accepts each one as given, destination included

#### Scenario: Walk up and punch

- **WHEN** the only opponent stands 3 cells away and the actor has speed 4
- **THEN** jab is offered from cells next to the opponent

## ADDED Requirements

### Requirement: Position is part of a move's worth

A move's value SHALL subtract the exposure of its destination (enemies who can act and could reach a cell next to it
on their next move, weighted by their potential), SHALL count the flanking bonus through the exact odds, and SHALL
compute potentials from the destination with one free move. Movement toward an object or an exit SHALL be worth its
use next turn, marked `LATER`.

#### Scenario: Don't stand between two wolves

- **WHEN** jab is legal on Wolf from a cell next to both wolves and from a cell next to one of them
- **THEN** the cell next to one wolf scores higher

#### Scenario: Flank

- **WHEN** an ally stands next to the target and the actor can reach the opposite cell or a side cell
- **THEN** the opposite cell scores higher for an opposed attack
