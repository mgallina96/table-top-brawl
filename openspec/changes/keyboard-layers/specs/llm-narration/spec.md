## MODIFIED Requirements

### Requirement: Narrate on demand

The fight screen SHALL have a key, `N` ("Narrate"), that opens the chooser ("Picking the turn"), whose Narrate button, focused as it opens, SHALL ask the
narrator provider for one passage, by default about the turns of the recap window, off the screen (the fight goes on while it writes). When the passage arrives and passes the
checks, it SHALL be recorded as a `tell` entry and shown in the narration panel, never in the log or the big map's strip. Pressing Narrate
while a request is running SHALL only show the notice "The narrator is still writing".

#### Scenario: A line after one exchange

- **WHEN** A jabs B and the player presses `N` and Enter, the scripted provider answering "A snaps a jab into B's face."
- **THEN** the narration panel opens on "A snaps a jab into B's face." under "Turn 1" with the focus left where it was,
  the log has none of it, and `fight.commands` ends with a `tell` entry of that text

#### Scenario: A second press while it writes

- **WHEN** the player presses `N` and Enter twice before the first request is done
- **THEN** one request is made and the notice "The narrator is still writing" is shown

### Requirement: Picking the turn

`N` SHALL open a panel that lists what can be told: the turns of the recap window, when there are any, then no turn, the last
passage again when no turn is new, and every played turn, newest first, with its number in the log and its narrator
line, filtered by what is typed; the first is
highlighted and the Narrate button has the focus, so Enter alone tells it. A form beside the list SHALL give what goes with the one
highlighted: the finisher of each kill in its turns, an aftermath, an autopsy. Only the panel's Narrate button SHALL
make the request: a click or Enter on the list picks what to tell, and there or in a field Enter moves the focus to the
button. Esc SHALL make no request. No turn needs
an aftermath or an autopsy; it SHALL say how many turns stay untold, its `tell` entry SHALL carry `still` and never
move the recap window, and it SHALL always be a new passage. What was picked SHALL be in the `tell` entry: a retry asks for the same again, and the panel starts from it when that passage is picked to be written again. A turn picked SHALL be asked alone, with how things stood before and after it and, as the story so far, only
the passages that end before it. Its `tell` entry SHALL carry `first`, the number of the turn's entry: such a line
doesn't move the recap window, but the recap window SHALL leave its turn out, giving it, when it falls between others, only as
already told. A turn that has a passage of its own SHALL be marked in the list, and picking it SHALL replace that
passage as a retry does.

#### Scenario: One turn alone

- **WHEN** three turns are played and the player presses `N` and picks the second, then `N` and Enter, then `N` and the second
  again, each time with Narrate
- **THEN** the first request carries that turn alone; the second the other two, and between them the second as already
  told; the third that turn again, without the later passage, and its line is replaced

#### Scenario: Only the button asks

- **WHEN** the player presses `N`, clicks a turn, presses Enter on the list and in the filter, then presses Narrate
- **THEN** nothing is asked and the panel stays open, the focus on Narrate, until the button is pressed; the request
  then carries the turn clicked

### Requirement: The narration panel

The fight screen SHALL have a panel for the passages, beside the fight, at most 88 columns wide and leaving the fight at
least 100. `s` SHALL open and focus it, `q` close it when it has the focus, and `z` give it the whole screen and back
(`keyboard`); Esc SHALL leave it open. A passage that arrives
SHALL open it at that passage, the focus staying where it was. Without the room for both, it SHALL take the whole screen
while it has the focus and be hidden otherwise, an arriving passage being a notice. Each passage SHALL be shown under the
turn or the range of turns it is about, with its model, in the order of the story; an autopsy SHALL be in a box of its own
with whose it is. A passage rewritten, or whose turns are taken back, SHALL be kept in the log as a `shelved` entry,
which changes no state, is hidden and outlives later undos and a resume. Each passage SHALL have a button that hides it,
or restores a hidden one, kept in the log. A hidden passage SHALL never be given to the narrator, its turns still counting
as told; a restored one SHALL be given again, unless its turns were taken back. The panel SHALL say how many are hidden,
and `v` on the panel SHALL show them dimmed, with why, or hide them again.

#### Scenario: The panel toggles

- **WHEN** the player presses `s`, Esc, `s` and `q`
- **THEN** the panel opens focused, stays open with the actions focused, is focused again, and closes

#### Scenario: A narrow screen

- **WHEN** a passage arrives on a screen 110 columns wide and the player presses `s`
- **THEN** a notice says it is there, then the panel has the whole screen, a turn that starts leaves it there, and Esc
  gives the panes back

#### Scenario: Kept through undos

- **WHEN** a passage on two turns is told, both turns are undone one after the other, and the fight is resumed
- **THEN** the passage is there once, shelved as taken back, with its turns' numbers, and the next window ignores it

#### Scenario: Hidden by hand

- **WHEN** the player presses Hide on a passage, plays a turn and presses `N` and Enter, then `s`, `v` and Restore on the hidden one
- **THEN** it leaves the panel, the request has the new turn only and not the hidden passage, and it is back as it was,
  after a resume too

#### Scenario: The older version restored

- **WHEN** a passage is written again, the new version is hidden and the old one restored, and a turn is narrated
- **THEN** the panel shows the old version, and the request's story so far has it and not the new one

#### Scenario: A restored passage's turns taken back

- **WHEN** the old version of a passage is restored and its turn is undone
- **THEN** it is hidden again, as taken back

#### Scenario: An autopsy stands out

- **WHEN** a passage ends with an autopsy of B
- **THEN** the panel shows it in a box titled "Autopsy: B"
