## ADDED Requirements

### Requirement: Starting an arc from a talk

A dialogue choice's `effects` SHALL accept `start_arc {arc}` (an arc id of the world), which starts that arc as its
hook would. A choice with `start_arc` on an arc already started SHALL be greyed out ("you already know about it"). The
world lint SHALL refuse `start_arc` naming an arc the world doesn't have. Dialogue `needs.flags` and `not_flags` SHALL
accept arc flags by their full name (`night_shift.boss_spared`).

#### Scenario: Any work going?

- **WHEN** Aida takes Vince's "Any work going?" with the effect `start_arc night_shift`
- **THEN** `night_shift` starts, its alley is pending at `back_alley`, and the talk entry lists the effect

#### Scenario: Asked twice

- **WHEN** `night_shift` is already started and Vince offers "Any work going?" again
- **THEN** the choice is greyed out with "you already know about it"

#### Scenario: Gossip about the boss

- **WHEN** a choice needs `"flags": ["night_shift.boss_spared"]` and that arc flag is set
- **THEN** the choice is shown
