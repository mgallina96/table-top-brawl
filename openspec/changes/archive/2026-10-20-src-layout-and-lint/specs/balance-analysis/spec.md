## MODIFIED Requirements

### Requirement: Command line table

`uv run fights-balance` SHALL print a table of every common action (plus `--sheet` files' own actions) with category, id,
source, cost, hit, crit, average damage, damage per stamina, chance to down, and the conditions and flags it
causes, sorted by category and then damage per stamina, for `--attacker` / `--defender` given as a level or a
sheet (default 5), filtered by `--category`, with `-n` simulations per action and `--common` for another pool.
Blocked actions SHALL show their reason.

#### Scenario: One category

- **WHEN** `uv run fights-balance --category grapple` is run
- **THEN** only grapple actions are listed
