// Protocol v2: the messages between the web host (src/fights/web/server.py, host.py, tree.py) and this client.
//
// The server sends a screen as its presenter's component tree (a `view`: the top screen, and the screens beneath
// while it is a dialog) and after each event a `patch` of ops on nodes found by their key: `set` (a node's changed
// fields), `replace` (a subtree whole), `log` (a log's lines dropped from the front, the lines added), `cells` (a
// map's changed cells). Besides: `play` (a map's motion, its frames as the cells each changes), `copy` (a text for
// the clipboard), `scroll` (a component scrolled into view, or a focused log scrolled by a key), `exit`, `error`.
// The client sends keys (Textual's names), typed text with no field focused, clicks by component, a field's edits
// with their version, the mouse on a map as its place on the map's text, the sizes it measured, the window's size,
// and a code editor's edits and focus.

import type { FireEffect } from "./fire";

/** A span's own style: the colours it sets (`#rrggbb`) and its flags (bold, italic, underline, strike, dim,
 * reverse); what it doesn't set is the element's. */
export type SpanStyle = { fg?: string; bg?: string; b?: 1; i?: 1; u?: 1; s?: 1; d?: 1; r?: 1 };
export type Span = [string, SpanStyle];
export type Line = Span[];
/** A map cell: its characters, fg, bg and the flags as a bit mask (1 bold, 2 italic, 4 underline, 8 strike, 16
 * FLOOR: the glyph is bare floor texture, painted under the ground marks; 512 WATER, 1024 LAVA: bare liquid, drawn
 * as its loop). */
export type Cell = [string, string, string, number];
/** A changed map cell: its column and row in the map, then the cell. */
export type CellPatch = [number, number, string, string, string, number];

/** An option of a list: its id, its label's lines, disabled, its tooltip, its label's flags (`el`: ellipsis). */
export type OptionData = [string, Line[], 0 | 1, string | null, { nw?: 1; el?: 1 }];
/** A tree node: its id, its label's lines, its children, open, whether it can open. */
export type TreeNodeData = [string, Line[], TreeNodeData[], 0 | 1, 0 | 1];

/** A node of the tree: its kind (`k`, the kit class's name), its key, what every component has, its kind's own
 * fields, its children (`c`). */
export interface Node {
  k: string;
  id: string;
  style?: Record<string, string>;
  cls?: string;
  parts?: Record<string, Record<string, string>>;
  fs?: Record<string, string>;
  tip?: string;
  rs?: 1;
  f?: 1;
  c?: Node[];
  [field: string]: unknown;
}

export interface Screen {
  modal: 0 | 1;
  root: Node;
}

/** A toast: its number, severity and text. */
export type ToastData = [number, string, Line[]];

export interface ViewMessage {
  type: "view";
  version: string;
  size: [number, number];
  screens: Screen[];
  focus: string | null;
  toasts: ToastData[];
  session?: string;
}

export type Op =
  | { op: "set"; s: number; id: string; f: Record<string, unknown>; del?: string[] }
  | { op: "replace"; s: number; id: string; node: Node }
  | { op: "log"; s: number; id: string; drop: number; add: Line[] }
  | { op: "cells"; s: number; id: string; cells: CellPatch[] };

export interface PatchMessage {
  type: "patch";
  ops: Op[];
  focus?: string | null;
  toasts?: ToastData[];
}

/** One frame of a motion: the cells it changes from the frame before, and how long it shows. */
export interface PlayFrame {
  ms: number;
  cells: CellPatch[];
  ops?: Op[]; // other components changed with this frame (the roster's flash with the map's), painted with it
}

export interface PlayMessage {
  type: "play";
  id: string;
  frames: PlayFrame[];
  after: CellPatch[];
  effects?: FireEffect[]; // web-fire-areas: a layers client's flames, each at its ms from the first frame's paint
}

export interface ExitMessage {
  type: "exit";
  value: string | null;
  session?: string;
}

export interface ErrorMessage {
  type: "error";
  message: string;
}

/** A text for the browser's clipboard (a presenter copied it: `s`, ctrl+c on the log's selection). */
export interface CopyMessage {
  type: "copy";
  text: string;
}

/** A component scrolled into view (`top`: at its pane's top; `lines`: only its lines [first, count]), or a focused
 *  log scrolled by a key. */
export interface ScrollMessage {
  type: "scroll";
  id: string;
  top?: 0 | 1;
  key?: string;
  lines?: [number, number];
}

export type ServerMessage =
  | ViewMessage
  | PatchMessage
  | PlayMessage
  | CopyMessage
  | ScrollMessage
  | ExitMessage
  | ErrorMessage;

/** A detail-view `Map` node's ground layers, for a client whose hello said `layers` (web-ground-layers): the marks
 * (ground.ts's GroundMark, the newest last, each with its `fresh`), the raised cells, the living fighters' cells with
 * their keys, the lying fighters' label cells with their keys and sides (lying.ts, web-lying-labels), all in the node's
 * own cells, the fog and the tileset's look of the marks (with the paths' colours), and the move previews as `paths`
 * (paths.ts, web-path-lines), the fighters drawn as their icon as `figures` with the icons' shapes (icons.ts,
 * creature-icons). The node's cells then hold neither the marks, the fog, the paths' marks nor those fighters. */
export interface MapLayers {
  ground?: [number, number, string, number, number, number, number, number, number, string?][]; // ..., fresh (1/0), blood
  raised?: [number, number][];
  living?: [number, number, string?][]; // col, row, the fighter's key
  lying?: [number, number, string, number][]; // col, row, the fighter's key, side (1 right, -1 left)
  fog?: { density: number; color: string } | null;
  mark_style?: { opacity: number; blood: string; scorch: string; paths?: { move: string; then: string; line: string } };
  liquid?: { water?: [number, number][]; lava?: [number, number][] }; // the cells whose tile is liquid (liquid-surfaces)
  flames?: [number, number][]; // the cells whose tile burns (standing-flames)
  paths?: { kind: "move" | "then" | "line"; cells: [number, number][] }[]; // each from its start cell, sent whole
  figures?: [number, number, number, string, string, string][]; // col, row, size, key, icon, colour (creature-icons)
  icons?: Record<string, [string, string, Record<string, number | string>][]>; // the icons' shapes: class, tag, attrs
}

export const PROTOCOL = "2.0";
export const LAYERS = 1; // the hello's `layers`: this client draws the ground marks and the fog itself
export const BAD_TOKEN = 4401; // the server closes a hello without the LAN token with this code
