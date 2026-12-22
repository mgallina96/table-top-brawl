## ADDED Requirements

### Requirement: The fight screen laid out in the browser

The client SHALL lay out a view marked `layout: "fight"` (the fight screen's and the replay viewer's) from the window's
size and the panes shown, by the sizes of `fight-screen`'s "Map-first layout", and SHALL show and hide its panes itself:
the map hidden, shown, wide or big, the log shown, on the whole screen or hidden. The host SHALL send every pane whatever
is shown, with no size. A pane hidden and shown again SHALL keep its scroll, and the map its view.

#### Scenario: A pane hidden with a server that doesn't answer

- **WHEN** the server stops answering and the user presses `N` until the log hides
- **THEN** the log is gone and the map has its rows on the next display frame

#### Scenario: Nothing sent for a switch

- **WHEN** the user makes the map wide with `m`
- **THEN** the host's answers hold no pane and no cell of the map

#### Scenario: A pane keeps its place

- **WHEN** the log is scrolled up 20 lines, the map made big and brought back
- **THEN** the log is where it was scrolled

#### Scenario: Every key has one side

- **WHEN** each key bound on the fight screen is pressed with the actions focused, then with the map focused
- **THEN** the client answers those listed in the tree's `switches` and the map's `view_keys`, the host every other, and none
  is answered by both

### Requirement: Settings kept by the host

When a switch the browser holds is remembered between fights (the 3D view, the log hidden), the client SHALL send it as
`{type: "setting", key, value}` and the host SHALL write it to the data root's `settings.json`. The host SHALL take only
`map_3d` and `hide_log`, with a boolean, and SHALL answer anything else with an error and write nothing. The first view
SHALL carry both.

#### Scenario: Remembered

- **WHEN** the client sends the setting `hide_log` true and another fight is opened
- **THEN** `settings.json` has `"hide_log": true` and the fight opens with no log pane

#### Scenario: Another key

- **WHEN** a message asks to set `narrator_model`
- **THEN** the answer is an error and `settings.json` isn't written

## MODIFIED Requirements

### Requirement: Focus mirrored, keys to the router

The client SHALL mark the component holding the focus and every container around it, so a focused pane
draws its focus border as Textual's `.pane:focus-within`, and SHALL give the DOM focus to it when it is a field or a
code editor. On the fight screen a panel's focus key, Esc back to the actions and a click on a pane SHALL move the focus in the
page at once, the client telling the host with a number (`{type: "focus", id, n}`) before any later key; an answer made
before the client's latest move SHALL NOT move it back, and a focus the host moves after it SHALL hold. Every key the page receives SHALL go to the server under Textual's name, as protocol v1 sent it, except
the editing keys of a field holding the DOM focus (Typing in native fields), a focused map's view keys and the fight
screen's switches; the bindings, panel keys, focus moves
and Esc rules SHALL be the presenters' through `fights.present.keys`.

#### Scenario: A panel key moves the focus

- **WHEN** the fight screen is open in Chromium with the actions list focused and the map's panel key is pressed
- **THEN** the map's pane carries the focus border and the actions pane does not

#### Scenario: The focus doesn't wait

- **WHEN** the server takes a second to answer and `D` then `F` are pressed
- **THEN** the fighters' pane has the lit border at once, and keeps it as both answers come in

#### Scenario: A key after the focus

- **WHEN** `m` then `enter` are pressed before any answer
- **THEN** the host takes `enter` with the map focused

#### Scenario: Enter in a field goes to the presenter

- **WHEN** the editor's New action name field holds the DOM focus and Enter is pressed
- **THEN** the server receives `enter` and the presenter acts on it as the harness's `press("enter")` does
