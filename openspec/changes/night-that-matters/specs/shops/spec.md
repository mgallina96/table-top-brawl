## ADDED Requirements

### Requirement: Opening hours

A shop SHALL accept `hours`: `day` (the default), `night` or `always`. A shop is open when `hours` is `always`, or
when it matches the half of the clock at the party's visit. Trading with a shopkeeper whose shop is closed SHALL be
refused with "<name> has shut up shop for the night." (or "... for the day." for a night shop), and a dialogue's
`trade` effect SHALL be greyed out with the same reason. Talking, restocking and haggling's once-per-visit rule SHALL be
unchanged by hours.

#### Scenario: Closed for the night

- **WHEN** the party visits the tavern at night and Vince's shop has no `hours`
- **THEN** trading with Vince is refused with "Vince has shut up shop for the night.", and talking to him works

#### Scenario: Open all hours

- **WHEN** a shop has `"hours": "always"` and the party visits at night
- **THEN** its trade panel opens

#### Scenario: A night market

- **WHEN** a shop has `"hours": "night"` and the party visits by day
- **THEN** trading is refused with "<name> has shut up shop for the day."
