// The socket's send, for the components that talk to the server themselves (a field's edits, the mouse on a map,
// a code editor): App sets it once connected.
let sender: (msg: object) => void = () => {};

export function setSender(fn: (msg: object) => void): void {
  sender = fn;
}

export function send(msg: object): void {
  flushCursor();
  sender(msg);
}

/** A map's cursor: the cell it is on, and the level the map shows when that changed (`look`: nothing else did). */
export interface CursorMessage {
  type: "map";
  action: "cursor";
  id: string;
  x?: number;
  y?: number;
  level?: number;
  look?: 1;
}

// a map's cursor: the last cell of a display frame, always sent before anything else (Enter picks what the user saw)
let cursor: CursorMessage | null = null;

/** Tell the server where a map's cursor is: on the next display frame, or before the next message. */
export function sendCursor(msg: CursorMessage): void {
  if (cursor && cursor.id !== msg.id) flushCursor();
  if (!cursor) requestAnimationFrame(flushCursor);
  const { level, look } = cursor ?? { level: undefined, look: 1 };
  cursor = { ...msg };
  if (msg.level === undefined && level !== undefined) cursor.level = level; // a step on the level just shown
  if (!look) delete cursor.look; // a step in it is a step
}

/** The cursor waiting to be told, told now. */
export function flushCursor(): void {
  const msg = cursor;
  cursor = null;
  if (msg) sender(msg);
}

/** The cell's size in CSS pixels (App measures it once the font is in). */
export const metrics = { cw: 9.6, lh: 19.7, ascent: 15, dpr: 1, font: "'Fira Code', monospace", fontSize: 16 };
