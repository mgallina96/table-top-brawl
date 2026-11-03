## ADDED Requirements

### Requirement: DM entries in the log

A DM command SHALL be one entry with `by: "dm"`, replayed by the same fold as every entry, so a chronicle with DM
entries replays to the same state. An entry MAY carry `note` (text) and `hidden` (true); neither SHALL change what the
entry does. The player view's log and the narration SHALL leave out hidden entries.

#### Scenario: Replaying the DM

- **WHEN** a chronicle has a move, a `dm_give` and a `dm_put`, and its state file is deleted
- **THEN** loading it rebuilds the same state, the gift and the new position included

#### Scenario: A hidden entry replays too

- **WHEN** a hidden `dm_flag` set `cellar_key` and the state file is deleted
- **THEN** loading it has `cellar_key` set

### Requirement: Undo by author

Undo SHALL be split by who wrote the last entry: the player's undo SHALL refuse an entry by `dm` ("the DM did that"),
and the DM's undo SHALL refuse an entry by `player` ("the last entry is the player's"). `reconcile` entries SHALL stay
impossible to undo.

#### Scenario: A reconcile stays

- **WHEN** the last entry is a `reconcile` and the DM undoes
- **THEN** undo is refused and the log is unchanged
