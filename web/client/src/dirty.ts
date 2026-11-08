// What a map change touches, as boxes of cells (the node's own): the map paints those cells again instead of the
// whole map (a whole repaint took 20 ms on a big map, once or twice a turn: the paths, the figures and the lying
// fighters change with every motion). A box is [first column, first row, last column, last row].
import type { Box } from "./ground";

/** The paths' kind and cells (Map's `paths`). */
export interface PathLike {
  kind: string;
  cells: [number, number][];
}

/** A path's box: its cells' bounds, grown by a cell (the outline, the ring, the chevrons). */
export function pathBox(p: PathLike): Box | null {
  if (!p.cells.length) return null;
  const xs = p.cells.map((c) => c[0]);
  const ys = p.cells.map((c) => c[1]);
  return [Math.min(...xs) - 1, Math.min(...ys) - 1, Math.max(...xs) + 1, Math.max(...ys) + 1];
}

/** A figure's box: its footprint grown by a cell (the rim). `f`: [col, row, size, ...]. */
export function figureBox(f: readonly unknown[]): Box {
  const [col, row, size] = f as [number, number, number];
  return [col - 1, row - 1, col + size, row + size];
}

/** The entries of `a` and `b` (by their JSON) that are in only one of them. */
export function differing<T>(a: readonly T[], b: readonly T[]): T[] {
  const key = (x: T) => JSON.stringify(x);
  const inA = new Set(a.map(key));
  const inB = new Set(b.map(key));
  return [...a.filter((x) => !inB.has(key(x))), ...b.filter((x) => !inA.has(key(x)))];
}

/** The boxes of what differs between two lists, each entry's box by `box` (null: none). */
export function changedBoxes<T>(before: readonly T[], after: readonly T[], box: (x: T) => Box | null): Box[] {
  return differing(before, after)
    .map(box)
    .filter((b): b is Box => b !== null);
}

/** The cells of `boxes` inside `cols` x `rows`, each once, as [col, row]. */
export function boxCells(boxes: Box[], cols: number, rows: number): [number, number][] {
  const seen = new Set<number>();
  const out: [number, number][] = [];
  for (const [c0, r0, c1, r1] of boxes)
    for (let r = Math.max(0, r0); r <= Math.min(rows - 1, r1); r++)
      for (let c = Math.max(0, c0); c <= Math.min(cols - 1, c1); c++) {
        const k = r * cols + c;
        if (seen.has(k)) continue;
        seen.add(k);
        out.push([c, r]);
      }
  return out;
}
