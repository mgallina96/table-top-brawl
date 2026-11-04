// Which keys a text field keeps while it holds the browser's focus (design D5): typing, the caret's moves and the
// selection's, deleting, the clipboard and undo are the <input>'s own; every other key (Enter, Esc, Tab, up, down,
// a binding, a function key) goes to the server's router as before.
export const FIELD_KEYS = new Set([
  "space",
  "left",
  "right",
  "home",
  "end",
  "backspace",
  "delete",
  "shift+left",
  "shift+right",
  "shift+home",
  "shift+end",
  "ctrl+left",
  "ctrl+right",
  "ctrl+shift+left",
  "ctrl+shift+right",
  "ctrl+backspace",
  "ctrl+delete",
  "ctrl+a",
  "ctrl+c",
  "ctrl+v",
  "ctrl+x",
  "ctrl+z",
  "ctrl+y",
  "ctrl+shift+z",
  "shift+insert",
  "ctrl+insert",
  "shift+delete",
]);

/** Whether a key message stays with a focused field (true) or goes to the server. */
export function fieldKeeps(msg: { type: "key"; key: string } | { type: "text"; text: string }): boolean {
  return msg.type === "text" || FIELD_KEYS.has(msg.key);
}
