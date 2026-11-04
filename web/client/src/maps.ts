// The maps on screen by id: what a `play` message reaches (a Map component registers itself).
import type { CellPatch, PlayFrame } from "./protocol";

export interface MapHandle {
  play: (frames: PlayFrame[], after: CellPatch[]) => void;
  settle: () => void;
}

export const maps = new Map<string, MapHandle>();
