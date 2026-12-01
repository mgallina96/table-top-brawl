// The maps on screen by id: what a `play` message reaches (a Map component registers itself).
import type { FireEffect } from "./fire";
import type { CellPatch, PlayFrame } from "./protocol";

export interface MapHandle {
  // `motion`: the map's motion number, sent back in `played`; `speed`: the motion speed the frames were made at
  play: (frames: PlayFrame[], after: CellPatch[], effects?: FireEffect[], motion?: number, speed?: number) => void;
  settle: () => void;
}

export const maps = new Map<string, MapHandle>();
