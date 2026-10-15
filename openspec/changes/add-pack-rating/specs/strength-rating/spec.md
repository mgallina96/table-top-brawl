## ADDED Requirements

### Requirement: Group rating

The rating SHALL rate a group of characters fighting as one side against a single reference opponent with every
stat at N, walking the same ladder as the single rating and reporting the level at which the group wins half of its
fights. Fights SHALL follow the fight loop's rules for any number of fighters: initiative order, skipped turns
through `upkeep()` for fighters who can't act or are stuck in a compulsion, `cleanup()` after every turn, and a side
losing when every member is down, dead, out cold or has fled.

#### Scenario: Two wolves rate higher than one

- **WHEN** a group of two wolves and a single wolf are rated with the same number of fights per rung
- **THEN** the group's level is higher than the single wolf's level

#### Scenario: Packmates help each other

- **WHEN** a group of rats (which have an ally buff, `swarm_bolstering`) is rated
- **THEN** the AI uses the buff on a packmate in at least some fights, and the group rates higher than one rat

#### Scenario: A side is out

- **WHEN** every member of the group is down, dead, out cold or has fled
- **THEN** the fight ends as a win for the reference opponent

### Requirement: Pack size figure

The rating SHALL report how many copies of a creature fight like one person of the reference level: the smallest
group size, up to a maximum, whose score at the reference rung is at least 50%, or that no group up to the maximum
gets there.

#### Scenario: Weak creature

- **WHEN** a creature that rates below the reference level alone is given a pack size figure
- **THEN** the figure is a group size of two or more, or "more than the maximum"

#### Scenario: Strong creature

- **WHEN** a creature that already rates above the reference level alone is given a pack size figure
- **THEN** the figure is one

### Requirement: Group ratings are repeatable and leave single ratings unchanged

Group ratings SHALL use fixed seeds, so the same group always gets the same result, and adding them SHALL NOT change
any single-character rating.

#### Scenario: Same group, same result

- **WHEN** the same group is rated twice with the same settings
- **THEN** both results are identical

#### Scenario: Single ratings untouched

- **WHEN** the roster is rated before and after this change
- **THEN** every single-character rating is identical
