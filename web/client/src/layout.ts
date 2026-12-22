// The fight screen's layout (and the replay viewer's): each pane's place for a window and the panes shown. The host
// sends the panes with no size (`layout: "fight"`, kit.Panes); Panes.svelte puts them in a CSS grid of these tracks,
// so what a window has past its whole cells goes where the browser gives it.

const SIDE = { share: 0.32, min: 36, max: 56 }; // the turn panel and the details, left of the map (columns)
const LOG = { share: 0.2, min: 6, max: 14 }; // the log, full width at the bottom (rows)
const TURN_SHARE = 0.6; // the turn panel's part of the column beside the map, the details' the rest ...
const DETAILS_BOX = 2; // ... and their border's rows (two columns each) on top
export const BAR_ROWS = 5; // the fighters' bar at the top, its border included
export const NARROW = 100; // under this many columns ...
export const MAP_MIN_ROWS = 30; // ... or rows the map starts hidden

export type Size = [number, number]; // columns, rows

/** A pane by what it is, whatever its component's id. */
export type Role = "bar" | "turn" | "details" | "map" | "strip" | "note" | "log";

/** What of the panes shows. */
export interface Shown {
  map: "hidden" | "shown" | "wide" | "big";
  log: "shown" | "full" | "hidden";
}

export interface Sizes {
  bar: number;
  log: number;
  main: number; // the rows between the bar and the log
  side: number; // the turn panel's and the details' columns
  map: number; // the map's rows
  stacked: boolean; // the turn panel over the details, not beside them
}

const share = (of: number, by: { share: number; min: number; max: number }) =>
  Math.max(by.min, Math.min(by.max, Math.floor(by.share * of + 0.5)));

/** The sizes in cells for a window of `width` x `height` (the header's and the footer's rows among them). */
export function fightLayout(width: number, height: number, opts: { map: boolean; wide?: boolean; log?: boolean }): Sizes {
  const body = Math.max(1, height - 2);
  const log = opts.log === false ? 0 : share(body, LOG);
  const main = Math.max(1, body - BAR_ROWS - log);
  const side = !opts.map ? width : opts.wide ? 0 : share(width, SIDE);
  return { bar: BAR_ROWS, log, main, side, map: opts.map ? main : 0, stacked: opts.map };
}

export interface Tracks {
  columns: string;
  rows: string;
  areas: string[][]; // the roles, row by row
}

const cols = (n: number) => `calc(${n} * var(--cell))`;
const lines = (n: number) => `calc(${n} * var(--line))`;
const fr = (n: number) => `minmax(0, ${n}fr)`;

/** The grid of a window of `size` with `shown`: its tracks and which pane is where (a role not in it is hidden).
 * `strip`: the big map's log strip's rows (0: none), `note`: its line. */
export function tracks([width, height]: Size, shown: Shown, strip = 0, note = false): Tracks {
  if (shown.log === "full") return { columns: fr(1), rows: fr(1), areas: [["log"]] };
  if (shown.map === "big") {
    const under: Role[] = [...(strip ? (["strip"] as Role[]) : []), ...(strip && note ? (["note"] as Role[]) : [])];
    const heights = { strip: lines(strip), note: lines(1) } as Record<string, string>;
    return { columns: fr(1), rows: [fr(1), ...under.map((r) => heights[r])].join(" "), areas: [["map"], ...under.map((r) => [r])] };
  }
  const log = shown.log === "shown";
  const s = fightLayout(width, height, { map: shown.map !== "hidden", wide: shown.map === "wide", log });
  const bottom = (n: number) => (log ? [Array<Role>(n).fill("log")] : []);
  const end = log ? ` ${lines(s.log)}` : "";
  if (shown.map === "wide") return { columns: fr(1), rows: `${lines(s.bar)} ${fr(1)}${end}`, areas: [["bar"], ["map"], ...bottom(1)] };
  if (shown.map === "hidden")
    return { columns: `calc((100% - ${2 * DETAILS_BOX} * var(--cell)) / 2) ${fr(1)}`, rows: `${lines(s.bar)} ${fr(1)}${end}`, areas: [["bar", "bar"], ["turn", "details"], ...bottom(2)] };
  const turn = `calc((100% - ${s.bar + s.log + DETAILS_BOX} * var(--line)) * ${TURN_SHARE})`;
  return {
    columns: `${cols(s.side)} ${fr(1)}`,
    rows: `${lines(s.bar)} ${turn} ${fr(1)}${end}`,
    areas: [["bar", "bar"], ["turn", "map"], ["details", "map"], ...bottom(2)],
  };
}

/** The room of a pane never shown yet (columns, rows): the one it has once shown, so what measures itself hidden does
 * it for a real size. */
export function roomOf(role: Role, [width, height]: Size): Size {
  const s = fightLayout(width, height, { map: true });
  if (role === "bar") return [width, s.bar];
  if (role === "log") return [width, s.log];
  if (role === "map") return [Math.max(1, width - s.side), s.main];
  if (role === "strip" || role === "note") return [width, role === "strip" ? 6 : 1];
  return [Math.min(s.side, width), Math.max(1, Math.floor(s.main / 2))];
}
