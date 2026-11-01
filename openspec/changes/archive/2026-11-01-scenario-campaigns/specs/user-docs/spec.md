## ADDED Requirements

### Requirement: The manual covers campaigns

The manual SHALL have `docs/manual/campaigns.md`, linked from its `README.md` for both players and creators: what a
campaign is, playing one (`uv run fight --campaign NAME`, the start menu, the party and campaign screens, what carries
over, resume), and making one (the file's fields with the generated field reference, flags and branching with the
shipped campaign as the worked example, the editor's form, the lint's errors and warnings).

#### Scenario: Writing a branch

- **WHEN** a creator reads `campaigns.md`
- **THEN** it shows a step that sets a flag on a preset's fate and a `next` list that branches on it, taken from the
  shipped campaign, and says how to play it with `uv run fight --campaign NAME`
