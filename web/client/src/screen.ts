// What of the fight screen's panes shows, the browser's own (display-switches-client): the map hidden, shown, over the
// panels (wide) or on the whole screen (big), the log shown, on the whole screen or hidden, the sides, the 3D view. No
// DOM, no Svelte: App.svelte gives press() a key's action (the tree's `switches`) and what is on the page, and does
// what the answer asks: the focus moved, the map looked at, a notice, a setting kept by the server.
//
// The big log lies over the big map: `big` stays while `full` is on, and shows again when it goes.
import { MAP_MIN_ROWS, NARROW, type Role, type Shown, type Size } from "./layout";
import type { Node } from "./protocol";

export interface ScreenState {
  map: "auto" | "hidden" | "shown" | "wide"; // auto: hidden on a small window, till a key says
  big: boolean;
  log: boolean;
  full: boolean; // the log on the whole screen
  sides: boolean;
  view3d: boolean;
}

export type Setting = "map_3d" | "hide_log";
export type Settings = Record<Setting, boolean>;

/** The fight screen's node (kit.Panes). */
export interface PanesNode extends Node {
  roles: Record<string, Role>; // {a child's id: which pane it is}
  switches: Record<string, string>; // {key: action}
  acts: string[];
  home: string[]; // Esc from these goes back to the actions
  names: Record<string, string>; // {id: how a notice calls its pane}
  beside: number; // the columns the narration takes
  strip: number; // the rows of the log under the big map (0: hidden)
  fight: string;
  back: number; // raised when the server gives the panes back
}

/** What is on the page as a key is pressed. */
export interface Page {
  panes: PanesNode;
  size: Size; // the panes' room
  focus: string | null;
  holds: (id: string) => Role | null; // the pane that holds a component (null: none, or it isn't in the tree)
}

/** What a key does: the state after it, and what the page is asked for. */
export interface Move {
  state: ScreenState;
  focus?: string;
  look?: "show" | "turn"; // the map's cursor, destination or actor shown again
  notice?: [text: string, severity: "information" | "warning"];
  setting?: [Setting, boolean];
}

export const ACTIONS = "actions";
export const MAP = "map";
const LOG_IDS = ["log", "strip"];

/** A fight as it opens (`panes`: a replay has no key for the 3D view nor for the log, so both are as they are there). */
export function opening(settings: Settings, panes: PanesNode): ScreenState {
  const actions = Object.values(panes.switches);
  const logged = actions.some((a) => paneOf(a)?.includes("log"));
  return {
    map: actions.includes("map") ? "auto" : "shown",
    big: false,
    log: !(logged && settings.hide_log),
    full: false,
    sides: false,
    view3d: actions.includes("view_3d") && settings.map_3d,
  };
}

/** The panes' part of the layout. */
export function shownOf(s: ScreenState, [cols, rows]: Size): Shown {
  const map = s.map === "auto" ? (cols >= NARROW && rows >= MAP_MIN_ROWS ? "shown" : "hidden") : s.map;
  return { map: s.big ? "big" : map, log: s.full ? "full" : s.log ? "shown" : "hidden" };
}

/** Whether the pane of `role` shows. */
export function visible(role: Role, s: ScreenState, page: Pick<Page, "size" | "panes">): boolean {
  const shown = shownOf(s, page.size);
  if (shown.log === "full") return role === "log";
  if (shown.map === "big") return role === "map" || (role === "strip" && page.panes.strip > 0) || (role === "note" && page.panes.strip > 0);
  if (role === "strip" || role === "note") return false;
  if (role === "log") return shown.log === "shown";
  if (role === "map") return shown.map !== "hidden";
  return role === "bar" || shown.map !== "wide";
}

/** Whether the sides show: by the key, or while the server says a target is being picked. */
export const sidesOn = (picking: unknown, s: ScreenState | null): boolean => picking === true || !!s?.sides;

const paneOf = (action: string) => /^focus_pane\('([^']*)'\)$/.exec(action)?.[1].split("|") ?? null;

/** `focus` when it shows with `s`, else the actions (else the map: the big map, the wide one). */
function kept(s: ScreenState, page: Page, focus: string | null): string | undefined {
  const role = focus === null ? null : page.holds(focus);
  if (!role || visible(role, s, page)) return undefined;
  return visible("turn", s, page) ? ACTIONS : MAP;
}

/** The answer to a key bound to `action` (null: not one of these). */
export function press(s: ScreenState, action: string, page: Page): Move | null {
  if (action === "map") return mapKey(s, page);
  if (action === "expand") return bigKey(s, page);
  if (action === "side_overlay") return { state: { ...s, sides: !s.sides } };
  if (action === "view_3d") {
    const view3d = !s.view3d;
    return { state: { ...s, view3d }, notice: [view3d ? "3D view" : "Tactical view", "information"], setting: ["map_3d", view3d] };
  }
  const ids = paneOf(action);
  if (!ids) return null;
  return ids.includes("log") ? logKey(s, page) : paneKey(s, page, ids);
}

/** m: the map shown and focused; focused, over the panels; there, hidden (the big map too). */
function mapKey(was: ScreenState, page: Page): Move {
  const s = { ...was, full: false };
  if (s.big) return { state: { ...s, big: false, map: "hidden" }, focus: ACTIONS };
  const map = shownOf(s, page.size).map;
  if (map === "hidden") return { state: { ...s, map: "shown" }, focus: MAP };
  if (was.full || page.focus !== MAP) return { state: s, focus: MAP };
  if (map === "shown") return { state: { ...s, map: "wide" }, look: "show" };
  return { state: { ...s, map: "hidden" }, focus: ACTIONS };
}

/** M: the big map in, or back out (from the big log: the big map, whatever it covered). */
function bigKey(s: ScreenState, page: Page): Move {
  if (s.full || !s.big) return { state: { ...s, full: false, big: true }, focus: MAP, look: "turn" };
  const state = { ...s, big: false };
  return { state, focus: kept(state, page, page.focus), look: "show" };
}

/** N: the log (the big map's strip) focused; focused, on the whole screen; there, hidden (over the big map: back to
 * it); hidden, shown again. */
function logKey(s: ScreenState, page: Page): Move {
  if (s.full) {
    const state = { ...s, full: false };
    return s.big ? { state, focus: MAP } : { state: { ...state, log: false }, focus: ACTIONS, notice: ["Log hidden: N shows it", "information"], setting: ["hide_log", true] };
  }
  if (page.focus !== null && LOG_IDS.includes(page.focus)) return { state: { ...s, full: true }, focus: "log" };
  if (!s.log && !s.big) return { state: { ...s, log: true }, focus: "log", notice: ["Log shown", "information"], setting: ["hide_log", false] };
  return paneKey(s, page, LOG_IDS);
}

/** A panel's key: the panes back from the big log, the first of `ids` that shows focused, or a word that none does. */
function paneKey(was: ScreenState, page: Page, ids: string[]): Move {
  const s = { ...was, full: false };
  const role = (id: string) => page.holds(id);
  const id = ids.find((x) => role(x) && visible(role(x)!, s, page));
  if (id) return { state: s, focus: id };
  const back = was.full ? { focus: s.big ? MAP : ACTIONS } : {};
  return { state: s, ...back, notice: [`The ${page.panes.names[ids[0]] ?? ids[0]} pane isn't shown now`, "warning"] };
}

/** Esc: the big log back in its pane, the strip's focus to the big map, a panel's to the actions; null: the server's. */
export function escape(s: ScreenState, page: Page): Move | null {
  if (s.full) return page.focus === null || page.holds(page.focus) ? { state: { ...s, full: false }, focus: s.big ? MAP : ACTIONS } : null;
  if (page.focus === null || !page.panes.home.includes(page.focus)) return null;
  return { state: s, focus: page.focus === "strip" ? MAP : ACTIONS };
}

/** The panes given back before a key that acts is sent. */
export function act(s: ScreenState, page: Page): Move {
  if (!s.full && !s.big) return { state: s };
  const state = { ...s, full: false, big: false };
  return { state, focus: s.full ? ACTIONS : kept(state, page, page.focus), look: s.big ? "show" : undefined };
}

/** The server moved the focus to `id`: a hidden map shows for it, the big log goes for anything but itself. */
export function focused(s: ScreenState, id: string | null, page: Page): ScreenState {
  const role = id === null ? null : page.holds(id);
  if (!role) return s; // the narration beside the panes, a dialog over them
  const out = s.full && role !== "log" ? { ...s, full: false } : s;
  if (role === "map" && !visible("map", out, page)) return { ...out, map: "shown" };
  return out;
}
