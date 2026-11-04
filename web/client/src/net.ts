// The socket's send, for the components that talk to the server themselves (a field's edits, the mouse on a map,
// a code editor): App sets it once connected.
let sender: (msg: object) => void = () => {};

export function setSender(fn: (msg: object) => void): void {
  sender = fn;
}

export function send(msg: object): void {
  sender(msg);
}

/** The cell's size in CSS pixels (App measures it once the font is in). */
export const metrics = { cw: 9.6, lh: 19.7, ascent: 15, dpr: 1, font: "'Fira Code', monospace", fontSize: 16 };
