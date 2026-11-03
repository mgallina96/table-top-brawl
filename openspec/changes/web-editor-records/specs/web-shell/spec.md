## ADDED Requirements

### Requirement: Code regions

The protocol SHALL carry a `CodeEditor` component as a code region, the one region the client edits itself, and its
version SHALL go up one minor step with this change. The server SHALL send a code region's rectangle, its text, the
text's version, whether it has the focus and the keys the client must send on as `key` messages instead of editing
with them (Esc and the program's priority bindings); a new text SHALL come with a higher version. The client SHALL
send `edit` (the region, the version it edited, and its changes as from, to and inserted text) after each change to
the text; the host SHALL apply an `edit` of the current version to the component's text and give the presenter
`Changed` with the whole text, and SHALL drop an `edit` of an older version. The cells inside a code region SHALL be
left out of the region's patches; its border and title SHALL be cells like any region's.

#### Scenario: An edit reaches the presenter

- **WHEN** a code region holds `{"cost": 1}` at version 3 and the client sends `edit` at version 3 replacing the `1`
  with `2`
- **THEN** the presenter receives `Changed` with `{"cost": 2}` and the component's text is that

#### Scenario: A stale edit dropped

- **WHEN** the presenter sets a new text (version 4) while the client sends an `edit` at version 3
- **THEN** the edit is dropped, the text is the presenter's, and the client gets version 4's text

#### Scenario: Esc from the text

- **WHEN** the code region has the focus in the client and Esc is pressed
- **THEN** the client sends `key` `escape` and the text is unchanged
