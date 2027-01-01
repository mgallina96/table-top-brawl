// Protocol v2: the messages between the web host (src/fights/web/server.py, host.py, tree.py) and this client.
//
// The server sends a screen as its presenter's component tree (a `view`: the top screen, and the screens beneath
// while it is a dialog) and after each event a `patch` of ops on nodes found by their key: `set` (a node's changed
// fields), `replace` (a subtree whole), `log` (a log's lines dropped from the front, the lines added), `cells` (a
// map's changed cells). Besides: `play` (a map's motion, its frames as the cells each changes), `copy` (a text for
// the clipboard), `scroll` (a component scrolled into view, or a focused log scrolled by a key), `exit`, `error`.
// The client sends keys (Textual's names), typed text with no field focused, clicks by component, a field's edits
// with their version, the map cell under the mouse and the cursor's, the sizes it measured, the window's size,
// and a code editor's edits and focus. What the page switches by itself it tells: its focus (`focus`, with a number
// every answer carries back as `n`: the last taken, so an answer made before the page's latest move doesn't undo it)
// and the two switches kept between fights (`setting`, on the same count).

import type { Look, Wounds } from "./faces";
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

/** A fighter of a FighterBar (kit.FighterCard); what is at its default isn't sent. */
export interface FighterCard {
  id: string;
  label: string;
  name: string;
  color: string;
  hp: number;
  max_hp: number;
  hp_color: string;
  stamina: number;
  max_stamina: number;
  mark?: "actor" | "target";
  state?: "dead" | "down";
  auto?: boolean;
  icons?: [string, number][];
  details?: [string, string][]; // an icon ("": none) and its words, a line of the tooltip each
  background?: string;
  face?: string; // the name of their face in the bar's `faces` (fighter-faces)
  wounds?: Wounds; // what it shows, {look: share of the max HP}
  look?: Look; // how their face looks; absent: calm
  flinch?: string; // ... and for a moment, once, with the turn that hurt them ("wince:12")
  blood?: string; // their blood's material and colour, when not plain ("oil:#1a4fd0")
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
  n?: number; // the page's last numbered message the server had taken
  settings?: { map_3d: boolean; hide_log: boolean };
  session?: string;
}

export type Op =
  | { op: "set"; s: number; id: string; f: Record<string, unknown>; del?: string[] }
  | { op: "replace"; s: number; id: string; node: Node }
  | { op: "log"; s: number; id: string; drop: number; add: Line[] }
  | { op: "ground"; s: number; id: string; add: unknown[][] } // a map's marks appended (stacking-marks)
  | { op: "cells"; s: number; id: string; cells: CellPatch[] }
  | { op: "floor"; s: number; id: string; cells: CellPatch[] }; // a map's 3D floor's cells (web-map-3d)

export interface PatchMessage {
  type: "patch";
  ops: Op[];
  focus?: string | null;
  toasts?: ToastData[];
  n?: number;
}

/** What a frame changes on one level of a map: its cells, the strike and the flashes for the 3D view. */
export interface LevelFrame {
  cells: CellPatch[];
  [field: string]: unknown;
}

/** One frame of a motion: the cells it changes from the frame before, and how long it shows. */
export interface PlayFrame {
  ms: number;
  cells: CellPatch[];
  levels?: Record<string, LevelFrame>; // a map with levels: each one's, by its node's id (`cells` is empty then)
  ops?: Op[]; // other components changed with this frame (the roster's flash with the map's), painted with it
}

export interface PlayMessage {
  type: "play";
  id: string;
  motion?: number; // the map's motion number: the client sends it back in `played` once the frames have played
  speed?: number; // the motion speed the frames were made at (absent: 1): the effects' own durations scale with it
  frames: PlayFrame[];
  after: CellPatch[];
  focus?: ([number, number, number, number] | null)[]; // follow-camera: each frame's box to keep in view, in a level's cells
  rest?: Op[]; // map-3d-ragdoll: what lays the bodies this turn threw, for the last frame in 3D (else the next patch's)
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

/** A view key that reached the server (pressed before the page knew the map had the focus): the map's view answers it. */
export interface MapKeyMessage {
  type: "map_key";
  id: string;
  key: string;
}

/** Keys to press as if typed here, once the answer after it is in (the keys screen's Enter): a page's own switch does
 *  what it does from the keyboard. */
export interface PressMessage {
  type: "press";
  keys: string[];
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
  | MapKeyMessage
  | PressMessage
  | ExitMessage
  | ErrorMessage;

/** A map's motion played to its end on the client (the last frame's ms ran out): the server ends it then. */
export interface PlayedMessage {
  type: "played";
  id: string;
  motion: number;
}

export const LAYERS = 1; // the hello's `layers`: this client draws the ground marks and the fog itself
export const BAD_TOKEN = 4401; // the server closes a hello without the LAN token with this code
