// A map's view, the browser's own (map-view-client): the window on the level the node holds, its zoom, whether it
// follows the action, its cursor. No DOM, no Svelte: Map.svelte feeds it the node's fields (take()) and the pane's
// size (resize()), App.svelte the keys (act()), and draws its layout(). A port of what MapState and Viewport were.
//
// Cells: everything the node says and everything told to the server is a map cell (the engine's; levels lie one under
// the other in its rows); the window is in the cells of the level shown, from its first, so another level shows the
// same part. Which level shows is the view's too: `<` and `>`, a fighter looked at, a look of the server's; it tells
// the server (levelShown) when it was the one to change it. Two windows: the strict one stays inside the map (the flat map); the loose one (`loose`: what the 3D
// view's camera looks at) keeps its size and goes past the map's edges while its middle cell is on the map.
// At rest `x` and `y` are whole; a drag moves them by fractions.

export type XY = [number, number];
export type Rect = [number, number, number, number]; // first column, first row, columns, rows

// The zoom goes as one over the camera's distance from the map, so a step is a share of the distance there is now: each
// feels the same, near or far.
export const CLOSER = 0.8; // a zoom step in leaves this much of the distance (a step out undoes it)
export const CLOSEST = 2; // the closest a zoom goes: this many cells across the pane's shorter side
export const MARGIN = 2; // the cells kept between a cell shown and the window's edges
export const FIT_MIN = 0.25; // a fit's zooms: from here to the closest, in steps of ...
export const FIT_STEP = 0.05;
export const RULER_MIN: XY = [12, 8]; // the rulers are drawn on a window of this many cells or more

/** A level of the map (a map without levels is one): its place in the engine's cells and whether its cells are in. */
export interface LevelInfo {
  z: number;
  name: string;
  size: XY; // its columns and rows
  origin: XY;
  ready: boolean;
}

/** What the node says of the view (kit.Map's fields). */
export interface ViewFields {
  levels: LevelInfo[]; // from left to right
  shade: "all" | XY[];
  home: XY | null;
  actor: XY | null;
  name: string;
  jumps: XY[];
  cursor: [number, number, number] | null | undefined; // undefined: an answer older than what the page did, let be
  look: [number, number, number, string] | null;
  opens: string;
  fixed: number | null; // a fixed zoom
  rulers: boolean;
  loose: boolean;
}

/** Where the flat map is drawn: its zoom, its window [x, y, columns, rows] in the level's cells, the characters and
 * lines before the window's first cell (padding and rulers) at that zoom, the rulers drawn or not. */
export interface ViewLayout {
  zoom: number;
  win: Rect;
  cam: Rect; // the loose window (the strict one while not loose)
  look: Rect; // what the 3D camera frames: the pane's room at the zoom, not cut to whole cells
  tactical: XY;
  ruler: boolean;
}

/** What the view tells its owner. */
export interface ViewHooks {
  changed: () => void;
  cursorMoved: (cell: XY) => void; // a step of ours, for the server
  levelShown: (z: number, cursor: XY | null) => void; // it went to another level by itself
  notice: (text: string, severity: "information" | "warning") => void;
}

const NOWHERE: LevelInfo = { z: 0, name: "", size: [1, 1], origin: [0, 0], ready: false };

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
const half = (n: number) => Math.floor(n / 2);
/** The middle of a window's `cells` from `at`: its middle cell's own, or the window's where it holds the `full` map. */
const middleOf = (at: number, cells: number, full: number) => (cells >= full ? at + cells / 2 : at + half(cells) + 0.5);

export class MapView {
  zoom = 1;
  fitted = false;
  follow = true;
  loose = false;
  cursor: XY | null = null;
  hooks: ViewHooks = { changed: () => {}, cursorMoved: () => {}, levelShown: () => {}, notice: () => {} };
  /** Which of the node's levels shows. */
  level = 0;
  dragging = false;

  private x = 0;
  private y = 0;
  private cols = 1; // the window's size (the loose one's while loose)
  private rows = 1;
  private pane: { chars: number; lines: number; autoW: boolean; autoH: boolean } | null = null;
  private f: ViewFields | null = null;
  private shaded = new Set<string>();
  private lookedAt = 0; // the number of the last look applied ...
  private last: { cell: XY; kind: string } | null = null; // ... and the look itself, until a gesture
  // a look waiting for the pane's size or for its level to come in; `own`: the player's, the server not knowing it
  private pending: { cell: XY; kind: string; own?: boolean; once?: boolean } | null = null;
  private asked: number | null = null; // the level `<` or `>` asked for, not in yet
  private guess: XY | null = null; // where focus() put the cursor, till the server puts it there itself
  private cursorAt = 0; // the number of the last cursor taken
  private jumped: number | null = null;
  private before: { zoom: number; x: number; y: number } | null = null; // before the fit
  private chosen = false; // the player moved the window since the last fit: this place is theirs
  private opening = true; // no zoom chosen yet: the node's `opens` still counts
  private grabbedAt: XY = [0, 0];
  private shot: Rect | null = null; // what a motion wants in view (follow-camera), in the level's cells

  // ------------------------------------------------------------------ what the server and the page say

  /** The node's fields now. */
  take(f: ViewFields): void {
    const was = this.f;
    this.f = f;
    if (!was || was.shade !== f.shade) this.shaded = new Set(f.shade === "all" ? [] : f.shade.map((c) => c.join()));
    if (was && was.actor?.join() !== f.actor?.join()) this.jumped = null;
    this.loose = f.loose;
    const look = f.look && f.look[0] !== this.lookedAt ? f.look : null;
    if (look) {
      this.lookedAt = look[0];
      this.shot = null; // someone else's turn: back to the player's own zoom
      this.pending = { cell: [look[1], look[2]], kind: look[3] };
      this.asked = null;
    }
    if (!was || this.level >= f.levels.length) this.level = this.opensOn(look && [look[1], look[2]]);
    this.fit();
    const placed = this.placeCursor(f.cursor);
    this.applyLook();
    if (this.asked !== null && f.levels[this.asked]?.ready) this.goLevel(this.asked, true);
    if (placed) this.reveal(this.cursor);
    this.hooks.changed();
  }

  /** The server's cursor taken; whether it put it somewhere (a step of ours comes back with the number it had). */
  private placeCursor(at: ViewFields["cursor"]): boolean {
    if (at === undefined) return false;
    if (at === null) {
      this.cursor = this.guess = null;
      return false;
    }
    if (this.cursor !== null && at[0] === this.cursorAt) return false;
    const guessed = this.guess?.[0] === at[1] && this.guess[1] === at[2];
    [this.cursorAt, this.guess] = [at[0], null];
    if (guessed) return false; // where focus() put it, the steps since kept
    this.cursor = [at[1], at[2]];
    return true;
  }

  /** The level a map opens on: the one with the cell looked at, the actor's, the first that is in. */
  private opensOn(cell: XY | null): number {
    const f = this.f!;
    for (const c of [cell, f.home, f.actor]) {
      const i = c ? this.levelOf(c) : -1;
      if (i >= 0 && f.levels[i].ready) return i;
    }
    return Math.max(0, f.levels.findIndex((l) => l.ready));
  }

  /** The pane's room: characters and lines at 100% (`auto`: that side takes the map's own size). */
  resize(chars: number, lines: number, autoW = false, autoH = false): void {
    const p = this.pane;
    if (p && p.chars === chars && p.lines === lines && p.autoW === autoW && p.autoH === autoH) return;
    this.pane = { chars, lines, autoW, autoH };
    if (!this.f) return;
    this.fit();
    if (this.pending) this.applyLook();
    else if (this.last) this.show(this.last.cell, this.last.kind);
    this.reveal(this.cursor);
    this.hooks.changed();
  }

  private get sized(): boolean {
    const p = this.pane;
    return !!p && (p.autoW || p.chars > 0) && (p.autoH || p.lines > 0);
  }

  private applyLook(): void {
    if (!this.pending || !this.sized || !this.f) return;
    const { cell, kind, own, once } = this.pending;
    const to = this.levelOf(cell);
    if (to < 0 || (kind === "follow" && !this.follow)) {
      this.pending = null;
      return;
    }
    if (!this.f.levels[to].ready) return; // shown once it is in
    this.pending = null;
    if (to !== this.level) this.goLevel(to, !!own || kind === "follow");
    if (kind === "level") return; // the level alone, the window where it is
    this.last = once ? null : { cell, kind };
    this.show(cell, kind);
  }

  /** `cell` looked at by the page itself (the panes switched), until a gesture. */
  lookAt(cell: XY | null, kind: "show" | "turn"): void {
    if (!cell || !this.f) return;
    this.pending = { cell, kind, own: true };
    this.applyLook();
    this.hooks.changed();
  }

  // ------------------------------------------------------------------ the levels

  private get lv(): LevelInfo {
    return this.f?.levels[this.level] ?? NOWHERE;
  }

  /** Which level holds a map cell (-1: none). */
  private levelOf([x, y]: XY): number {
    return (this.f?.levels ?? []).findIndex(({ origin: o, size: s }) => x >= o[0] && y >= o[1] && x < o[0] + s[0] && y < o[1] + s[1]);
  }

  /** Level `i` shown, the window on the same part of it, the cursor on its shaded cell nearest where it was (`tell`:
   * the server doesn't know). */
  private goLevel(i: number, tell: boolean): void {
    if (i === this.level) return;
    const from = this.lv.origin;
    this.level = i;
    this.asked = null;
    this.fit();
    if (tell && this.cursor && !this.onLevel(this.cursor)) this.cursor = this.nearest([this.cursor[0], this.cursor[1] + this.lv.origin[1] - from[1]]);
    if (tell) this.hooks.levelShown(this.lv.z, this.cursor);
  }

  /** The level's shaded cell nearest `at` (null: none). */
  private nearest(at: XY): XY | null {
    if (this.f?.shade === "all") return at;
    let best: [number, XY] | null = null;
    for (const c of (this.f?.shade ?? []) as XY[]) {
      if (!this.onLevel(c)) continue;
      const far = Math.max(Math.abs(c[0] - at[0]), Math.abs(c[1] - at[1]));
      const before = best && (far - best[0] || c[1] - best[1][1] || c[0] - best[1][0]);
      if (before === null || before < 0) best = [far, c];
    }
    return best && best[1];
  }

  /** `<` (-1) and `>` (1): the level on the left or the right, following off. */
  private levelStep(step: number): void {
    const levels = this.f?.levels ?? [];
    if (levels.length < 2) return this.hooks.notice("This map has one level", "warning");
    const at = this.asked ?? this.level;
    if (!levels[at + step]) return this.hooks.notice(`No level ${step < 0 ? "below" : "above"} ${levels[at].name}`, "information");
    this.gesture();
    this.follow = false;
    if (levels[at + step].ready) this.goLevel(at + step, true);
    else this.asked = at + step; // shown as soon as it is in
    this.hooks.changed();
  }

  // ------------------------------------------------------------------ the focus the page gives and takes

  /** The map takes the focus here: the cursor where the server will put it, so the keys that follow move it. */
  focus(): void {
    if (this.cursor || !this.f) return;
    const { shade, home } = this.f;
    if (shade !== "all") {
      const here = shade.filter((c) => this.onLevel(c));
      const cells = here.length || this.f.levels.length < 2 ? here : shade;
      const first = [...cells].sort((a, b) => a[0] - b[0] || a[1] - b[1])[0];
      const homed = home && cells.some((c) => c[0] === home[0] && c[1] === home[1]);
      this.cursor = homed ? home : (first ?? null);
    } else this.cursor = home && this.onLevel(home) ? home : this.lv.origin;
    this.guess = this.cursor;
    this.reveal(this.cursor);
    this.hooks.changed();
  }

  blur(): void {
    this.cursor = this.guess = null;
    this.hooks.changed();
  }

  private show(cell: XY, kind: string): void {
    if (!this.onLevel(cell)) return;
    if (kind === "show") this.reveal(cell);
    else this.centreOn(cell);
  }

  // ------------------------------------------------------------------ the window

  private rel([x, y]: XY): XY {
    const o = this.lv.origin;
    return [x - o[0], y - o[1]];
  }

  private onLevel(cell: XY): boolean {
    const [x, y] = this.rel(cell);
    const [w, h] = this.lv.size;
    return x >= 0 && y >= 0 && x < w && y < h;
  }

  /** The cells of room the pane has at zoom `z`, the rulers' among them, and whether they are drawn. */
  private room(z: number): { cols: number; rows: number; ruler: boolean } {
    const [w, h] = this.lv.size;
    const p = this.pane ?? { chars: 0, lines: 0, autoW: false, autoH: false };
    const ruler = !!this.f?.rulers && (p.autoW || half(p.chars) >= RULER_MIN[0]) && (p.autoH || p.lines >= RULER_MIN[1]);
    const r = ruler ? 1 : 0;
    // a hair over: a quotient like 60 / 1.25 may come out just under the whole number
    const fit = (room: number) => Math.max(1 + r, Math.floor(room / z + 1e-6));
    return { cols: p.autoW ? w + r : fit(half(p.chars)), rows: p.autoH ? h + r : fit(p.lines), ruler };
  }

  private holdsAll(z: number): boolean {
    const [w, h] = this.lv.size;
    const { cols, rows, ruler } = this.room(z);
    if (this.pane?.autoW && this.pane.autoH) return z <= 1; // the map gives the room
    return cols - Number(ruler) >= w && rows - Number(ruler) >= h;
  }

  /** The closest zoom: CLOSEST cells across the pane's shorter side. */
  private closest(): number {
    const p = this.pane;
    const sides = p ? [p.autoW ? Infinity : half(p.chars), p.autoH ? Infinity : p.lines] : [];
    const across = Math.min(...sides);
    return Number.isFinite(across) ? Math.max(1, across / CLOSEST) : 1; // the map gives the room: nothing to fill
  }

  /** The biggest zoom at which the window holds the whole level (FIT_MIN when none does). */
  private fitZoom(): number {
    let lo = Math.round(FIT_MIN / FIT_STEP);
    let hi = Math.floor(this.closest() / FIT_STEP + 1e-6);
    const at = (k: number) => Math.round(k * FIT_STEP * 100) / 100;
    if (this.holdsAll(at(hi))) return at(hi);
    while (hi - lo > 1) {
      const mid = half(lo + hi);
      if (this.holdsAll(at(mid))) lo = mid;
      else hi = mid;
    }
    return at(lo);
  }

  /** The window's size for the pane and the zoom, its first cell kept (a loose window: its middle cell). */
  private fit(): void {
    if (!this.f || !this.sized) return;
    const first = this.opening;
    if (this.f.fixed !== null) this.zoom = this.f.fixed;
    else if (this.opening && this.lv.ready) {
      this.opening = false; // as the map opens, never after
      const whole = this.holdsAll(1);
      this.fitted = !!this.f.opens && (this.f.opens === "fit" || (this.f.opens === "shrink" ? !whole : whole));
    }
    if (this.fitted) this.zoom = this.fitZoom();
    const [w, h] = this.lv.size;
    const { cols, rows, ruler } = this.room(this.zoom);
    const [c, r] = [cols - Number(ruler), rows - Number(ruler)];
    if (this.loose) {
      // as it opens, the map's middle: a fight that is over has no actor to look at
      const [mx, my] = first ? [half(w), half(h)] : this.middle();
      [this.cols, this.rows] = [c, r];
      [this.x, this.y] = [mx - half(c), my - half(r)];
    } else {
      // from a loose one (past the map's edge, or bigger than it): the same middle cell where it can
      if (this.x < 0 || this.y < 0 || this.cols > w || this.rows > h) [this.x, this.y] = this.strict();
      [this.cols, this.rows] = [Math.min(c, w), Math.min(r, h)];
    }
    this.clampIn();
  }

  private middle(): XY {
    return [this.x + half(this.cols), this.y + half(this.rows)];
  }

  /** Where the window's first cell can go: columns from, to, rows from, to. */
  private reach(): [number, number, number, number] {
    const [w, h] = this.lv.size;
    if (this.loose) return [-half(this.cols), w - 1 - half(this.cols), -half(this.rows), h - 1 - half(this.rows)];
    return [0, Math.max(0, w - this.cols), 0, Math.max(0, h - this.rows)];
  }

  private clampIn(): void {
    const [x0, x1, y0, y1] = this.reach();
    [this.x, this.y] = [clamp(this.x, x0, x1), clamp(this.y, y0, y1)];
  }

  /** The strict window of a loose one (the window itself otherwise). */
  private strict(): Rect {
    const [w, h] = this.lv.size;
    const [cols, rows] = [Math.min(this.cols, w), Math.min(this.rows, h)];
    const [mx, my] = this.middle();
    return [clamp(mx - half(cols), 0, w - cols), clamp(my - half(rows), 0, h - rows), cols, rows];
  }

  private centreOn(cell: XY): void {
    let [x, y] = this.rel(cell);
    const [w, h] = this.lv.size;
    if (this.loose) {
      if (this.cols >= w) x = half(w); // room for the whole map: nothing to look for
      if (this.rows >= h) y = half(h);
    }
    [this.x, this.y] = [x - half(this.cols), y - half(this.rows)];
    this.clampIn();
  }

  /** The least scroll that leaves MARGIN cells between `cell` and every edge (the map's edges stop it). */
  private reveal(cell: XY | null): void {
    if (!cell || !this.f || !this.sized || !this.onLevel(cell)) return;
    const at = this.rel(cell);
    const side = (v: number, o: number, size: number, full: number): number => {
      const m = Math.max(0, Math.min(MARGIN, half(size - 1)));
      if (v < o + m) return Math.min(o, Math.max(v - m, Math.min(0, full - size)));
      if (v > o + size - 1 - m) return Math.max(o, Math.min(v - (size - 1 - m), Math.max(0, full - size)));
      return o;
    };
    this.x = side(at[0], this.x, this.cols, this.lv.size[0]);
    this.y = side(at[1], this.y, this.rows, this.lv.size[1]);
    this.clampIn();
  }

  // ------------------------------------------------------------------ the camera of a motion (follow-camera)

  /** Keep `cells` (a level's) in view while a motion plays, on top of the player's own window and zoom, which stay as
   * they are; null: back to them. Nothing while the view doesn't follow. Whether what shows changed. */
  frame(cells: Rect | null): boolean {
    const to = this.follow && !this.dragging ? cells : null;
    if (to?.join() === this.shot?.join()) return false;
    const was = JSON.stringify(this.layout());
    this.shot = to;
    if (JSON.stringify(this.layout()) === was) return false;
    this.hooks.changed();
    return true;
  }

  /** What `read` gives with the window and the zoom of the shot, when there is one. */
  private staged<T>(read: () => T): T {
    const to = this.shot && this.staging(this.shot);
    if (!to) return read();
    const own = [this.zoom, this.x, this.y, this.cols, this.rows] as const;
    [this.zoom, this.x, this.y, this.cols, this.rows] = to;
    try {
      return read();
    } finally {
      [this.zoom, this.x, this.y, this.cols, this.rows] = own;
    }
  }

  /** The shot's zoom, first cell, columns and rows: the player's window moved the least that leaves MARGIN cells round
   * it, from farther only when it doesn't fit (never closer than the player's zoom, never past the whole map). */
  private staging([col, row, w, h]: Rect): [number, number, number, number, number] | null {
    const p = this.pane;
    if (!this.f || !p || !this.sized || p.autoW || p.autoH || this.f.fixed !== null || this.fitted) return null;
    const r = Number(this.room(this.zoom).ruler);
    const rooms = [half(p.chars), p.lines];
    const [at, span, full] = [[col, row], [w, h], this.lv.size];
    const sizes = (z: number) => rooms.map((v) => Math.max(1, v / z - r));
    const base = sizes(this.zoom);
    const margins = base.map((size) => clamp((size - 1) / 2, 0, MARGIN));
    const needs = span.map((s, i) => (s + 2 * margins[i] <= base[i] + 1e-6 ? 0 : s + 2 * Math.max(margins[i], 1)));
    const wide = Math.min(this.zoom, ...needs.map((n, i) => (n ? rooms[i] / (n + r) : Infinity)));
    const zoom = Math.max(wide, Math.min(this.zoom, this.fitZoom()));
    const size = sizes(zoom);
    const room = this.room(zoom);
    const cells = [room.cols - r, room.rows - r].map((n, i) => (this.loose ? n : Math.min(n, full[i])));
    const own = [middleOf(this.x, this.cols, full[0]), middleOf(this.y, this.rows, full[1])];
    const first = [0, 1].map((i) => {
      const m = Math.max(0, Math.min(margins[i], (size[i] - span[i]) / 2));
      const [lo, hi] = [at[i] + span[i] + m - size[i] / 2, at[i] - m + size[i] / 2];
      const middle = lo > hi ? at[i] + span[i] / 2 : clamp(own[i], lo, hi);
      const v = middle - (cells[i] >= full[i] ? cells[i] / 2 : half(cells[i]) + 0.5);
      return this.loose ? v : clamp(Math.round(v), 0, full[i] - cells[i]);
    });
    return [zoom, first[0], first[1], cells[0], cells[1]];
  }

  // ------------------------------------------------------------------ the player's gestures

  private gesture(): void {
    if (this.shot) {
      const [mx, my] = this.staged(() => this.middle()); // the player takes over from where the camera is
      this.shot = null;
      [this.x, this.y] = [Math.round(mx) - half(this.cols), Math.round(my) - half(this.rows)];
      this.clampIn();
    }
    this.last = this.pending = null;
    this.asked = null;
  }

  pan(dx: number, dy: number): void {
    this.gesture();
    [this.x, this.y] = [this.x + dx, this.y + dy];
    this.clampIn();
    this.follow = false;
    this.chosen = true;
    this.hooks.changed();
  }

  page(direction: number): void {
    this.pan(0, direction * this.rows);
  }

  /** A middle-button drag begins; drag() then takes the map's whole move since, in cells. */
  grab(): void {
    this.gesture();
    this.dragging = true;
    this.grabbedAt = [this.x, this.y];
  }

  drag(dx: number, dy: number): void {
    if (!this.dragging) return;
    [this.x, this.y] = [this.grabbedAt[0] - dx, this.grabbedAt[1] - dy];
    this.clampIn();
    if (dx || dy) [this.follow, this.chosen] = [false, true];
    this.hooks.changed();
  }

  /** The release: the window on the nearest cell. */
  drop(): void {
    if (!this.dragging) return;
    this.dragging = false;
    [this.x, this.y] = [Math.round(this.x), Math.round(this.y)];
    this.hooks.changed();
  }

  /** A step closer to the map (1) or farther (-1), from the distance it is at (a fit's too). The last step out is the
   * fit, the last one in the closest zoom; a small map shown under its fit (it opened at 100%) goes back to 100%, no
   * farther. False: it is at that end, or its zoom is fixed. */
  zoomStep(step: number): boolean {
    if (!this.f || this.f.fixed !== null) return false;
    const whole = this.fitZoom();
    const farthest = this.fitted || this.zoom >= whole ? whole : Math.min(1, whole);
    const next = Math.round((this.zoom / CLOSER ** step) * 1e9) / 1e9; // rounded: in and out again is the same zoom
    const end = step > 0 ? this.closest() : farthest;
    const to = (end / next) ** step < CLOSER ** -0.5 ? end : next; // under half a step from the end: the end itself
    if ((to - this.zoom) * step <= 0) return false;
    if (to === whole && step < 0) {
      this.toggleFit(); // the whole map, kept whole as the pane is resized
      return true;
    }
    const panned = !this.follow && (!this.fitted || this.chosen); // the player chose this place: its middle stays
    const [mx, my] = this.middle();
    this.gesture();
    this.zoom = to;
    this.fitted = this.opening = false;
    this.fit();
    const cell = this.cursor ?? this.f.home ?? this.f.actor;
    if (!panned && cell && this.onLevel(cell)) this.centreOn(cell);
    else {
      [this.x, this.y] = [mx - half(this.cols), my - half(this.rows)];
      this.clampIn();
    }
    this.hooks.changed();
    return true;
  }

  /** The whole level at the biggest zoom that holds it, and back. */
  toggleFit(): void {
    if (!this.f || this.f.fixed !== null) return;
    this.gesture();
    this.opening = false;
    this.fitted = !this.fitted;
    if (this.fitted) {
      this.before = { zoom: this.zoom, x: this.x, y: this.y };
      this.chosen = false;
      this.fit();
      const [w, h] = this.lv.size;
      [this.x, this.y] = [half(w) - half(this.cols), half(h) - half(this.rows)]; // the whole map, wherever it was panned
      this.clampIn();
    } else {
      const was = this.before;
      this.zoom = was?.zoom ?? Math.max(1, this.fitZoom()); // it opened whole: never farther than that
      this.before = null;
      this.fit();
      const cell = this.cursor ?? this.f.home ?? this.f.actor;
      if (was) [this.x, this.y] = [was.x, was.y];
      else if (cell && this.onLevel(cell)) this.centreOn(cell);
      this.clampIn();
    }
    this.hooks.changed();
  }

  /** The window back on the actor (the cursor when there is none), following again. */
  recentre(): void {
    this.gesture();
    this.follow = true;
    this.goTo(this.f?.actor ?? this.cursor);
  }

  /** The previous (-1) or next (1) fighter centred, in the order the node gives, from the actor on. */
  jump(step: number): void {
    const cells = this.f?.jumps ?? [];
    if (!cells.length) return;
    this.gesture();
    if (this.jumped === null || this.jumped >= cells.length) {
      const here = cells.findIndex((c) => c.join() === this.f?.actor?.join());
      this.jumped = here >= 0 ? here : step > 0 ? -1 : 0;
    }
    this.jumped = (this.jumped + step + cells.length) % cells.length;
    this.follow = false;
    this.goTo(cells[this.jumped]);
  }

  private goTo(cell: XY | null): void {
    if (cell && this.f) {
      this.pending = { cell, kind: "turn", own: true, once: true };
      this.applyLook();
    }
    this.hooks.changed();
  }

  /** The cursor to the next shaded cell that way (none: it stays), the window after it. */
  step(dx: number, dy: number): void {
    if (!this.cursor || !this.f) return;
    let [x, y] = this.cursor;
    for (;;) {
      [x, y] = [x + dx, y + dy];
      if (!this.onLevel([x, y])) break;
      if (!this.takes([x, y])) continue;
      this.cursor = [x, y];
      this.hooks.cursorMoved([x, y]);
      break;
    }
    this.gesture();
    this.reveal(this.cursor);
    this.hooks.changed();
  }

  /** A view key's action, as the node names it ("pan(4,0)"); false: not one of the view's. */
  act(action: string): boolean {
    const [, name, args] = /^(\w+)(?:\(([^)]*)\))?$/.exec(action) ?? [];
    const [a = 0, b = 0] = (args ?? "").split(",").map(Number);
    if (name === "pan") this.pan(a, b);
    else if (name === "page") this.page(a);
    else if (name === "step") this.step(a, b);
    else if (name === "zoom") this.zoomStep(a);
    else if (name === "fit") this.toggleFit();
    else if (name === "recentre") this.recentre();
    else if (name === "jump") this.jump(a);
    else if (name === "level") this.levelStep(a);
    else return false;
    return true;
  }

  // ------------------------------------------------------------------ what is drawn

  /** Whether the cursor may go to a map cell. */
  takes(cell: XY): boolean {
    return this.f?.shade === "all" ? this.onLevel(cell) : this.shaded.has(cell.join());
  }

  /** What the 3D camera frames: the pane's room at the zoom to the fraction of a cell, so every step moves it, round the
   * middle cell's own middle (round the window's where that holds the whole map). `r`: the rulers' cell. */
  private look(r: number): Rect {
    const p = this.pane;
    const side = (at: number, cells: number, full: number, room: number, auto: boolean): XY => {
      const size = auto ? cells : Math.max(1, room / this.zoom - r);
      const middle = middleOf(at, cells, full);
      return [middle - size / 2, size];
    };
    const [w, h] = this.lv.size;
    const [x, cols] = side(this.x, this.cols, w, half(p?.chars ?? 0), p?.autoW ?? true);
    const [y, rows] = side(this.y, this.rows, h, p?.lines ?? 0, p?.autoH ?? true);
    return [x, y, cols, rows];
  }

  layout(): ViewLayout {
    return this.staged(() => this.laid());
  }

  private laid(): ViewLayout {
    const { cols, rows, ruler } = this.room(this.zoom);
    const r = Number(ruler);
    const cam: Rect = [this.x, this.y, this.cols, this.rows];
    const win = this.loose ? this.strict() : cam;
    return { zoom: this.zoom, win, cam, look: this.look(r), tactical: [cols - r - win[2] + 2 * r, half(rows - r - win[3]) + r], ruler };
  }

  /** The map cell at a point of the flat map (CSS pixels from its stage's corner; `cw`, `lh`: a character's at 100%). */
  cellAt(px: number, py: number, cw: number, lh: number): XY | null {
    const { zoom, win, tactical } = this.layout();
    const col = (px / (cw * zoom) - tactical[0]) / 2;
    const row = py / (lh * zoom) - tactical[1];
    if (col < 0 || row < 0 || col >= win[2] || row >= win[3]) return null;
    const o = this.lv.origin;
    return [Math.floor(col + win[0]) + o[0], Math.floor(row + win[1]) + o[1]];
  }

  /** The actor's cell isn't in the window. */
  get actorOff(): boolean {
    const a = this.f?.actor;
    if (!a || !this.sized) return false;
    const [x, y] = this.rel(a);
    return !this.onLevel(a) || !inside([x, y], this.staged((): Rect => [this.x, this.y, this.cols, this.rows]));
  }

  /** The view's own words in the pane's border. */
  words(home = "c"): string[] {
    const pct = Math.round(this.zoom * 100);
    const out: string[] = [];
    if (this.f?.fixed === null && this.fitted) out.push(`zoom fit ${pct}%`);
    else if (this.f?.fixed === null && pct !== 100) out.push(`zoom ${pct}%`);
    if (this.actorOff && this.f?.name) out.push(`${this.f.name} off screen (${home})`);
    return out;
  }
}

export function inside([x, y]: XY, [c, r, cols, rows]: Rect): boolean {
  return x >= c && y >= r && x < c + cols && y < r + rows;
}

// ---------------------------------------------------------------------- the views, outside the components

const views = new Map<string, { map: string; view: MapView }>();

/** The view of the map node `id`: kept while it shows map `mapId` (a pane replaced, a reconnection), else a new one. */
export function viewOf(id: string, mapId: string): MapView {
  const kept = views.get(id);
  if (kept && kept.map === mapId) return kept.view;
  const view = new MapView();
  views.set(id, { map: mapId, view });
  return view;
}

/** Every view forgotten (the tests). */
export function forgetViews(): void {
  views.clear();
}

// ---------------------------------------------------------------------- the line under the map

const ARROWS: Record<string, string> = { "-1,0": "←", "-1,-1": "↖", "0,-1": "↑", "1,-1": "↗", "1,0": "→", "1,1": "↘", "0,1": "↓", "-1,1": "↙" };
export const NO_SIDE = "#9e9e9e"; // a fighter on no side

export interface Piece {
  t: string;
  bold?: boolean;
  dim?: boolean;
  colour?: string;
}

/** The living fighters outside `win` by direction ("←" with a count and a square in the side's colour), then those on
 * other levels ("2 above ■"), cut to `width` characters with "…"; nothing when everyone is in it. `living`: cells of
 * the level and a side's colour; `actor`: the cell left out (the border names them). */
export function offScreen(living: readonly [XY, string][], win: Rect, actor: XY | null, elsewhere: readonly [string, string, number][], width: number): Piece[] {
  const [x0, y0, cols, rows] = win;
  const found = new Map<string, Map<string, number>>();
  for (const [[x, y], colour] of living) {
    if (inside([x, y], win) || (actor && actor[0] === x && actor[1] === y)) continue;
    const way = `${x < x0 ? -1 : x >= x0 + cols ? 1 : 0},${y < y0 ? -1 : y >= y0 + rows ? 1 : 0}`;
    const sides = found.get(way) ?? new Map<string, number>();
    sides.set(colour, (sides.get(colour) ?? 0) + 1);
    found.set(way, sides);
  }
  const out: Piece[] = [];
  for (const [way, arrow] of Object.entries(ARROWS)) {
    const sides = found.get(way);
    if (!sides) continue;
    out.push({ t: `  ${arrow}`, bold: true });
    for (const [colour, n] of sides) out.push({ t: ` ${n} ` }, { t: "■", colour: colour || NO_SIDE });
  }
  for (const word of ["above", "below"]) {
    const there = elsewhere.filter((e) => e[0] === word);
    if (!there.length) continue;
    out.push({ t: `  ${there.reduce((s, e) => s + e[2], 0)} ${word}`, bold: true });
    for (const [, colour] of there) out.push({ t: " ■", colour: colour || NO_SIDE });
  }
  return out.length ? cutTo([{ t: "off screen:", dim: true }, ...out], width) : [];
}

function cutTo(pieces: Piece[], width: number): Piece[] {
  if (pieces.reduce((n, p) => n + p.t.length, 0) <= width) return pieces;
  const out: Piece[] = [];
  let left = Math.max(1, width) - 1;
  for (const p of pieces) {
    const t = p.t.slice(0, left);
    if (t) out.push({ ...p, t });
    left -= t.length;
    if (!left) break;
  }
  return [...out, { t: "…" }];
}

// ---------------------------------------------------------------------- the flat map's callouts

export type Call = [number, number, string, string, string]; // the cell it is about, its words, its two colours

export interface PlacedCall {
  cell: XY; // its first cell
  chars: string[]; // two characters a cell
  fg: string;
  bg: string;
}

/** The callouts placed inside `win`: above the cell each is about, moved left to fit; else below, right, left of it;
 * never on a cell another is about, nor over another one. One about a cell outside the window isn't shown. */
export function placeCalls(calls: readonly Call[], win: Rect): PlacedCall[] {
  const [x0, y0, cols, rows] = win;
  const taken = new Set(calls.map((c) => `${c[0]},${c[1]}`));
  const out: PlacedCall[] = [];
  for (const [ax, ay, text, fg, bg] of calls) {
    const n = Math.ceil(text.length / 2);
    if (!inside([ax, ay], win) || n > cols) continue;
    const sx = clamp(ax, x0, x0 + cols - n);
    const tries: XY[] = [[sx, ay - 1], [sx, ay + 1], [ax + 1, ay], [ax - n, ay]];
    for (const [x, y] of tries) {
      const cells = Array.from({ length: n }, (_, i) => `${x + i},${y}`);
      if (y < y0 || y >= y0 + rows || x < x0 || x + n > x0 + cols || cells.some((c) => taken.has(c))) continue;
      for (const c of cells) taken.add(c);
      out.push({ cell: [x, y], chars: cells.map((_, i) => text.padEnd(2 * n).slice(2 * i, 2 * i + 2)), fg, bg });
      break;
    }
  }
  return out;
}
