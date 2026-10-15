## ADDED Requirements

### Requirement: Copying positions with the summaries

With the "with positions" toggle on (`P`, shown in the sub-title), `s` SHALL copy the positions line before the
summaries of the last played turn and the skipped turns after it.

#### Scenario: Copy with positions

- **WHEN** the toggle is on and `s` is pressed
- **THEN** the clipboard starts with the positions line, followed by the summaries one per line
