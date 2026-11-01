## ADDED Requirements

### Requirement: Campaigns from the start menu

The start menu's New list SHALL have "New campaign" after "New tournament": a list of the campaigns folder's campaigns
(`--campaigns`, default `data/campaigns/`), an unusable one dimmed with its first lint error and not startable, beside
a summary of the highlighted one (its briefing, party size and roster, and how many steps and endings it has). Enter
SHALL start it as `--campaign` with its file does. The Resume list SHALL hold campaign folders too (kind "campaign",
the campaign's name, when it started, and the next step's scenario or its ending), and Enter SHALL go on with one as
`--resume <folder>` does. When a campaign started from the menu is quit or reaches an ending and its screen is left,
the start menu SHALL come back.

#### Scenario: Starting a campaign

- **WHEN** the player picks "New campaign", highlights a campaign and presses Enter
- **THEN** the party screen of a new run of it opens

#### Scenario: A campaign to resume

- **WHEN** the logs folder holds a campaign folder whose next step is the warehouse
- **THEN** the Resume list shows it as a campaign with its name and "next: Warehouse Brawl"
