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
  const zoom = ev.ctrlKey && !ev.altKey ? zoomKey(ev) : null;
  if (zoom) return { type: "key", key: zoom };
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

/** Ctrl with plus or minus, whatever the layout puts them on (`=` and `_` on their keys, the numpad's): the map's
 * zoom keys, `ctrl+plus` and `ctrl+minus`, the browser's page zoom stopped. Null for any other key. */
function zoomKey(ev: KeyLike): string | null {
  if (ev.key === "+" || ev.key === "=" || ev.code === "NumpadAdd") return "ctrl+plus";
  if (ev.key === "-" || ev.key === "_" || ev.code === "NumpadSubtract") return "ctrl+minus";
  return null;
}

export interface WheelLike {
  deltaX: number;
  deltaY: number;
  shiftKey: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
}

/** What the wheel over map `id` at `at` (its text's characters, lines) sends: a pan; null for no move, and with ctrl
 * (or cmd, a trackpad's pinch) held: the map zooms on ctrl+plus / ctrl+minus, never on the wheel. */
export function wheelMessage(id: string, ev: WheelLike, at: [number, number]): Record<string, unknown> | null {
  if (!ev.deltaY && !ev.deltaX) return null;
  if (ev.ctrlKey || ev.metaKey) return null;
  const [x, y] = at;
  const dy = (ev.deltaY || ev.deltaX) > 0 ? 1 : -1;
  return { type: "map", id, action: "wheel", x, y, dy, ...modifiers(ev), ...(ev.deltaX && !ev.deltaY ? { shift: true } : {}) };
}

/** A middle-button drag on a map: the pixels it moved, turned into whole cells (`cell`: a cell's width and height in
 * pixels), what's left kept for the next move. `pan(dx, dy)` gets the window's move: the opposite way (the map
 * follows the mouse). */
export class DragPan {
  private x = 0;
  private y = 0;
  private restX = 0;
  private restY = 0;

  constructor(
    private readonly cell: () => [number, number],
    private readonly pan: (dx: number, dy: number) => void,
  ) {}

  start(x: number, y: number): void {
    [this.x, this.y, this.restX, this.restY] = [x, y, 0, 0];
  }

  move(x: number, y: number): void {
    const [w, h] = this.cell();
    this.restX += x - this.x;
    this.restY += y - this.y;
    [this.x, this.y] = [x, y];
    const dx = Math.trunc(this.restX / w);
    const dy = Math.trunc(this.restY / h);
    if (!dx && !dy) return;
    this.restX -= dx * w;
    this.restY -= dy * h;
    this.pan(-dx || 0, -dy || 0);
  }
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
