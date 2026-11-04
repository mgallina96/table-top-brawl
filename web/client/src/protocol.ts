// Protocol v1.4 (1.2 adds `copy`: a text for the clipboard; 1.3 a code region: `code`, `edit`, `focus`; 1.4 its `wrap`): the messages between the web host (src/fights/web/server.py, host.py) and this client.
//
// The server draws every cell; the client paints regions: a region is a rectangle in cells with its lines of spans,
// and a map region also carries its cells for the canvas. A `view` holds every region of a screen; a `patch` the rows
// that changed, the regions new or moved, those gone, and the map cells that changed. The client sends keys (Textual's
// key names), typed text, mouse events as cells (with shift, ctrl and alt), and its size. 1.1 adds `play`: a map's
// motion, its frames as the cells each changes and their milliseconds, then the cells after the last.

/** A span's style: colours resolved by the server (`#rrggbb`), the flags bold, italic, underline, strike when on. */
export type Style = { fg: string; bg: string; b?: 1; i?: 1; u?: 1; s?: 1 };
export type Span = [string, Style];
export type Line = Span[];
/** A map cell: its two characters, fg, bg and the flags as a bit mask (1 bold, 2 italic, 4 underline, 8 strike). */
export type Cell = [string, string, string, number];
/** A changed map cell: its column and row in the map, then the cell. */
export type CellPatch = [number, number, string, string, string, number];

/** A map in a region: where its frame starts in the region, the first cell's offset in it, the frame, the cells;
 * `width`: a cell's characters (2, or 1 in the overview); `motion`: the motion playing (a `play` carries it). */
export interface MapData {
  at: [number, number];
  offset: [number, number];
  frame: [number, number];
  cells: Cell[][];
  width?: number;
  motion?: number;
}

/** One frame of a motion: the cells it changes from the frame before, and how long it shows. */
export interface PlayFrame {
  ms: number;
  cells: CellPatch[];
}

export interface PlayMessage {
  type: "play";
  region: string;
  frames: PlayFrame[];
  after: CellPatch[];
}

/** 1.3: a code region's editor: where its text starts in the region and its size in cells, the text and its
 * version, whether it has the focus, the keys it sends on (`keep`), its colours (text, background, cursor line);
 * 1.4: `wrap`, the width in cells its lines wrap at (Textual's soft-wrapped TextArea's), when they wrap. */
export interface CodeData {
  id: string;
  at: [number, number];
  size: [number, number];
  text: string;
  version: number;
  focus: 0 | 1;
  keep: string[];
  fg: string;
  bg: string;
  line: string;
  wrap?: number;
}

/** A region: its id, its place in cells ([x, y, width, height]), its lines; `exact`: glyphs on the cell grid. */
export interface Region {
  id: string;
  box: [number, number, number, number];
  lines: Line[];
  exact?: 1;
  map?: MapData;
  code?: CodeData;
}

export interface ViewMessage {
  type: "view";
  version: string;
  size: [number, number];
  regions: Region[];
  session?: string;
}

export interface PatchMessage {
  type: "patch";
  rows: [string, number, Line][];
  regions: Region[];
  remove: string[];
  cells: Record<string, CellPatch[]>;
  code?: Record<string, CodeData>;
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

/** 1.2: a text for the browser's clipboard (a presenter copied it: `s`, ctrl+c on the log's selection). */
export interface CopyMessage {
  type: "copy";
  text: string;
}

export type ServerMessage = ViewMessage | PatchMessage | PlayMessage | CopyMessage | ExitMessage | ErrorMessage;

export const BAD_TOKEN = 4401; // the server closes a hello without the LAN token with this code
