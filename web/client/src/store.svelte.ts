// The tree the client holds: the screens the server sent, each node in a NodeBox keyed by its id, patched in place.
//
// A NodeBox keeps its node's fields as one raw value (`n`) and its children as boxes (`kids`): a `set` swaps `n`
// for a copy with the new fields, so only the component of that node draws again; a `replace` builds its children
// anew; a `log` drops and adds lines; a `cells` op writes the map's cells and tells its canvas (no redraw of the
// component). The focus (`ui.focus`) and the ids of the nodes holding it (`ui.path`) are what the components read
// for their focus looks.
import type { CellPatch, Node, Op, Screen, ToastData } from "./protocol";
import { opening, type PanesNode, type ScreenState, type Settings } from "./screen";

export class NodeBox {
  n = $state.raw<Node>({ k: "", id: "" });
  kids = $state.raw<NodeBox[]>([]);
  parent: NodeBox | null;
  /** A pane's: the words of the map view in it, before its own subtitle (Map.svelte sets them). */
  lead = $state("");
  /** ... the name of the level it shows (what LEVEL_MARK in the pane's title stands for), and "sides" after its words. */
  level = $state("");
  /** A pane of the fight screen not shown (Panes.svelte sets it): kept in the page, its map at rest. */
  hidden = $state(false);
  /** A map's canvas: told of the cells an op changed (set by the Map component). */
  onCells: ((cells: CellPatch[]) => void) | null = null;
  /** A map's 3D view: told of the floor's cells a `floor` op changed (web-map-3d). */
  onFloor: ((cells: CellPatch[]) => void) | null = null;

  constructor(n: Node, parent: NodeBox | null, index: Map<string, NodeBox>) {
    this.parent = parent;
    this.load(n, index);
  }

  /** Take node `n` whole (its children built as boxes, each indexed). */
  load(n: Node, index: Map<string, NodeBox>): void {
    index.set(n.id, this);
    this.n = n;
    this.kids = (n.c ?? []).map((c) => new NodeBox(c, this, index));
  }
}

export interface ScreenBox {
  modal: boolean;
  root: NodeBox;
  index: Map<string, NodeBox>;
}

export const ui = $state({
  screens: [] as ScreenBox[],
  focus: null as string | null,
  path: new Set<string>() as Set<string>,
  toasts: [] as ToastData[],
  notes: [] as ToastData[], // the page's own, after the server's
  size: [160, 45] as [number, number], // the window's cells
  told: 0, // the number of the page's last message with one (a focus, a setting) ...
  taken: 0, // ... and of the last the server had taken when it made its last answer
  settings: { map_3d: true, hide_log: false } as Settings,
  fight: null as { key: string; back: number; state: ScreenState } | null, // the panes' state, kept while the fight is
  generation: 0, // a new view (the components scroll their focus and highlights into view again)
});

/** A whole view: the screens built afresh. */
export function setView(screens: Screen[], focus: string | null, toasts: ToastData[]): void {
  ui.screens = screens.map((s) => {
    const index = new Map<string, NodeBox>();
    return { modal: !!s.modal, root: new NodeBox(s.root, null, index), index };
  });
  ui.toasts = toasts;
  ui.generation++;
  setFocus(focus);
}

export const LEVEL_MARK = "\ue000"; // in a map's pane's title: the level shown is named there (kit.LEVEL_MARK)

/** A pane's title, the level its map shows named in it. */
export const titled = (title: string, level: string): string => title.replace(LEVEL_MARK, level ? ` · ${level}` : "");

/** Pane `n`'s title, `box` it or in it: while its panel has the focus the panel's key is followed by those of z, q and v
 * it answers ("Log (l · z q)", kit.Pane's `keys`). Among the fight's panes a panel is all of its place in the grid. */
export function titleOf(box: NodeBox | null, n: Node | null | undefined): string {
  const title = (n?.title as string) ?? "";
  const keys = n?.keys as string | undefined;
  if (!keys || !box) return title;
  let at: NodeBox = box;
  for (let up: NodeBox | null = box; up; up = up.parent) if (up.parent?.n.k === "Panes") at = up;
  const lit = ui.path.has(at.n.id) || ui.focus === at.n.id;
  return lit ? title.replace(`(${keys[0]})`, `(${keys})`) : title;
}

/** An answer older than what the page did since: its focus and its maps' cursors are let be. */
export const stale = (): boolean => ui.taken < ui.told;

/** The nearest box of kind `k` round `box` (itself not). */
export function around(box: NodeBox, k: string): NodeBox | null {
  let at = box.parent;
  while (at && at.n.k !== k) at = at.parent;
  return at;
}

/** The fight screen's box on the top screen (or the topmost one with it: `anywhere`), or null. */
export function fightBox(anywhere = false): NodeBox | null {
  for (const s of [...ui.screens].reverse()) {
    for (const box of s.index.values()) if (box.n.k === "Panes") return box;
    if (!anywhere) return null;
  }
  return null;
}

/** The panes' state for the fight on the page, a new fight's as the settings say. */
export function openFight(): void {
  const panes = fightBox(true)?.n as PanesNode | undefined;
  if (panes && ui.fight?.key !== panes.fight) ui.fight = { key: panes.fight, back: panes.back, state: opening(ui.settings, panes) };
}

/** The focus moved (or not): the ids holding it found again. */
export function setFocus(focus: string | null): void {
  ui.focus = focus;
  const top = ui.screens[ui.screens.length - 1];
  const path = new Set<string>();
  let box = focus && top ? (top.index.get(focus) ?? null) : null;
  while (box) {
    path.add(box.n.id);
    box = box.parent;
  }
  ui.path = path;
}

/** A map node's cells written in place, with no redraw: a `cells` op's, and a motion's frames as the canvas paints
 * them, so the node holds what the server holds for it (a canvas drawn again from it, after a resize, shows the last
 * frame, not the cells from before the motion). */
export function keepCells(box: NodeBox, cells: CellPatch[]): void {
  const grid = box.n.cells as unknown[][] | undefined;
  if (!grid) return;
  for (const [x, y, ...cell] of cells) if (grid[y]) grid[y][x] = cell;
}

/** A patch's ops applied to the screens held. */
export function applyOps(ops: Op[]): void {
  for (const op of ops) {
    const screen = ui.screens[op.s ?? 0];
    const box = screen?.index.get(op.id);
    if (!screen || !box) continue;
    if (op.op === "set") {
      const n = { ...box.n, ...op.f };
      for (const k of op.del ?? []) delete n[k];
      box.n = n;
    } else if (op.op === "replace") {
      box.load(op.node, screen.index);
    } else if (op.op === "log") {
      const lines = (box.n.lines as unknown[]) ?? [];
      box.n = { ...box.n, lines: [...lines.slice(op.drop), ...op.add] };
    } else if (op.op === "ground") {
      // stacking-marks: the marks appended (a new list, so the map draws them; the old entries are the same values)
      const ground = (box.n.ground as unknown[]) ?? [];
      box.n = { ...box.n, ground: [...ground, ...op.add] };
    } else if (op.op === "cells") {
      keepCells(box, op.cells);
      box.onCells?.(op.cells);
    } else if (op.op === "floor") {
      // web-map-3d: the 3D view's floor, written in place as the cells are
      const floor = box.n.floor as unknown[][] | undefined;
      if (floor) for (const [x, y, ...cell] of op.cells) if (floor[y]) floor[y][x] = cell;
      box.onFloor?.(op.cells);
    }
  }
}
