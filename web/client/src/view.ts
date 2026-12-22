// A map's view, the browser's own (map-view-client): the window on the level the node holds, its zoom, whether it
// follows the action, its cursor. No DOM, no Svelte: Map.svelte feeds it the node's fields (take()) and the pane's
// size (resize()), App.svelte the keys (act()), and draws its layout(). A port of what MapState and Viewport were.
//
// Cells: everything the node says and everything told to the server is a map cell (the engine's; levels lie one under
// the other in its rows); the window is in the cells of the level shown, from its first, so another level shows the
// same part. Two windows: the strict one stays inside the map (the flat map); the loose one (`loose`: what the 3D
// view's camera looks at) keeps its size and goes past the map's edges while its middle cell is on the map.
// At rest `x` and `y` are whole; a drag moves them by fractions.

export type XY = [number, number];
export type Rect = [number, number, number, number]; // first column, first row, columns, rows

export const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4];
export const MARGIN = 2; // the cells kept between a cell shown and the window's edges
export const FIT_MIN = 0.25; // a fit's zooms: from here to the last of ZOOMS, in steps of ...
export const FIT_STEP = 0.05;
export const RULER_MIN: XY = [12, 8]; // the rulers are drawn on a window of this many cells or more

/** What the node says of the view (kit.Map's fields). */
export interface ViewFields {
  size: XY; // the level's columns and rows
  origin: XY;
  shade: "all" | XY[];
  home: XY | null;
  actor: XY | null;
  name: string;
  jumps: XY[];
  cursor: [number, number, number] | null;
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
  tactical: XY;
  ruler: boolean;
}

/** What the view tells its owner. */
export interface ViewHooks {
  changed: () => void;
  cursorMoved: (cell: XY) => void; // a step of ours, for the server
  levelWanted: (cell: XY) => void; // it follows a cell on a level not shown
}

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
const half = (n: number) => Math.floor(n / 2);

export class MapView {
  zoom = 1;
  fitted = false;
  follow = true;
  loose = false;
  cursor: XY | null = null;
  hooks: ViewHooks = { changed: () => {}, cursorMoved: () => {}, levelWanted: () => {} };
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
  private pending: [XY, string] | null = null; // a look waiting for the pane's size or for its level
  private wanted = ""; // the cell whose level was asked for
  private cursorAt = 0; // the number of the last cursor taken
  private jumped: number | null = null;
  private before: { zoom: number; x: number; y: number } | null = null; // before the fit
  private opening = true; // no zoom chosen yet: the node's `opens` still counts
  private grabbedAt: XY = [0, 0];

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
      this.pending = [[look[1], look[2]], look[3]];
    }
    const levelled = !!was && was.origin.join() !== f.origin.join();
    if (levelled && !this.pending) {
      this.follow = false; // the player went to another level
      this.last = null;
    }
    this.fit();
    if (!f.cursor) this.cursor = null;
    const placed = !!f.cursor && (this.cursor === null || f.cursor[0] !== this.cursorAt);
    if (f.cursor && placed) {
      this.cursorAt = f.cursor[0];
      this.cursor = [f.cursor[1], f.cursor[2]];
    }
    this.applyLook();
    if (placed) this.reveal(this.cursor);
    this.hooks.changed();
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
    const [cell, kind] = this.pending;
    if (kind === "follow" && !this.follow) {
      this.pending = null;
      return;
    }
    if (!this.onLevel(cell)) {
      if (kind !== "follow") this.pending = null;
      else if (this.wanted !== cell.join()) {
        this.wanted = cell.join(); // asked once; the look waits for the level
        this.hooks.levelWanted(cell);
      }
      return;
    }
    this.pending = null;
    this.wanted = "";
    this.last = { cell, kind };
    this.show(cell, kind);
  }

  private show(cell: XY, kind: string): void {
    if (!this.onLevel(cell)) return;
    if (kind === "show") this.reveal(cell);
    else this.centreOn(cell);
  }

  // ------------------------------------------------------------------ the window

  private rel([x, y]: XY): XY {
    const o = this.f?.origin ?? [0, 0];
    return [x - o[0], y - o[1]];
  }

  private onLevel(cell: XY): boolean {
    const [x, y] = this.rel(cell);
    const [w, h] = this.f?.size ?? [0, 0];
    return x >= 0 && y >= 0 && x < w && y < h;
  }

  /** The cells of room the pane has at zoom `z`, the rulers' among them, and whether they are drawn. */
  private room(z: number): { cols: number; rows: number; ruler: boolean } {
    const [w, h] = this.f?.size ?? [1, 1];
    const p = this.pane ?? { chars: 0, lines: 0, autoW: false, autoH: false };
    const ruler = !!this.f?.rulers && (p.autoW || half(p.chars) >= RULER_MIN[0]) && (p.autoH || p.lines >= RULER_MIN[1]);
    const r = ruler ? 1 : 0;
    // a hair over: a quotient like 60 / 1.25 may come out just under the whole number
    const fit = (room: number) => Math.max(1 + r, Math.floor(room / z + 1e-6));
    return { cols: p.autoW ? w + r : fit(half(p.chars)), rows: p.autoH ? h + r : fit(p.lines), ruler };
  }

  private holdsAll(z: number): boolean {
    const [w, h] = this.f!.size;
    const { cols, rows, ruler } = this.room(z);
    if (this.pane?.autoW && this.pane.autoH) return z <= 1; // the map gives the room
    return cols - Number(ruler) >= w && rows - Number(ruler) >= h;
  }

  /** The biggest zoom at which the window holds the whole level (FIT_MIN when none does). */
  private fitZoom(): number {
    let lo = Math.round(FIT_MIN / FIT_STEP);
    let hi = Math.round(ZOOMS[ZOOMS.length - 1] / FIT_STEP);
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
    if (this.f.fixed !== null) this.zoom = this.f.fixed;
    else if (this.opening && this.f.opens) {
      this.opening = false;
      const whole = this.holdsAll(1);
      this.fitted = this.f.opens === "fit" || (this.f.opens === "shrink" ? !whole : whole);
    }
    if (this.fitted) this.zoom = this.fitZoom();
    const [w, h] = this.f.size;
    const { cols, rows, ruler } = this.room(this.zoom);
    const [c, r] = [cols - Number(ruler), rows - Number(ruler)];
    if (this.loose) {
      const [mx, my] = this.middle();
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
    const [w, h] = this.f?.size ?? [1, 1];
    if (this.loose) return [-half(this.cols), w - 1 - half(this.cols), -half(this.rows), h - 1 - half(this.rows)];
    return [0, Math.max(0, w - this.cols), 0, Math.max(0, h - this.rows)];
  }

  private clampIn(): void {
    const [x0, x1, y0, y1] = this.reach();
    [this.x, this.y] = [clamp(this.x, x0, x1), clamp(this.y, y0, y1)];
  }

  /** The strict window of a loose one (the window itself otherwise). */
  private strict(): Rect {
    const [w, h] = this.f?.size ?? [1, 1];
    const [cols, rows] = [Math.min(this.cols, w), Math.min(this.rows, h)];
    const [mx, my] = this.middle();
    return [clamp(mx - half(cols), 0, w - cols), clamp(my - half(rows), 0, h - rows), cols, rows];
  }

  private centreOn(cell: XY): void {
    let [x, y] = this.rel(cell);
    const [w, h] = this.f!.size;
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
    this.x = side(at[0], this.x, this.cols, this.f.size[0]);
    this.y = side(at[1], this.y, this.rows, this.f.size[1]);
    this.clampIn();
  }

  // ------------------------------------------------------------------ the player's gestures

  private gesture(): void {
    this.last = this.pending = null;
  }

  pan(dx: number, dy: number): void {
    this.gesture();
    [this.x, this.y] = [this.x + dx, this.y + dy];
    this.clampIn();
    this.follow = false;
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
    if (dx || dy) this.follow = false;
    this.hooks.changed();
  }

  /** The release: the window on the nearest cell. */
  drop(): void {
    if (!this.dragging) return;
    this.dragging = false;
    [this.x, this.y] = [Math.round(this.x), Math.round(this.y)];
    this.hooks.changed();
  }

  /** One of ZOOMS in (1) or out (-1); false: none that way, or the zoom is fixed. */
  zoomStep(step: number): boolean {
    if (!this.f || this.f.fixed !== null) return false;
    const off = ZOOMS.map((z) => Math.abs(z - this.zoom));
    let i = off.indexOf(Math.min(...off));
    if (this.fitted && (ZOOMS[i] - this.zoom) * step > 0) i -= step; // from a fit between two: the next that way
    const j = clamp(i + step, 0, ZOOMS.length - 1);
    if (j === i) return false;
    const panned = !this.follow && !this.fitted; // the player chose this place: its middle stays
    const [mx, my] = this.middle();
    this.gesture();
    this.zoom = ZOOMS[j];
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
      this.fit();
    } else {
      const was = this.before;
      this.zoom = was?.zoom ?? 1;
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
      if (this.onLevel(cell)) this.centreOn(cell);
      else {
        this.pending = [cell, "turn"]; // shown once its level is
        this.hooks.levelWanted(cell);
      }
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
    else return false;
    return true;
  }

  // ------------------------------------------------------------------ what is drawn

  /** Whether the cursor may go to a map cell. */
  takes(cell: XY): boolean {
    return this.f?.shade === "all" ? this.onLevel(cell) : this.shaded.has(cell.join());
  }

  layout(): ViewLayout {
    const { cols, rows, ruler } = this.room(this.zoom);
    const r = Number(ruler);
    const cam: Rect = [this.x, this.y, this.cols, this.rows];
    const win = this.loose ? this.strict() : cam;
    return { zoom: this.zoom, win, cam, tactical: [cols - r - win[2] + 2 * r, half(rows - r - win[3]) + r], ruler };
  }

  /** The map cell at a point of the flat map (CSS pixels from its stage's corner; `cw`, `lh`: a character's at 100%). */
  cellAt(px: number, py: number, cw: number, lh: number): XY | null {
    const { zoom, win, tactical } = this.layout();
    const col = (px / (cw * zoom) - tactical[0]) / 2;
    const row = py / (lh * zoom) - tactical[1];
    if (col < 0 || row < 0 || col >= win[2] || row >= win[3]) return null;
    const o = this.f?.origin ?? [0, 0];
    return [Math.floor(col + win[0]) + o[0], Math.floor(row + win[1]) + o[1]];
  }

  /** The actor's cell isn't in the window. */
  get actorOff(): boolean {
    const a = this.f?.actor;
    if (!a || !this.sized) return false;
    const [x, y] = this.rel(a);
    return !this.onLevel(a) || !inside([x, y], [this.x, this.y, this.cols, this.rows]);
  }

  /** The view's own words in the pane's border. */
  words(): string[] {
    const pct = Math.round(this.zoom * 100);
    const out: string[] = [];
    if (this.f?.fixed === null && this.fitted) out.push(`zoom fit ${pct}%`);
    else if (this.f?.fixed === null && pct !== 100) out.push(`zoom ${pct}%`);
    if (this.actorOff && this.f?.name) out.push(`${this.f.name} off screen (c)`);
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
