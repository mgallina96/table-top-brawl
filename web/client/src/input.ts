// What the client sends for the keyboard and the mouse: Textual's key names, typed text, and mouse events as cells.
//
// A key with a printable character and no ctrl, alt or meta is typed text (the server sends it to a focused text
// field, or as its key name to the screen); any other key is sent by its Textual name (`ctrl+r`, `f5`, `shift+tab`).
// Every key sent has its browser action stopped (preventDefault): a page reload on f5 or ctrl+r, the address bar on
// ctrl+l, saving on ctrl+s, printing on ctrl+p, find on ctrl+f, the browser's undo on ctrl+z / ctrl+y. The browser
// keeps some keys whatever a page does (KEPT: a new window or tab, closing it, the next tab): the server's key audit
// gives every binding on one of them a second key.

/** The keys a browser tab never receives (tests/test_web_shell.py's key audit holds the same list). */
export const KEPT = ["ctrl+n", "ctrl+t", "ctrl+w", "ctrl+shift+n", "ctrl+shift+t", "ctrl+shift+w", "ctrl+tab"];

/** The fight screen's own ctrl keys (keyboard): the browser zooms, opens its settings, a search or a page's information
 * on several of them. */
export const VIEW = ["ctrl+k", "ctrl+i", "ctrl+0", "ctrl+plus", "ctrl+minus", "ctrl+comma", "ctrl+full_stop", "ctrl+home", "ctrl+left", "ctrl+right", "ctrl+up", "ctrl+down"];

/** The keys that would act on the page or the browser unless stopped (the client stops them and sends them on). */
export const GUARDED = ["f5", "ctrl+r", "ctrl+l", "ctrl+s", "ctrl+p", "ctrl+f", "ctrl+z", "ctrl+y", "ctrl+c", ...VIEW];

const NAMED: Record<string, string> = {
  ArrowLeft: "left",
  ArrowRight: "right",
  ArrowUp: "up",
  ArrowDown: "down",
  Home: "home",
  End: "end",
  PageUp: "pageup",
  PageDown: "pagedown",
  Enter: "enter",
  Escape: "escape",
  Backspace: "backspace",
  Delete: "delete",
  Insert: "insert",
  Tab: "tab",
  " ": "space",
};

export interface KeyLike {
  key: string;
  code?: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  shiftKey: boolean;
}

/** What a keydown sends: `{text}` for a typed character, `{key}` for a named key, or null for one not sent. */
export function keyMessage(ev: KeyLike): { type: "key"; key: string } | { type: "text"; text: string } | null {
  if (ev.metaKey) return null; // the system's own (cmd+... on a Mac)
  if (["Shift", "Control", "Alt", "Meta", "CapsLock"].includes(ev.key)) return null;
  const view = ev.ctrlKey && !ev.altKey ? viewKey(ev) : null;
  if (view) return { type: "key", key: view };
  const mods: string[] = [];
  if (ev.ctrlKey) mods.push("ctrl");
  if (ev.altKey) mods.push("alt");
  let base: string | null = null;
  if (ev.key in NAMED) base = NAMED[ev.key];
  else if (/^F\d{1,2}$/.test(ev.key)) base = ev.key.toLowerCase();
  else if (ev.key.length === 1 || Array.from(ev.key).length === 1) {
    if (!mods.length) return { type: "text", text: ev.key };
    // with ctrl or alt, the key's letter or digit (the character typed may be another one)
    const code = ev.code ?? "";
    const m = /^(?:Key([A-Z])|Digit(\d))$/.exec(code);
    base = m ? (m[1] ?? m[2]).toLowerCase() : ev.key.toLowerCase();
  }
  if (base === null) return null;
  if (ev.shiftKey && (mods.length || base.length > 1) && base !== "space") mods.push("shift");
  const order = ["ctrl", "alt", "shift"].filter((m) => mods.includes(m));
  return { type: "key", key: [...order, base].join("+") };
}

/** The map's keys on ctrl and a character that isn't a letter, by the character typed, so whatever the layout puts it
 * on (`=` and `_` on the zoom's keys, the numpad's): the browser's page zoom stopped. Null for any other key. */
function viewKey(ev: KeyLike): string | null {
  if (ev.key === "+" || ev.key === "=" || ev.code === "NumpadAdd") return "ctrl+plus";
  if (ev.key === "-" || ev.key === "_" || ev.code === "NumpadSubtract") return "ctrl+minus";
  if (ev.key === "0" || ev.code === "Digit0" || ev.code === "Numpad0") return ev.shiftKey ? null : "ctrl+0";
  if (ev.key === ",") return "ctrl+comma";
  if (ev.key === ".") return "ctrl+full_stop";
  return null;
}

const PUNCTUATION: Record<string, string> = {
  "[": "left_square_bracket",
  "]": "right_square_bracket",
  "<": "less_than_sign",
  ">": "greater_than_sign",
  "?": "question_mark",
  ".": "full_stop",
};

/** The key a keydown's message names, a typed character as the server names it (those the page answers or waits on). */
export function keyName(msg: { type: "key"; key: string } | { type: "text"; text: string }): string {
  return msg.type === "key" ? msg.key : (PUNCTUATION[msg.text] ?? msg.text);
}

/** The modifiers a mouse message carries (protocol 1.1): only those held, so a plain event stays as small. */
export function modifiers(ev: { shiftKey: boolean; ctrlKey: boolean; altKey: boolean }): {
  shift?: true;
  ctrl?: true;
  alt?: true;
} {
  const out: { shift?: true; ctrl?: true; alt?: true } = {};
  if (ev.shiftKey) out.shift = true;
  if (ev.ctrlKey) out.ctrl = true;
  if (ev.altKey) out.alt = true;
  return out;
}
