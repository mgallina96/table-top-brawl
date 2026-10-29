## MODIFIED Requirements

### Requirement: Tournament state and resume

A tournament SHALL live in a folder of its own under the logs folder: its state (the tournament as loaded, the seed and
how far its generator has drawn, a round robin's schedule and table coin, every round's or matchday's pairs, sides,
byes and results with how each was won, the fighters' statuses and knockdowns at each match's start, the current
match) and one fight folder per match played (not per walkover). Each fighter record SHALL carry an `id`: the stem of
the sheet file its matches load (its own sheet, else its `participants/` copy), and the state SHALL key fighters by
that id (entrants' `members`, `status`, `control`, `killed`, each match's `fighters`, `sides` and
`start_knockdowns`), while entrants stay keyed by entrant name. The state SHALL be written with `"version": 2`, saved
when a match starts, when its outcome comes, and between rounds. Resuming the tournament folder SHALL go back to the
bracket, or into the unfinished match from its fight folder. A state saved before formats existed SHALL load as a
knockout of participants; a state without `version` SHALL have its fighter names translated to ids through its own
fighter records.

#### Scenario: Quit between matches

- **WHEN** the player quits at the bracket after the first match of round 1 and resumes the tournament folder
- **THEN** the bracket shows that match's result and the second match is next

#### Scenario: Quit mid-match

- **WHEN** the player quits during a match and resumes the tournament folder
- **THEN** the match goes on from its fight folder, and its outcome is recorded in the tournament

#### Scenario: Quit mid round robin

- **WHEN** the player quits a round robin on matchday 2 and resumes it
- **THEN** the table, the rest of the schedule and the byes are the same as before the quit

#### Scenario: A numbered copy

- **WHEN** a tournament enters `aida_grassi.json` twice, as "Aida Grassi" and "Aida Grassi 2"
- **THEN** their ids are `aida_grassi` and `aida_grassi_2` (the `participants/aida_grassi_2.json` copy)

#### Scenario: An old tournament state

- **WHEN** a `tournament.json` without `version` has `"status": {"Aida Grassi": {...}}` and `"killed": ["Zoie
  Ross"]`, and it is resumed
- **THEN** `status` is keyed by `aida_grassi` and `killed` is `["zoie_ross"]`
