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

/** The pans of a drag sent one at a time: while one waits for its answer (`wait(done)` calls `done` when the server's
 * next frame is in), the moves that follow add up and go as one pan after it, so a fast drag never queues a frame
 * per cell behind the mouse. */
export class PanSender {
  private pending: [number, number] = [0, 0];
  private inFlight = false;

  /** Called when the last answer is in and nothing is held back. */
  onIdle: (() => void) | null = null;

  constructor(
    private readonly sendPan: (dx: number, dy: number) => void,
    private readonly wait: (done: () => void) => void,
  ) {}

  pan(dx: number, dy: number): void {
    this.pending = [this.pending[0] + dx, this.pending[1] + dy];
    if (!this.inFlight) this.flush();
  }

  /** Nothing sent waits for its answer, nothing is held back. */
  get idle(): boolean {
    return !this.inFlight && !this.pending[0] && !this.pending[1];
  }

  private flush(): void {
    const [dx, dy] = this.pending;
    if (!dx && !dy) return this.onIdle?.();
    this.pending = [0, 0];
    this.inFlight = true;
    this.sendPan(dx, dy);
    this.wait(() => {
      this.inFlight = false;
      this.flush();
    });
  }
}

/** How far (in cells) the map slides ahead of the server's frames during a drag, at most: the rest of a cell and a
 * pan in flight; at the map's edge, where the window can't move, the map slides no further than this. */
export const SLIDE_MAX = 1.5;

/** How far a window can move, in cells: [least, most] across, [least, most] down. */
export type Reach = [number, number, number, number];

/** A middle-button drag on a map: the pixels it moved, turned into whole cells (`cell`: a cell's width and height in
 * pixels), what's left kept for the next move. `pan(dx, dy)` gets the window's move: the opposite way (the map
 * follows the mouse). In the 3D view the places are the floor's points under the mouse, in cells: a cell is 1. slide() is how far to shift the drawn map so it sits under the mouse between two frames. */
export class DragPan {
  private x = 0;
  private y = 0;
  private totalX = 0; // the mouse's move since the press, px
  private totalY = 0;
  private sentX = 0; // the window's move asked for, cells
  private sentY = 0;
  private win: [number, number] | null = null; // the window's first cell at the press
  private reach: Reach | null = null; // how far the window can move from there, where the caller knows

  constructor(
    private readonly cell: () => [number, number],
    private readonly pan: (dx: number, dy: number) => void,
  ) {}

  start(x: number, y: number, win: [number, number] | null = null, reach: Reach | null = null): void {
    [this.x, this.y, this.totalX, this.totalY, this.sentX, this.sentY] = [x, y, 0, 0, 0, 0];
    this.win = win ? [win[0], win[1]] : null;
    this.reach = reach;
  }

  move(x: number, y: number): void {
    this.totalX += x - this.x;
    this.totalY += y - this.y;
    [this.x, this.y] = [x, y];
    this.ask((v, c) => Math.trunc(v / c));
  }

  /** The release: the rest of a cell rounded (more than half: one more), so the map settles on the nearest cell. */
  end(): void {
    this.ask((v, c) => Math.round(v / c));
    const [w, h] = this.cell();
    [this.totalX, this.totalY] = [-this.sentX * w, -this.sentY * h];
  }

  /** The window's move the mouse asks for now (cells, `cells(px, cell)`), less what was asked already: sent. */
  private ask(cells: (px: number, cell: number) => number): void {
    const [w, h] = this.cell();
    const [tx, ty] = this.total(w, h);
    const dx = -cells(tx, w) - this.sentX;
    const dy = -cells(ty, h) - this.sentY;
    if (!dx && !dy) return;
    this.sentX += dx;
    this.sentY += dy;
    this.pan(dx || 0, dy || 0);
  }

  /** The mouse's move (px), held where the window's reach ends (coming back it moves again as the mouse is there). */
  private total(w: number, h: number): [number, number] {
    if (!this.reach) return [this.totalX, this.totalY];
    const [x0, x1, y0, y1] = this.reach;
    return [Math.max(-x1 * w, Math.min(-x0 * w, this.totalX)), Math.max(-y1 * h, Math.min(-y0 * h, this.totalY))];
  }

  /** The shift (px) that puts the map drawn with its window at `win` under the mouse: the mouse's move less what the
   * frames have moved it already, at most SLIDE_MAX cells either way (any, with a reach: the move stops at it); none without a window to go by. */
  slide(win: [number, number] | null): [number, number] {
    if (!win || !this.win) return [0, 0];
    const [w, h] = this.cell();
    const most = this.reach ? Infinity : SLIDE_MAX;
    const [tx, ty] = this.total(w, h);
    const clamp = (v: number, c: number) => Math.max(-most * c, Math.min(most * c, v)) || 0;
    return [clamp(tx + (win[0] - this.win[0]) * w, w), clamp(ty + (win[1] - this.win[1]) * h, h)];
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
