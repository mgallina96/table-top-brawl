# money Specification

## Purpose
TBD - created by archiving change money-and-loot. Update Purpose after archive.
## Requirements
### Requirement: A setting's currency

A setting's currency SHALL be the `currency` (`{one, many}`) of the first `setting.json` along its chain, from the
setting itself up to its root, that has one; a chain with none SHALL use `{"one": "coin", "many": "coins"}`.

#### Scenario: Dollars in the city

- **WHEN** `base` has `"currency": {"one": "coin", "many": "coins"}` and `modern-city`, extending it, has
  `"currency": {"one": "dollar", "many": "dollars"}`
- **THEN** the currency of `modern-city` is dollar/dollars and that of `base` coin/coins

#### Scenario: Inherited

- **WHEN** a setting `harbor` extends `modern-city` and has no `currency`
- **THEN** its currency is dollar/dollars

#### Scenario: None anywhere

- **WHEN** the data root is the flat fixture root, with no `settings/` folder
- **THEN** the currency is coin/coins

### Requirement: Money

The common objects of `base` SHALL include `money` (`light`, `stackable`, `money`, weight 1, bundle 100). An object
tagged `money` SHALL be named on screens as its count and the currency (`37 dollars`, `1 dollar`), and by the
narrator in words with no digits: "a <one>" for 1, "a few <many>" for 2 to 9, "some <many>" for 10 to 99, "a fat roll
of <many>" for 100 or more. A sheet's or a creature template's starting pack MAY hold money.

#### Scenario: On screen

- **WHEN** a fighter's pack holds money with `"count": 37` in `modern-city`
- **THEN** the world screen and the fight screen show "37 dollars"

#### Scenario: In words

- **WHEN** Aida Grassi picks up money with `"count": 40` from the ground in `modern-city`
- **THEN** the narration says "Aida Grassi picks up some dollars." and has no digit

### Requirement: The purse

The world screen SHALL show, on each party fighter's line, the money they carry (in the pack and in the hand) and a
purse line with the living party's total, in the setting's currency.

#### Scenario: The party's money

- **WHEN** Aida Grassi carries 30 dollars and Zoie Ross 12, and a dead fighter of the party carried 50
- **THEN** their lines show "30 dollars" and "12 dollars" and the purse says "42 dollars"

