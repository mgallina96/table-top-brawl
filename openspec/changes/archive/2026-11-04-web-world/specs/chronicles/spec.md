## MODIFIED Requirements

### Requirement: Another writer

Appending an entry SHALL hold an exclusive lock file (`chronicle.lock`) for one write of one line; a lock older than a
minute SHALL be broken. A chronicle open in one process SHALL pick up entries another process appended
(`refresh()`) before it checks a command and, on the world screen, when its host sees the chronicle's log change (at
once for a session of the same web server, within a second otherwise). Two sessions of one web server SHALL each hold
their own chronicle on the folder and be writers to each other as two processes are. An entry whose `seq` isn't the
next SHALL be refused, and the writer SHALL refresh and check its command again.

#### Scenario: The DM moved the party

- **WHEN** two chronicle objects are open on the same folder, the second appends a move, and the first refreshes
- **THEN** the first one's party stands where the move put it and its `seq` matches the log

#### Scenario: A lost race

- **WHEN** both objects are at `seq` 3 and the second appends entry 4 first
- **THEN** the first one's append of entry 4 is refused, and after its refresh its move is checked against the new state

#### Scenario: Two tabs race

- **WHEN** two sessions of one web server are at `seq` 3 on one chronicle and both press Enter to move the party
- **THEN** one move is entry 4, the other is checked again against the state after it, and both screens end at the same
  `seq`

## ADDED Requirements

### Requirement: The world's screens run on presenters, as before

These screens SHALL run on presenters through the Textual adapter: the world screen, the DM app, the journal, the
tend screen, the trade panel with its count and partner screens, the talk screen, the DM menu and form, the save keys,
the save-as name, the Load screen and its question, a place's fight and a peaceful place, with every key, message, log line, file
written and result of the `chronicles`, `peace-mode`, `trade`, `dialogue`, `save-games`, `dm-tools`, `world-rest`,
`world-roads` and `world-encounters` requirements unchanged. `WorldApp`, `DMApp`, `PlaceApp` and `PeaceApp` SHALL keep
their constructors, `run()`, `ready` and the attributes other modules read, and `play()` its signature. The manual's
world screenshots (`world-screen`, `dm-menu`, `danger-overlay`, `journal`, `peace`, `trade`), shot again, SHALL be the
same as before the change, their generated ids aside.

#### Scenario: A move as before

- **WHEN** the world screen of a new chronicle of Ashford runs under the adapter, the cursor is moved to 7,6 and Enter
  is pressed
- **THEN** the party stands at 7,6, the log says the move as before, and the chronicle's log and state files are what
  `WorldApp` wrote before the change

#### Scenario: A word with the barman, as before

- **WHEN** in The Tavern in peace Aida Grassi, walked next to the barman, presses `y` and takes the first choice
- **THEN** the talk screen showed "What'll it be?", the place is still in peace, and the chronicle's last entry is a
  `talk` by Aida Grassi with the preset `barman` and the choice 0, as before the change

#### Scenario: The world's pictures

- **WHEN** `docs/manual/screenshots.py --only world-screen dm-menu danger-overlay journal peace trade` runs after the
  change
- **THEN** every SVG equals the committed one once their generated ids are normalised
