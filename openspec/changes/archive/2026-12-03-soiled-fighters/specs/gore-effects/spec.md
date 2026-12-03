## MODIFIED Requirements

### Requirement: Bloodied labels in the browser

Each entry of the map's `living` SHALL carry the fighter's soil as its 4th element: `{look: share}`, each look's
soil over their max HP rounded to 0.05, only the looks above 0 (`{}` when clean); every `lying` entry SHALL carry it
too; and every `living` and `lying` entry SHALL carry the fighter's material and blood colour when they are not plain
blood in the tileset's colour. With the flag on, the client SHALL stain a fighter's label with one stain per look,
drawn only over the label's glyphs, its own blotches seeded by the fighter and the look, more of them the higher that
look's share (full at 0.5), layered burnt, poison, acid, blood from the bottom: `blood` in the look of the fighter's
material (blood in their colour, dark red by default; ichor green with clots; oil dark and glossy; bone as pale chips
with no liquid; ash as grey smudges), `burnt` as charred black-brown patches with ember flecks, `acid` as a
yellow-green tint with pale pitting, `poison` as livid purple-green blotches. A fighter drawn as an icon SHALL get
the same stains over the icon's shape. Nothing SHALL move. A dead fighter's lying label or icon SHALL keep the soil
they died with.

#### Scenario: Cut and burnt

- **WHEN** a living fighter of 20 max HP has soil `{"blood": 6, "burnt": 4}`
- **THEN** their `living` entry carries `{"blood": 0.3, "burnt": 0.2}`, and with the flag on their label shows a blood
  stain and a char stain

#### Scenario: Clean

- **WHEN** a living fighter has no soil, whatever their HP
- **THEN** their `living` entry carries `{}` and their label is drawn as with the flag off

#### Scenario: Dead

- **WHEN** a fighter dies with soil `{"burnt": 12}` of 20 max HP and their label lies on the map
- **THEN** their lying entry carries `{"burnt": 0.6}` and their lying label is charred in full, with no blood stain

#### Scenario: A machine leaking oil

- **WHEN** the war colossus (`gore: oil`, `blood: #1a4fd0`) has blood soil, with the flag on
- **THEN** its `living` entry carries its material and colour, and its blood stain is drawn in that colour, not dark
  red

#### Scenario: An icon gets dirty too

- **WHEN** a fighter drawn as an icon has acid soil, with the flag on
- **THEN** the icon is tinted over its shape, and the cells around it are not

#### Scenario: Same look on every load

- **WHEN** the same living entry is drawn twice, in two sessions
- **THEN** the stains are identical
