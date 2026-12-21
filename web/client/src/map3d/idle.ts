// The flat map idle while the 3D view shows (map-3d-motion): its canvas keeps its size and its grid, but draws nothing
// while `paused`; the map draws it whole again when the 3D view goes (Map.svelte). Test hooks on the canvas's
// dataset: `paused` (1 or 0) and `draws` (the paints done).
import { MapCanvas, type CellGrid } from "../grid";
import type { CellPatch } from "../protocol";

export class PausableCanvas extends MapCanvas {
  private on = false;
  draws = 0;

  constructor(private el: HTMLCanvasElement) {
    super(el);
  }

  get paused(): boolean {
    return this.on;
  }

  set paused(on: boolean) {
    this.on = on;
    if (this.el.dataset) this.el.dataset.paused = on ? "1" : "0";
  }

  drawAll(grid: CellGrid): void {
    if (this.on) return;
    this.drew();
    super.drawAll(grid);
  }

  drawCells(grid: CellGrid, changed: CellPatch[]): void {
    if (this.on) return;
    this.drew();
    super.drawCells(grid, changed);
  }

  private drew(): void {
    this.draws++;
    if (this.el.dataset) this.el.dataset.draws = String(this.draws);
  }
}
