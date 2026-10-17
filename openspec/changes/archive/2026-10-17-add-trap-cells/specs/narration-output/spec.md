## ADDED Requirements

### Requirement: Setting off a trap in words

The system SHALL say "<name> sets off <feature>." before the effect's own sentence when a turn revealed a hidden cell
or triggered a `once` effect, and "<name> sets off <feature> but <avoid>." when the check was met, `<avoid>` being the
effect's `avoid_text` or "gets clear"; unrevealed hidden cells SHALL be the floor in every place and positions sentence.

#### Scenario: The plate

- **WHEN** A triggers the bar's pressure plate and fails the check
- **THEN** the summary says "Aida sets off a pressure plate." followed by "Aida is thrown off balance by a hidden
  plate."

#### Scenario: Jumping clear

- **WHEN** A triggers it and meets the check
- **THEN** the summary says "Aida sets off a pressure plate but jumps clear."
