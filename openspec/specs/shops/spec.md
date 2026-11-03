# shops Specification

## Purpose
TBD - created by archiving change npcs-and-shops. Update Purpose after archive.
## Requirements
### Requirement: Shop records

An NPC's `shop` SHALL accept `markup` (at least 1, default 1.5), `discount` (0 to 1, default 0.5), `money` (the base
amount, at least 0), `stock` (`[{object, count, daily?}]`, `count` at least 1, objects of the setting's library) and
`haggle_dc` (default 8). The shop's selling price for an object SHALL be `ceil(value × markup)` and its buying price
`floor(value × discount)`. A shopkeeper first met SHALL carry its stock and its money.

#### Scenario: Vince's prices

- **WHEN** Vince's shop has markup 1.5 and discount 0.5, and painkillers have value 5
- **THEN** he sells them for 8 and buys them for 2

#### Scenario: A bad stock line

- **WHEN** a shop's stock names "laser gun" and the setting has no such object
- **THEN** the world lint fails with "npcs: vince: shop: unknown object 'laser gun'"

### Requirement: Restocking

The chronicle SHALL keep the day of each shop's last restock. When the party enters a shopkeeper's home place on a
later day, each `daily` stock entry SHALL be filled back up to its count (never above it, never removing anything) and
the shop's money SHALL be set back to its base amount; entries without `daily` SHALL never be refilled.

#### Scenario: A new day

- **WHEN** Vince's stock has hip flask ×3 daily and painkillers ×2, the party bought two flasks and both painkillers on
  day 2, and comes back on day 3
- **THEN** Vince carries three hip flasks, no painkillers, and his base money

#### Scenario: Same day

- **WHEN** the party bought two flasks on day 2 and comes back later on day 2
- **THEN** Vince carries one hip flask

### Requirement: Haggling

In a shop's trade panel, `h` SHALL make the trading fighter roll `haggle` (d10 + WIT) against the shop's `haggle_dc`,
once per visit per shop for the whole party. Meeting it SHALL halve the gap between the shop's prices and the value
for the rest of the visit (markup `1 + (m − 1) / 2`, discount `d + (1 − d) / 2`); missing it SHALL change nothing. The
roll SHALL be a chronicle `haggle` entry, written at once.

#### Scenario: A good talker

- **WHEN** Aida (WIT 6) haggles with Vince (`haggle_dc` 8, markup 1.5, discount 0.5) with `{"haggle": 3}`
- **THEN** for this visit he sells painkillers (value 5) for 7 and buys them for 3

#### Scenario: Once is enough

- **WHEN** Aida's haggle missed and Zoie Ross opens the panel with Vince in the same visit
- **THEN** `h` is refused with "he won't haggle again today"

