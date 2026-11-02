## ADDED Requirements

### Requirement: NPCs in the world form

The world form SHALL list the world's NPCs and edit one in a form: id, name, sheet or creature, home (place, then a
preset of its scenario, or a cell and a side), attitude, and a shop block (markup, discount, money, haggle dc, and the
stock as one line of text, `painkillers x2; hip flask x3 daily`). The dialogue SHALL be edited in the JSON tab, with a
read-only outline beside it (each node, the start of its line, its choices and where they go) and the world lint's
messages live.

#### Scenario: Stocking up

- **WHEN** the stock line `painkillers x2; hip flask x3 daily` is typed for Vince and saved
- **THEN** his shop's stock is painkillers ×2 and hip flask ×3 daily

#### Scenario: The outline

- **WHEN** Vince's dialogue has the nodes `start` and `rumor`, and `start`'s second choice goes to `rumor`
- **THEN** the outline lists both nodes and shows that choice pointing to `rumor`
