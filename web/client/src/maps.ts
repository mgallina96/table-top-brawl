// The maps on screen by id: what a `play` message reaches (a Map component registers itself).
import type { FireEffect } from "./fire";
import type { CutReason } from "./player";
import type { CellPatch, PlayFrame, PlayMessage } from "./protocol";

export interface MapHandle {
  // `motion`: the map's motion number, sent back in `played`; `speed`: the motion speed the frames were made at;
  // `more`: what the camera keeps in view, and the bodies the turn threw (follow.ts)
  play: (frames: PlayFrame[], after: CellPatch[], effects?: FireEffect[], motion?: number, speed?: number, more?: Pick<PlayMessage, "focus" | "rest">) => void;
  // end a playing motion now (steady-motion: only this client's key or press, or a new view), and a transition
  // between its views (map-3d-tactical-transition)
  settle: (reason: CutReason) => void;
  // a view key's action (the node's `view_keys`, `free_keys`), done by the map's view; false: not one of its
  act: (action: string) => boolean;
  // the page gives the map the focus, or takes it (the cursor placed before the server says where, or dropped)
  focus: () => void;
  blur: () => void;
  // the cursor, the destination or the actor shown again, as the panes switch (screen.ts)
  look: (kind: "show" | "turn") => void;
  // whether the 3D view draws the map now (the grab mode works there alone)
  in3d: () => boolean;
  // whether a body is in the hand (map-3d-drag); and it turned over, but not by a key held down (`again`): once a press
  holding: () => boolean;
  turnOver: (again: boolean) => void;
}

/** What the page does for a component: App.svelte sets it. */
export const page = {
  /** The focus moved to component `id` at once, when it is one of the fight screen's panes'. */
  focus: (_id: string): void => {},
  /** A notice in the toast rack. */
  note: (_text: string, _severity: "information" | "warning"): void => {},
};

export const maps = new Map<string, MapHandle>();

/** Every map's motion ended now for `reason` (a key or a press this client sends, a new view). */
export function settleMaps(reason: CutReason): void {
  for (const m of maps.values()) m.settle(reason);
}
