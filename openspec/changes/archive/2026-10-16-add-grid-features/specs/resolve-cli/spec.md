## ADDED Requirements

### Requirement: Cells for objects and landings

`spawn NAME [-n N] --at X,Y` SHALL put the new objects on that cell (default: the free cell nearest the map's centre),
`objects` and `status` SHALL list ground objects with their cells, `act ... --object JSON` SHALL accept `at` (default:
the actor's cell after the move), and `act ... --land X,Y` SHALL choose where a thrown defender lands.

#### Scenario: Spawn by the bar

- **WHEN** `spawn "beer bottle" --at 2,1` is run
- **THEN** the pool has a beer bottle at 2,1
