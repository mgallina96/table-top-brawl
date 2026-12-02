// The maps on screen by id: what a `play` message reaches (a Map component registers itself).
import type { FireEffect } from "./fire";
import type { CutReason } from "./player";
import type { CellPatch, PlayFrame } from "./protocol";

export interface MapHandle {
  // `motion`: the map's motion number, sent back in `played`; `speed`: the motion speed the frames were made at
  play: (frames: PlayFrame[], after: CellPatch[], effects?: FireEffect[], motion?: number, speed?: number) => void;
  // end a playing motion now (steady-motion: only this client's key or press, or a new view)
  settle: (reason: CutReason) => void;
}

export const maps = new Map<string, MapHandle>();

/** Every map's motion ended now for `reason` (a key or a press this client sends, a new view). */
export function settleMaps(reason: CutReason): void {
  for (const m of maps.values()) m.settle(reason);
}
