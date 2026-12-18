## REMOVED Requirements

### Requirement: The editor runs on presenters, as before

**Reason**: It held the Textual `EditorApp`, a shell running the editor presenter through the adapter, to this
capability's requirements and the editor shots; the cut-over deletes `EditorApp` and `src/fights/ui/editor/`.

**Migration**: This capability's requirements hold for the editor in the browser (`web-editor`); the editor presenter
and its model in `fights.present.editor` stay; the editor shots are taken from the browser (`user-docs`).
