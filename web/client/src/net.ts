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

// a map's cursor: the last cell of a display frame, always sent before anything else (Enter picks what the user saw)
let cursor: object | null = null;

/** Tell the server where a map's cursor is: on the next display frame, or before the next message. */
export function sendCursor(msg: object): void {
  if (!cursor) requestAnimationFrame(flushCursor);
  cursor = msg;
}

/** The cursor waiting to be told, told now. */
export function flushCursor(): void {
  const msg = cursor;
  cursor = null;
  if (msg) sender(msg);
}

/** The cell's size in CSS pixels (App measures it once the font is in). */
export const metrics = { cw: 9.6, lh: 19.7, ascent: 15, dpr: 1, font: "'Fira Code', monospace", fontSize: 16 };
