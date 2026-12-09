// The socket's send, for the components that talk to the server themselves (a field's edits, the mouse on a map,
// a code editor): App sets it once connected.
let sender: (msg: object) => void = () => {};

export function setSender(fn: (msg: object) => void): void {
  sender = fn;
}

export function send(msg: object): void {
  sender(msg);
}

// what waits for the server's next answer (a patch, a view, an error): the server answers every message in order
let waiting: (() => void)[] = [];

/** Run `fn` once the server's next answer has been applied (a pan held back until the last one's frame is in). */
export function afterAnswer(fn: () => void): void {
  waiting.push(fn);
}

/** App: an answer applied; what waited for it runs. */
export function answered(): void {
  const now = waiting;
  waiting = [];
  for (const fn of now) fn();
}

/** The cell's size in CSS pixels (App measures it once the font is in). */
export const metrics = { cw: 9.6, lh: 19.7, ascent: 15, dpr: 1, font: "'Fira Code', monospace", fontSize: 16 };
