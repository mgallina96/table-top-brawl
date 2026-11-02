## ADDED Requirements

### Requirement: The DM's overlays cycle

In the DM view, `R` SHALL cycle the overlay between none, the risk heat (as the DM view draws it today) and the danger
overlay (`dm-tools`); the DM view SHALL open on the risk heat. The cursor's line SHALL show what the current overlay
shows: the area and its chance for risk, the band and its range for danger.

#### Scenario: Cycling

- **WHEN** the DM view is on and the DM presses `R` twice
- **THEN** the overlay goes from risk to danger, then to none
