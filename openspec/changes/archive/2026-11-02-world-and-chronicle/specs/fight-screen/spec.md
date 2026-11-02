## ADDED Requirements

### Requirement: Worlds from the start menu

The start menu's New list SHALL have "New world" after "New campaign": a list of the worlds folder's worlds
(`--worlds`, default the setting's `worlds/`), an unusable one dimmed with its first lint error and not startable,
beside a summary of the highlighted one (its briefing, party size and roster, how many maps and places it has, and its
start map). Enter SHALL start it as `--world` with its file does. The Resume list SHALL hold chronicle folders too
(kind "chronicle", the world's name, when it started, the party's map and the clock, or "over"), and Enter SHALL go on
with one as `--resume <folder>` does. When a chronicle started from the menu is quit, the start menu SHALL come back.

#### Scenario: Starting a world

- **WHEN** the player picks "New world", highlights Ashford and presses Enter
- **THEN** the party screen of a new chronicle of Ashford opens

#### Scenario: A chronicle to resume

- **WHEN** the logs folder holds a chronicle of Ashford with the party on `town` at clock 5
- **THEN** the Resume list shows it as a chronicle with "Ashford" and "Ashford Town, day 3, night"
