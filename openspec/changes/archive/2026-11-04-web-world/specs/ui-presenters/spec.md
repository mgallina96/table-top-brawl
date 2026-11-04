## ADDED Requirements

### Requirement: The world's components behave as Textual's

The kit SHALL also hold: a focusable `Static` (`focusable`), bindings scoped to a component (`bindings`, answered while
it or a component inside it has the focus, after its own behaviour and before the presenter's bindings, as a Textual
widget's `BINDINGS`), a tooltip on any component (shown on hover as Textual shows a widget's), `compact` on `Input`
and `Button`, an `Input` of integers (`type="integer"`, taking only what Textual's integer `Input` takes), and the
event `Submitted` (Enter in a text field, with its value). A presenter's binding filter (`binding_live()`) SHALL say
which of its bindings are live now, for the router, the footer and the keys screen, as Textual's `check_action()`
does. A parity test SHALL drive each of them in Textual and in the kit with the same input and find the same focus,
value and result after each step; the Textual adapter and the web renderer SHALL draw them.

#### Scenario: The world map's arrows

- **WHEN** the world screen of Ashford has the map focused and `right` is pressed, then `p` and `left`, in Textual and
  in the kit
- **THEN** after `right` the cursor is one cell east in both; after `p` and `left` the party list has the focus and
  the cursor hasn't moved in either

#### Scenario: Enter in a field

- **WHEN** the save-as name has "docks" typed and Enter is pressed, in Textual and in the kit
- **THEN** both report `Submitted` with "docks" and no binding on `enter` runs

#### Scenario: Only digits

- **WHEN** the count screen's integer field holding "3" gets `backspace`, `x`, `2`, in Textual and in the kit
- **THEN** the value is "2" in both

#### Scenario: The DM view's keys only in the DM view

- **WHEN** the world screen is in the player view and `M` is pressed, then `D` and `M`
- **THEN** the first `M` does nothing and isn't in the footer; after `D` the DM menu opens

### Requirement: Watching files through the context

A presenter SHALL be able to ask its host to watch files (`watch(paths, name)`, `unwatch(name)`) and SHALL get a
`FilesChanged(name)` event when the size or modification time of one of them changed since it last looked. The
Textual adapter SHALL look every second; the web host SHALL look once a second for all its sessions and, after any
session's event, at that session's watched files at once, telling every session watching them; the harness SHALL look
after every event and on every advance of its clock.

#### Scenario: A file written in the harness

- **WHEN** a presenter in the harness watches `chronicle.commands` as "chronicle", a line is appended to it and the
  clock is advanced 0.1 seconds
- **THEN** the presenter has received one `FilesChanged("chronicle")`, and none on the next advance with no write

#### Scenario: From one session to another

- **WHEN** two sessions of one web host watch one chronicle's log and the first session's key appends an entry
- **THEN** the second session receives `FilesChanged` before the host takes its next message, with no timer elapsed

### Requirement: A worker that posts progress

A presenter SHALL be able to run a worker with progress through its context (`run_worker(fn, name, progress=True)`):
`fn` is given `post`, whose values come back as `WorkerProgress(name, value)` events in order before the
`WorkerDone`, and `stopped`, true once another worker of that name was started or the presenter's screen is gone.

#### Scenario: Progress before the result

- **WHEN** a presenter runs a worker with progress that posts 1, then 2, and returns 3
- **THEN** the presenter receives `WorkerProgress` with 1, then with 2, then `WorkerDone` with 3

#### Scenario: A newer rating stops the older

- **WHEN** the danger overlay's worker is running in the harness and the party moves to another map, starting a new one
- **THEN** the first worker's `stopped()` is true, and none of its results is shown on the map

### Requirement: Running the editor from a screen

A presenter SHALL run the editor (a child `python -m fights.editor` with its arguments) through its context
(`launch(argv)`), which SHALL say whether the screen waited for it: the Textual adapter SHALL suspend the app while it
runs (where the terminal can't, it starts it in a console of its own and doesn't wait); the web host SHALL start it in a
console of its own where the system gives one, and elsewhere start nothing and answer so, for the presenter to say
the command.

#### Scenario: The terminal waits

- **WHEN** the world screen under the Textual adapter launches the editor with `--open world:Ashford`
- **THEN** the app is suspended until the child exits, and `launch()` answers that it waited

### Requirement: A session's tab comes and goes

The web host SHALL send a session's presenters `Attached(False)` when the last tab connected to the session disconnects
and `Attached(True)` when a tab connects to it again; the Textual adapter never sends `Attached(False)`, and the
harness sends either when the test says so.

#### Scenario: A tab gone and back

- **WHEN** a session's only tab disconnects and reconnects with the session's id
- **THEN** the presenter on top receives `Attached(False)`, then `Attached(True)`, and the tab is drawn as it was
