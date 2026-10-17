## MODIFIED Requirements

### Requirement: Log, narrator lines and copying

The system SHALL append every log line to `logs/<date>_<time>.txt` unless `--no-log`, show the narrator line of
every played or skipped turn in a colour nothing else uses, copy the mouse selection with ctrl+c (which never
quits; ctrl+q quits), and copy with `s` the last played turn's narrator line plus those of the turns skipped after it.
While the "with positions" toggle is on, `s` SHALL copy the positions line (`R.positions_prose()` of the fighters in
the fight, with the last played turn's actor as the actor) first, then those narrator lines, one per line.

#### Scenario: ctrl+c without a selection

- **WHEN** ctrl+c is pressed with nothing selected
- **THEN** nothing is copied, the app keeps running and a hint is shown

#### Scenario: Copy with positions

- **WHEN** on the warehouse Marco (24,1) has just jabbed Dario (25,1), the toggle is on and `s` is pressed
- **THEN** the clipboard's first line is "Marco is by the loading door, close to Dario; Dario is by the loading door,
  close to Marco." and the next line is that turn's narrator line

#### Scenario: Copy without positions

- **WHEN** the toggle is off and `s` is pressed
- **THEN** the clipboard holds only the narrator lines, as before

## ADDED Requirements

### Requirement: The positions toggle

`P` SHALL toggle "with positions" (off when the fight screen starts, not saved in `fight.settings`), say the new
state in the log and a notification, and show "with positions" in the sub-title while it is on. The binding SHALL be in
the "Fight" group of `KEY_GROUPS` next to `s`, with a description and `show=False` (not in the footer).

#### Scenario: Toggling

- **WHEN** `P` is pressed once and then again
- **THEN** the sub-title shows "with positions" after the first press and not after the second

#### Scenario: Listed with the keys

- **WHEN** the keys screen is opened
- **THEN** the Fight group lists `P` with its description, and the footer doesn't show it
