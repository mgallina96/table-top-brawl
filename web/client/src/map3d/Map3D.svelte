<script lang="ts">
  // The 3D view of a map (web-map-3d), laid over the flat map's canvases by Map.svelte while the node's `view3d` is
  // on and the detail view shows. Its scene (scene.ts) takes the node's fields whole and its patches (cells(),
  // floor(), which Map.svelte calls); the mouse finds the cell under the pointer (a card's ink, a standing cell, the
  // floor) and hands it on as the flat map's place on the map's text (pick.ts). A motion plays in it (map-3d-motion):
  // play() with the frames (the cards' moves), effects() with the motion's effects, on the player's clocks
  // (`clock`, `motionTime`). Where no WebGL2 renderer can be made (`?gpu=0`, none, a software renderer, a lost
  // context) the flat map shows, under the label "3D needs WebGL2"; `drawing` says whether the scene draws.
  import { untrack } from "svelte";
  import { gpuOff } from "../gpu";
  import { metrics } from "../net";
  import type { FireEffect } from "../fire";
  import type { CellPatch, PlayFrame } from "../protocol";
  import { Scene3D, makeRenderer, type SceneData } from "./scene";

  let {
    data,
    hidden = false,
    drawing = $bindable(false),
    clock = (now: number) => now,
    motionTime = () => null,
    onCell,
    onLeave,
    onPan,
    onFailed = () => {},
  }: {
    data: SceneData | null;
    hidden?: boolean;
    drawing?: boolean;
    clock?: (now: number) => number;
    motionTime?: (now: number) => number | null;
    onCell: (action: string, ev: MouseEvent, cell: [number, number]) => void;
    onLeave: () => void;
    onPan: (ev: MouseEvent) => void;
    onFailed?: () => void; // no renderer: the host is told, and draws the flat map as it always did
  } = $props();

  let canvasEl: HTMLCanvasElement | undefined = $state();
  let labelsEl: HTMLDivElement | undefined = $state(); // the name tags and the callouts, as the page's text
  let shown = $state<[number, number] | null>(null); // the canvas's CSS size: whole device pixels (scene.resize())
  let scene: Scene3D | null = null;
  let failed = $state(false);

  /** How many CSS pixels a cell spans across and down at the view's middle (a drag's pan in cells); null: no scene. */
  export function cellPixels(): [number, number] | null {
    return scene ? scene.cellPixels() : null;
  }

  /** The node's cells a patch changed (Map.svelte's). */
  export function cells(patch: CellPatch[]): void {
    scene?.cells(patch);
  }

  /** The floor's cells a patch changed (Map.svelte's, from a `floor` op). */
  export function floor(patch: CellPatch[]): void {
    scene?.floor(patch);
  }

  /** A motion of map `id` starts: its frames, for the cards' moves (map-3d-motion). */
  export function play(id: string, frames: PlayFrame[]): void {
    scene?.play(id, frames);
  }

  /** The motion's effects from `start` on the effect clock. */
  export function effects(list: FireEffect[], start: number): void {
    scene?.effects(list, start);
  }

  /** The motion's effects dropped (a key cut it short). */
  export function dropEffects(): void {
    scene?.dropEffects();
  }

  $effect(() => {
    const el = canvasEl;
    if (!el) return;
    const renderer = makeRenderer(el, gpuOff);
    if (!renderer) {
      failed = true;
      drawing = false;
      el.dataset.mode = "off";
      untrack(onFailed);
      return;
    }
    const made = new Scene3D(el, renderer, metrics, labelsEl ?? null);
    made.onLost = () => {
      failed = true;
      drawing = false;
      onFailed();
    };
    made.clock = (now) => clock(now);
    made.motionTime = (now) => motionTime(now);
    scene = made;
    drawing = true;
    // the box is the parent's (the canvas itself is sized to whole device pixels inside it)
    const box = el.parentElement ?? el;
    const ro = new ResizeObserver(() => {
      const r = box.getBoundingClientRect();
      shown = made.resize(r.width, r.height, window.devicePixelRatio || 1);
    });
    ro.observe(box);
    untrack(() => {
      if (data) made.set(data);
    });
    return () => {
      ro.disconnect();
      made.dispose();
      scene = null;
      drawing = false;
    };
  });

  $effect(() => {
    const d = data;
    untrack(() => {
      if (d && scene) scene.set(d);
    });
  });

  $effect(() => {
    const off = hidden;
    untrack(() => {
      if (!scene) return;
      if (off) scene.stop();
      else scene.start();
    });
  });

  let lastMove = "";
  let inside = false;
  function mouse(action: string, ev: MouseEvent): void {
    if (!scene || !canvasEl) return;
    const r = canvasEl.getBoundingClientRect();
    const cell = scene.cellAt(ev.clientX - r.left, ev.clientY - r.top);
    if (!cell) {
      if (inside) onLeave();
      inside = false;
      lastMove = "";
      return;
    }
    inside = true;
    if (action === "move") {
      const key = `${cell[0]},${cell[1]}`;
      if (key === lastMove) return;
      lastMove = key;
    }
    onCell(action, ev, cell);
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<canvas
  bind:this={canvasEl}
  class="map3d"
  aria-hidden="true"
  style="position: absolute; left: 0; top: 0; z-index: 2; {shown ? `width: ${shown[0]}px; height: ${shown[1]}px` : 'width: 100%; height: 100%'}; {failed || hidden ? 'display: none' : ''}"
  onmousedown={(ev) => {
    ev.stopPropagation();
    if (ev.button === 1) return onPan(ev);
    mouse("down", ev);
  }}
  onmouseup={(ev) => {
    ev.stopPropagation();
    if (ev.button !== 1) mouse("up", ev);
  }}
  onmousemove={(ev) => mouse("move", ev)}
  onmouseleave={() => {
    lastMove = "";
    inside = false;
    onLeave();
  }}
  onwheel={(ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    mouse("wheel", ev);
  }}
></canvas>
<div
  bind:this={labelsEl}
  class="map3d-labels"
  aria-hidden="true"
  style="position: absolute; left: 0; top: 0; overflow: hidden; pointer-events: none; z-index: 3; {shown ? `width: ${shown[0]}px; height: ${shown[1]}px` : 'width: 100%; height: 100%'}; {failed || hidden ? 'display: none' : ''}"
></div>
{#if failed}
  <div class="map3d-off" style="position: absolute; left: 0; top: 0; z-index: 3; padding: 0 1ch; background: #000a; color: #ccc; pointer-events: none">3D needs WebGL2</div>
{/if}
