// Protocol v0 (web spike): the messages between the replay server (src/fights/web/server.py) and this client.

/** A span's style: colours resolved by the server (`#rrggbb`), the flags bold, italic, underline, strike when on. */
export type Style = { fg: string; bg: string; b?: 1; i?: 1; u?: 1; s?: 1 };
export type Span = [string, Style];
export type Line = Span[];
/** A map cell: its two characters, fg, bg and the flags as a bit mask (1 bold, 2 italic, 4 underline, 8 strike). */
export type Cell = [string, string, string, number];
/** A changed map cell: its column and row in the window, then the cell. */
export type CellPatch = [number, number, string, string, string, number];

/** A pane: where it sits in cells ([x, y, width, height]), its border, title, padding (top, right, bottom, left). */
export interface Pane {
  box: [number, number, number, number];
  spans: Span[];
  border?: string;
  bg?: string;
  title?: string;
  pad?: [number, number, number, number];
  gutter?: number;
  // the map pane: the window's size in cells, where its first cell sits (characters, lines), its cells, the foot line
  frame?: [number, number];
  offset?: [number, number];
  cells?: Cell[][];
  foot?: Span[];
}

export interface ViewMessage {
  type: "view";
  version: number;
  entry: number;
  count: number;
  size: [number, number];
  panes: Record<string, Pane>;
  session?: string;
}

export interface PatchMessage {
  type: "patch";
  entry: number;
  count: number;
  panes: Record<string, Pane>;
  cells: CellPatch[];
}

export interface ErrorMessage {
  type: "error";
  message: string;
}

export type ServerMessage = ViewMessage | PatchMessage | ErrorMessage;

export const BAD_TOKEN = 4401; // the server closes a hello without the LAN token with this code

/** Textual's key name for a browser key, or null for a key the browser keeps (shortcuts, function keys). */
export function keyName(ev: { key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean }): string | null {
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return null;
  const named: Record<string, string> = {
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
    " ": "space",
  };
  if (ev.key in named) return named[ev.key];
  if (ev.key.length === 1) return ev.key; // a printable character: Textual names it by itself
  return null; // Tab, F1 to F12, ...: the browser's own
}
