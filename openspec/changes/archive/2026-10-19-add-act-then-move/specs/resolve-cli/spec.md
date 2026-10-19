## MODIFIED Requirements

### Requirement: Maps and moves on the command line

The global `--map PATH` SHALL choose the map (default `data/maps/arena.json`). `act` SHALL take `--to X,Y` (the move before
the action, or the destination of a dash or disengage), `--then X,Y` (the move after the action) and `--away X,Y`
(where a slipping-away action ends). A `--then` the action refuses SHALL be a blocked action (exit 1, nothing
written); one dropped after the roll SHALL leave the actor where the action left them, saved there, the outcome
reporting `then_blocked`. When any sheet in the scene isn't placed, `act` and `options` SHALL exit 1 with
`{"error": "not placed", "names": [...]}` and write nothing. `options` SHALL list the cells the actor can reach and
judge actions from the actor's current cell.

#### Scenario: Move and act

- **WHEN** `act a.json jab b.json --to 4,5` is run and 4,5 is reachable and next to B
- **THEN** A's position is saved as 4,5 and the jab is resolved

#### Scenario: Unplaced

- **WHEN** `act a.json jab b.json` is run and B has no position
- **THEN** it exits 1 with "not placed" naming B

#### Scenario: Act, then move

- **WHEN** `act aida_grassi.json jab zoie_ross.json --then 4,1` is run with Aida Grassi on 3,2 and Zoie Ross on 4,2
- **THEN** the jab is resolved, Aida Grassi's position is saved as 4,1 and the outcome has `moved_after` from 3,2 to
  4,1

#### Scenario: A dash refuses a second move

- **WHEN** `act aida_grassi.json close_in zoie_ross.json --then 3,5` is run
- **THEN** it exits 1 with `{"error": "action not allowed", "reason": "close_in carries the whole move: no move after
  it", ...}` and the fight's state is unchanged

#### Scenario: Dropped after the roll

- **WHEN** `act aida_grassi.json shove zoie_ross.json --then 4,4 --seed N` is run with Aida Grassi on 3,4, Zoie Ross on
  4,4, and the shove misses
- **THEN** Aida Grassi's position is saved as 3,4 and the outcome's `then_blocked` is "can't reach 4,4 after the
  action: taken by Zoie Ross"
