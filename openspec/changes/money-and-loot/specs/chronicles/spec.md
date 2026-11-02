## MODIFIED Requirements

### Requirement: A peaceful visit's entries

A peaceful place's visit SHALL write these chronicle entries, and only these: `enter` (as today, the whole living
party), `talk` (fighter, preset, choice), `take` (fighter, object, how many of a stack, and `from`: the container's
name when it was looted from one), `unlock` (fighter, container, whether the lock gave), `brawl` (who started it and
how: `attack`, `greeting`, `trigger` or `grudge`), `calm` (the place's facts), `leave_place` (the party's statuses,
settled, and the place's facts) and, for a lost fight, `place_result` (as today, with the place's facts).
`leave_place` SHALL clear the place in progress and put the party where it entered from, without marking the place
done. Undo in peace SHALL take back an `unlock` with its fight-log entry, as it takes back a `take`.

#### Scenario: A quiet visit

- **WHEN** the party enters the tavern, walks around, talks to nobody and leaves
- **THEN** the chronicle has exactly two new entries, `enter` and `leave_place`

#### Scenario: Robbing the till

- **WHEN** in peace Aida Grassi forces the till and takes its money
- **THEN** the chronicle has an `unlock` entry (the lock gave) and a `take` entry with `from` "till", and the narration
  says "Aida Grassi gets the till open." and "Aida Grassi takes some dollars from the till."
