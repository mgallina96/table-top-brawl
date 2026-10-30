## MODIFIED Requirements

### Requirement: Act

The `act ATTACKER ACTION [DEFENDER]` command SHALL resolve one action of the attacker (their own or a common
one) as their whole turn, run the cleanup (bury the dead, release holds of those who can't act), apply the result to
the fight (`--fight`): one `act` entry in its `fight.commands` and its `fight.state` rewritten (every sheet given and
the ground), and print the outcome record. It SHALL never write
a sheet file. `--env` SHALL give comma-separated scene tags, `--with FILE` (repeatable) SHALL add more characters to
the scene, `--seed N` SHALL make the rolls repeatable and `--dry-run` SHALL print the outcome without saving or logging
anything.

#### Scenario: A dry run changes nothing

- **WHEN** `act a.json jab b.json --seed 3 --dry-run` is run
- **THEN** the outcome is printed and neither the sheets nor the fight's `fight.state` and `fight.commands` change

#### Scenario: Unknown action

- **WHEN** the action id is not in the attacker's pool
- **THEN** it exits with a message listing the known ids

#### Scenario: The sheets stay as committed

- **WHEN** `act a.json jab b.json --seed 3` is run and the jab hits
- **THEN** `a.json` and `b.json` are unchanged, `data/logs/cli/fight.state` records B's lower hp and
  `data/logs/cli/fight.commands` ends with the jab's entry

### Requirement: Reset

`reset FILES...` SHALL make each named fighter fresh again in the fight's state (their starting status, with no
`position` and no `died_at`) and empty the ground, as one `reset` entry in the fight's log, writing no sheet.

#### Scenario: Fresh again

- **WHEN** a downed fighter is reset
- **THEN** their status equals their starting status and the ground is empty

#### Scenario: The dead are reset

- **WHEN** `reset b.json` is run for B, who died at 4,4
- **THEN** B's status has no `died_at` and no `position`

### Requirement: Safe saves

The system SHALL save the fight's state atomically (write a temporary file, then replace), with the status of every
sheet passed to `act`, including the `--with` ones, after appending the change's entry to `fight.commands`; a fight
whose state is behind its log SHALL catch up when it is next opened.

#### Scenario: Interrupted save

- **WHEN** writing the fight's state fails midway
- **THEN** the previous file is left intact

## ADDED Requirements

### Requirement: Undo

The `undo` command SHALL take the last change of the fight (`--fight`) back through its session (the last entry of
`fight.commands` removed, `fight.state` rewritten as it was before it) and print `{"undone": <the entry>}`; with
nothing to undo it SHALL print `{"error": "nothing to undo"}`, exit 1 and write nothing. It SHALL write no sheet.

#### Scenario: A jab taken back

- **WHEN** `act a.json jab b.json --seed 3` hits B for 3 and `undo` is run
- **THEN** `status b.json` shows B's hp as before the jab and the printed entry is the jab's `act`

#### Scenario: A fresh fight

- **WHEN** `undo` is run with `--fight data/logs/new` on a folder with no log
- **THEN** it prints `{"error": "nothing to undo"}`, exits 1 and creates no file
