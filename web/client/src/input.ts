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

/** The keys that would act on the page or the browser unless stopped (the client stops them and sends them on). */
export const GUARDED = ["f5", "ctrl+r", "ctrl+l", "ctrl+s", "ctrl+p", "ctrl+f", "ctrl+z", "ctrl+y", "ctrl+c"];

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

/** The cell under a point: its column and row from the cell's size in CSS pixels. */
export function cellAt(x: number, y: number, cw: number, lh: number): [number, number] {
  return [Math.max(0, Math.floor(x / cw)), Math.max(0, Math.floor(y / lh))];
}

/** Mouse moves, one message per animation frame at most and only when the cell changed. */
export class MoveCoalescer {
  private pending: [number, number] | null = null;
  private last: [number, number] | null = null;
  private scheduled = false;

  constructor(
    private send: (cell: [number, number]) => void,
    private schedule: (fn: () => void) => void = (fn) => requestAnimationFrame(fn),
  ) {}

  /** The mouse is over `cell` now. */
  move(cell: [number, number]): void {
    this.pending = cell;
    if (this.scheduled) return;
    this.scheduled = true;
    this.schedule(() => {
      this.scheduled = false;
      const cell = this.pending;
      this.pending = null;
      if (!cell) return;
      if (this.last && this.last[0] === cell[0] && this.last[1] === cell[1]) return;
      this.last = cell;
      this.send(cell);
    });
  }
}

export interface WheelLike {
  deltaX: number;
  deltaY: number;
  shiftKey: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
}

/** What the wheel over map `id` at `at` (its text's characters, lines) sends: ctrl (or cmd) the map's zoom, else a
 * pan; null for no move, and for the zoom on a map whose zoom is fixed (icon-preview's zoom strip). */
export function wheelMessage(id: string, ev: WheelLike, at: [number, number], fixed: boolean): Record<string, unknown> | null {
  if (!ev.deltaY && !ev.deltaX) return null;
  const [x, y] = at;
  const dy = (ev.deltaY || ev.deltaX) > 0 ? 1 : -1;
  if (ev.ctrlKey || ev.metaKey) return fixed ? null : { type: "map", id, action: "zoom", x, y, dy };
  return { type: "map", id, action: "wheel", x, y, dy, ...modifiers(ev), ...(ev.deltaX && !ev.deltaY ? { shift: true } : {}) };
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
