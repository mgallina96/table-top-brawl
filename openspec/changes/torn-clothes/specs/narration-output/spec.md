## MODIFIED Requirements

### Requirement: Where a blow is aimed

An opponent action with `hit_spot` SHALL take a `spot` with its command: where on the body it is aimed, in words. The
summary SHALL say it after the action and its object (" aimed at the jaw"), on a hit and on a miss, once for an action of
several hits. It SHALL be kept in the log and change no roll, damage or condition; the rip a hit leaves is on the part it names (torn-clothes, Where a hit tears). A `spot` SHALL be refused for an action
without `hit_spot`, and when it is over 80 characters or has a digit, a full stop or the words "turn" or "round".
`hit_spot` on any other action SHALL be refused by validation. The AI SHALL never give one.

#### Scenario: Aimed at the jaw

- **WHEN** A jabs B with `spot` "the jaw", landing, then missing
- **THEN** the summaries have "jab aimed at the jaw against B: " and "jab aimed at the jaw against B, but it misses", with
  the same dice, events and states as without it but for the place of the rip, and a replay of the log says the same

#### Scenario: Several blows

- **WHEN** a flurry is thrown with `spot` "the ribs"
- **THEN** the summary says "aimed at the ribs" once

#### Scenario: A spot refused

- **WHEN** a `spot` is given to an action without `hit_spot`, or has a digit, a full stop, "turn" or over 80 characters
- **THEN** the command isn't legal and the reason says why
