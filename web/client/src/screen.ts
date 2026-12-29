// What of the fight screen's panes shows, the browser's own (display-switches-client, keyboard): the one that has all
// the room (`full`), the ones hidden, the sides, the 3D view. No DOM, no Svelte: App.svelte gives press() a key's action
// (the tree's `switches`) and what is on the page, and does what the answer asks: the focus moved, the map looked at, a
// notice, a setting kept by the server.
//
// A panel's key only ever goes to the panel; what changes it (z, q, and v on the map) acts on the focused one.
import { MAP_MIN_ROWS, NARROW, type Role, type Shown, type Size } from "./layout";
import type { Node } from "./protocol";

export interface ScreenState {
  full: Role | null; // the pane with all the room between the header and the footer
  map: "auto" | "hidden" | "shown"; // auto: hidden on a small window, till a key says
  hidden: Role[]; // of the others: "bar", "details", "log"
  sides: boolean;
  view3d: boolean;
  grab: boolean; // the grab mode (map-3d-drag): the mouse drags the bodies of the 3D view
}

export type Setting = "map_3d" | "hide_log";
export type Settings = Record<Setting, boolean>;

/** The fight screen's node (kit.Panes). */
export interface PanesNode extends Node {
  roles: Record<string, Role>; // {a child's id: which pane it is}
  switches: Record<string, string>; // {key: action}
  acts: string[];
  opens: string[]; // what opens a dialog of the server's: the keys after it wait for the answer
  home: string[]; // Esc from these goes back to the actions
  names: Partial<Record<Role, string>>; // {role: how a notice calls its panel}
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
  in3d: boolean; // the 3D view draws the map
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
export const VIEW_3D = "view_3d"; // the action of `v` among the focused map's view keys

/** A fight as it opens (`panes`: a replay hides nothing and has no 3D view, so both are as they are there). */
export function opening(settings: Settings, panes: PanesNode): ScreenState {
  const fight = Object.values(panes.switches).includes("maximise");
  return {
    full: null,
    map: fight ? "auto" : "shown",
    hidden: fight && settings.hide_log ? ["log"] : [],
    sides: false,
    view3d: fight && settings.map_3d,
    grab: false,
  };
}

/** The panes' part of the layout. */
export function shownOf(s: ScreenState, [cols, rows]: Size): Shown {
  const map = s.map === "auto" ? cols >= NARROW && rows >= MAP_MIN_ROWS : s.map === "shown";
  return { full: s.full, hidden: map ? s.hidden : [...s.hidden, "map"] };
}

/** Whether the pane of `role` shows. */
export function visible(role: Role, s: ScreenState, page: Pick<Page, "size" | "panes">): boolean {
  if (role === "strip" || role === "note") return s.full === "map" && page.panes.strip > 0;
  if (s.full) return role === s.full;
  return !shownOf(s, page.size).hidden.includes(role);
}

/** Whether the sides show: by the key, or while the server says a target is being picked. */
export const sidesOn = (picking: unknown, s: ScreenState | null): boolean => picking === true || !!s?.sides;

const paneOf = (action: string): string | null => /^focus_pane\('([^']*)'\)$/.exec(action)?.[1] ?? null;

const roleNow = (page: Page): Role | null => (page.focus === null ? null : page.holds(page.focus));

/** `s` with the pane of `role` shown again, or hidden. */
function put(s: ScreenState, role: Role, shown: boolean): ScreenState {
  if (role === "map") return { ...s, map: shown ? "shown" : "hidden" };
  const others = s.hidden.filter((r) => r !== role);
  return { ...s, hidden: shown ? others : [...others, role] };
}

/** The answer to a key bound to `action` (null: not one of these, or not the page's now: z and q in the story). */
export function press(s: ScreenState, action: string, page: Page): Move | null {
  if (action === "side_overlay") return visible("map", s, page) ? { state: { ...s, sides: !s.sides } } : { state: s };
  if (action === VIEW_3D) {
    const view3d = !s.view3d;
    return { state: { ...s, view3d, grab: false }, notice: [view3d ? "3D view" : "Tactical view", "information"], setting: ["map_3d", view3d] };
  }
  if (action === "grab") return grab(s, page);
  if (action === "maximise") return maximise(s, page);
  if (action === "hide_panel") return hide(s, page);
  const id = paneOf(action);
  return id === null ? null : goTo(s, page, id);
}

/** Whether `key` turns over the body in the hand (map-3d-drag): f, the Fighters panel's when there is none (`held`). */
export const turnsOver = (s: ScreenState, key: string, held: boolean): boolean => key === "f" && s.grab && held;

/** g: the grab mode on, where the 3D view draws the map, or off. */
function grab(s: ScreenState, page: Page): Move {
  if (s.grab) return { state: { ...s, grab: false } };
  if (!page.in3d) return { state: s, notice: ["Grab works in the 3D view", "warning"] };
  return { state: { ...s, grab: true }, notice: ["Grab: drag a body, Shift lifts it", "information"] };
}

/** `s` with no grab mode where its map is hidden (another panel with all the room leaves it on). */
export function settled(s: ScreenState, page: Pick<Page, "size">): ScreenState {
  return s.grab && shownOf(s, page.size).hidden.includes("map") ? { ...s, grab: false } : s;
}

/** A panel's key: it shows, another one's room given back, and has the focus. There already: nothing. */
function goTo(s: ScreenState, page: Page, id: string): Move {
  const role = page.holds(id);
  if (!role) return { state: s };
  const roomy = s.full === null || s.full === role ? s : { ...s, full: null };
  const look = s.full === "map" && role !== "map" ? "show" : undefined;
  if (visible(role, roomy, page)) return { state: roomy, focus: id, look };
  return { state: put(roomy, role, true), focus: id, look, setting: role === "log" ? ["hide_log", false] : undefined };
}

/** z: the focused panel has all the room, or gives it back; the focus stays. */
function maximise(s: ScreenState, page: Page): Move | null {
  const role = roleNow(page);
  if (!role) return null;
  const full = s.full === role ? null : role;
  return { state: { ...s, full }, look: role === "map" ? (full ? "turn" : "show") : undefined };
}

/** q: the focused panel hidden, the actions focused; they stay. */
function hide(s: ScreenState, page: Page): Move | null {
  const role = roleNow(page);
  if (!role) return null;
  if (role === "turn") return { state: s };
  const key = Object.entries(page.panes.switches).find(([, a]) => page.holds(paneOf(a) ?? "") === role)?.[0];
  const name = page.panes.names[role] ?? role;
  return {
    state: put({ ...s, full: null }, role, false),
    focus: ACTIONS,
    notice: [`${name[0].toUpperCase()}${name.slice(1)} hidden: ${key} shows it`, "information"],
    setting: role === "log" ? ["hide_log", true] : undefined,
  };
}

/** Esc: the grab mode off, before all else; a maximised panel's room given back, a panel's focus to the actions; null: the server's (the map's Esc). */
export function escape(s: ScreenState, page: Page): Move | null {
  if (s.grab) return { state: { ...s, grab: false } };
  if (s.full && s.full !== "map") return page.focus === null || page.holds(page.focus) ? { state: { ...s, full: null }, focus: ACTIONS } : null;
  return page.focus !== null && page.panes.home.includes(page.focus) ? { state: s, focus: ACTIONS } : null;
}

/** The panes given back before a key that acts is sent: the focus stays on a map or a choice, else on the actions. */
export function act(s: ScreenState, page: Page): Move {
  if (!s.full) return { state: s };
  const state = { ...s, full: null };
  const role = roleNow(page);
  const stays = role === "turn" || (role === "map" && visible("map", state, page));
  return { state, focus: stays || !role ? undefined : ACTIONS, look: s.full === "map" ? "show" : undefined };
}

/** The server moved the focus to `id`: its pane shows, and another's room is given back. */
export function focused(s: ScreenState, id: string | null, page: Page): ScreenState {
  const role = id === null ? null : page.holds(id);
  if (!role) return s; // the narration beside the panes, a dialog over them
  const out = s.full && role !== s.full ? { ...s, full: null } : s;
  return visible(role, out, page) ? out : put(out, role, true);
}
