// The maps on screen by id: what a `play` message reaches (a Map component registers itself).
import type { FireEffect } from "./fire";
import type { CutReason } from "./player";
import type { CellPatch, PlayFrame } from "./protocol";

export interface MapHandle {
  // `motion`: the map's motion number, sent back in `played`; `speed`: the motion speed the frames were made at
  play: (frames: PlayFrame[], after: CellPatch[], effects?: FireEffect[], motion?: number, speed?: number) => void;
  // end a playing motion now (steady-motion: only this client's key or press, or a new view), and a transition
  // between its views (map-3d-tactical-transition) unless `key` is its view key (the host's answer turns it back)
  settle: (reason: CutReason, key?: string) => void;
  // a view key's action (the node's `view_keys`, `free_keys`), done by the map's view; false: not one of its
  act: (action: string) => boolean;
}

export const maps = new Map<string, MapHandle>();

/** Every map's motion ended now for `reason` (a key or a press this client sends, a new view); `key`: the key's
 * name, for reason `key` (a map's view key doesn't end its transition). */
export function settleMaps(reason: CutReason, key?: string): void {
  for (const m of maps.values()) m.settle(reason, key);
}
