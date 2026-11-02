## ADDED Requirements

### Requirement: Trade entries

A settled trade SHALL write one chronicle entry `trade`: the fighter, the partner (a party fighter's id or a preset's
id) and their names, the items that went each way (name and count), the money that went each way, and in peace the
place's name and the fight log's entry it goes with. Its words SHALL say who bought, sold or gave what to whom, a line
per direction, counts in words, with no digits and never "turn", and SHALL not tell the amount paid. Undo SHALL take a
`trade` back whole: in peace with its fight-log entry, on the world screen like a `use`.

#### Scenario: The narrator at the bar

- **WHEN** Aida buys painkillers from the barman and sells him her kitchen knife in one panel
- **THEN** the narration is "Aida Grassi buys painkillers from the barman." and "Aida Grassi sells a kitchen knife to
  the barman." and has no digit

#### Scenario: Between companions

- **WHEN** Aida gives two bandages to Zoie Ross on the world map
- **THEN** the chronicle has one `trade` entry, the narration says "Aida Grassi gives two bandages to Zoie Ross.", and
  the clock hasn't moved

#### Scenario: Taken back

- **WHEN** in peace Aida buys painkillers and the player undoes
- **THEN** the painkillers and the money are back where they were and the chronicle has no `trade` entry

### Requirement: Trading on the world map

On the world map a living party fighter SHALL be able to trade (`r`) with another living party fighter. It SHALL not
move the clock or roll for an encounter.

#### Scenario: Sharing the money

- **WHEN** on the world map Aida, with 30 dollars, gives Zoie 10 dollars
- **THEN** Aida has 20 dollars, Zoie 10 more, and the clock hasn't moved
