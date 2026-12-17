## ADDED Requirements

### Requirement: The overkill flag

`settings.gore_overkill()` SHALL be true only when `gore_overkill` in the data root's `settings.json` is `true` (no file,
no key or any other value: false). The map's fields SHALL carry it to the client beside `gore`, in the fight and in the
replay viewer. A missing field SHALL read as false. It SHALL change nothing when `gore` is false, and SHALL never change
a mark, a rule or a saved state.

#### Scenario: Sent beside gore

- **WHEN** `settings.json` holds `"gore": true, "gore_overkill": true` and the fight map is built for the web
- **THEN** the map's fields sent to the client hold both as true

#### Scenario: Anything but true

- **WHEN** `gore_overkill` is left out, or is `"yes"`
- **THEN** `settings.gore_overkill()` is false

#### Scenario: Gore off

- **WHEN** the client draws a map with `gore` false and the overkill flag true
- **THEN** it draws exactly what it draws with both false

### Requirement: Raised overkill caps

With both flags on, the client SHALL raise the caps of the overkill's effects, keeping their slopes:

- **lumps:** `n` = round(3 + 5·k + 1.5·u), at least 2, with k = (over − 0.25) ÷ 0.75 clamped to [0, 19/3] instead of
  [0, 1]; for k over 1, each lump's distance past 0.55 cells is multiplied by √k;
- **a spray's `over`:** 1 + min(4, 2.5 × over) instead of 1 + min(1.6, 2.5 × over);
- **a spray's `share`:** `heavy` at most 5 instead of 3, on the same slope (5 at a share of 2.75);
- **a cone's reach:** it follows the cone's scale up to 5.2, today's most, and 5.2 × ∛(scale ÷ 5.2) past it, while its
  drop count follows the whole scale.

Every mark whose `over` and `share` are within today's caps (a spray's `over` up to 0.64 and `share` up to 1.5, a lumps'
`over` up to 1) SHALL be drawn exactly the same with the flag on and off: the same drops and lumps, in the same places
and sizes. Every drop and lump SHALL lie inside the box its shape is drawn over.

#### Scenario: Under the caps nothing changes

- **WHEN** the client draws, with the flag on and with it off, a plain, a `slash` and a `stab` spray of `over` 0.64 and
  `share` 1.5, and a `lumps` mark of `over` 1, each over several seeds
- **THEN** each pair is identical, drop for drop and lump for lump

#### Scenario: Past the caps it grows

- **WHEN** the client draws, with the flag on, a spray of `over` 1.6 and `share` 2.75 and a `lumps` mark of `over` 5
- **THEN** the cone has 390 drops and the lumps are at least 33; with the flag off, 135 drops and at most 10 lumps

#### Scenario: The caps hold

- **WHEN** the flag is on and a spray has `over` 50 and `share` 4, and a `lumps` mark `over` 50
- **THEN** the cone has 390 drops, as at `over` 1.6 and `share` 2.75, and there are at most 36 lumps

#### Scenario: Nothing cut at the box

- **WHEN** the flag is on and a spray and a `lumps` mark are at their raised caps
- **THEN** every drop and every lump lies inside its shape's box

#### Scenario: Toggled

- **WHEN** a map already drawn comes again with only the overkill flag changed
- **THEN** its marks past today's caps are drawn anew, not from the cache
