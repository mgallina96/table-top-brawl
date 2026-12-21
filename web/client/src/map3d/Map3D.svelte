<script lang="ts">
  // The 3D view of a map (web-map-3d), laid over the flat map's canvases by Map.svelte while the node's `view3d` is
  // on and the detail view shows. Its scene (scene.ts) takes the node's fields whole and its patches (cells(),
  // floor(), which Map.svelte calls); the mouse finds the cell under the pointer (a card's ink, a standing cell, the
  // floor) and hands it on as the flat map's place on the map's text (pick.ts). Hidden while a motion plays (the flat
  // map plays it) and shown again at its end. Where no WebGL2 renderer can be made (`?gpu=0`, none, a software
  // renderer, a lost context) the flat map shows, under the label "3D needs WebGL2".
  import { untrack } from "svelte";
  import { gpuOff } from "../gpu";
  import { metrics } from "../net";
  import type { CellPatch } from "../protocol";
  import { Scene3D, makeRenderer, type SceneData } from "./scene";

  let {
    data,
    hidden = false,
    onCell,
    onLeave,
    onPan,
  }: {
    data: SceneData | null;
    hidden?: boolean;
    onCell: (action: string, ev: MouseEvent, cell: [number, number]) => void;
    onLeave: () => void;
    onPan: (ev: MouseEvent) => void;
  } = $props();

  let canvasEl: HTMLCanvasElement | undefined = $state();
  let scene: Scene3D | null = null;
  let failed = $state(false);

  /** The node's cells a patch changed (Map.svelte's). */
  export function cells(patch: CellPatch[]): void {
    scene?.cells(patch);
  }

  /** The floor's cells a patch changed (Map.svelte's, from a `floor` op). */
  export function floor(patch: CellPatch[]): void {
    scene?.floor(patch);
  }

  /** Whether the 3D view draws (else the flat map shows). */
  export function drawing(): boolean {
    return !!scene && !scene.lost;
  }

  $effect(() => {
    const el = canvasEl;
    if (!el) return;
    const renderer = makeRenderer(el, gpuOff);
    if (!renderer) {
      failed = true;
      el.dataset.mode = "off";
      return;
    }
    const made = new Scene3D(el, renderer, metrics);
    made.onLost = () => (failed = true);
    scene = made;
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect();
      made.resize(r.width, r.height, window.devicePixelRatio || 1);
    });
    ro.observe(el);
    untrack(() => {
      if (data) made.set(data);
    });
    return () => {
      ro.disconnect();
      made.dispose();
      scene = null;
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
  style="position: absolute; left: 0; top: 0; width: 100%; height: 100%; z-index: 2; {failed || hidden ? 'display: none' : ''}"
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
{#if failed}
  <div class="map3d-off" style="position: absolute; left: 0; top: 0; z-index: 3; padding: 0 1ch; background: #000a; color: #ccc; pointer-events: none">3D needs WebGL2</div>
{/if}
