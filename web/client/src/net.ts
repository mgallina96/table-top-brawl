// The socket's send, for the components that talk to the server themselves (a field's edits, the mouse on a map,
// a code editor): App sets it once connected.
let sender: (msg: object) => void = () => {};

export function setSender(fn: (msg: object) => void): void {
  sender = fn;
}

export function send(msg: object): void {
  sender(msg);
}

// what waits for a message's own answer, by its number: the server's timers send frames between the answers, and other
// messages (a hover, a key) have answers too
let numbered = 0;
const waiting = new Map<number, () => void>();

/** Send `msg` with a number; `done` runs once its answer has been applied, however late (or a reconnection's view). */
export function request(msg: object, done: () => void): void {
  numbered += 1;
  waiting.set(numbered, done);
  send({ ...msg, n: numbered });
}

/** App: the answer to message `n` applied; what waited for it runs. */
export function answered(n: number | undefined): void {
  const done = n === undefined ? undefined : waiting.get(n);
  if (n !== undefined) waiting.delete(n);
  done?.();
}

/** App: a new connection's first view applied: what the old one never answered won't be; all that waited runs. */
export function reconnected(): void {
  const all = [...waiting.values()];
  waiting.clear();
  for (const done of all) done();
}

/** The cell's size in CSS pixels (App measures it once the font is in). */
export const metrics = { cw: 9.6, lh: 19.7, ascent: 15, dpr: 1, font: "'Fira Code', monospace", fontSize: 16 };
