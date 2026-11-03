## ADDED Requirements

### Requirement: Opening the editor on a world record

`uv run editor --open world:<world>[/<id>]` SHALL open the editor on that world's form, scrolled to and highlighting
the place, entry or NPC with that id when one is given; an unknown world or id SHALL open the editor as usual with a
warning naming it.

#### Scenario: Straight to the bar

- **WHEN** the editor is started with `--open world:Ashford/anchor`
- **THEN** the world form of Ashford is open with the place `anchor` highlighted

#### Scenario: Nothing by that name

- **WHEN** the editor is started with `--open world:Ashford/nowhere`
- **THEN** the editor opens as usual and warns "Ashford has no place, entry or NPC 'nowhere'"
