<script lang="ts">
  // The 3D view of a map (web-map-3d), laid over the flat map's canvases by Map.svelte while the node's `view3d` is
  // on and the detail view shows. Its scene (scene.ts) takes the node's fields whole and its patches (cells(),
  // floor(), which Map.svelte calls); the mouse finds the cell under the pointer (a card's ink, a standing cell, the
  // floor) and hands it on as a cell of the level. A motion plays in it (map-3d-motion):
  // play() with the frames (the cards' moves), effects() with the motion's effects, on the player's clocks
  // (`clock`, `motionTime`). Where no WebGL2 renderer can be made (`?gpu=0`, none, a software renderer, a lost
  // context) the flat map shows, under the label "3D needs WebGL2"; `drawing` says whether the scene draws.
  // The tactical transition (map-3d-tactical-transition): `morph` is the way it plays (Map.svelte's); the scene moves
  // it on its display frames and tells this view the canvas's opacity (the handoff), the labels' fade and its end
  // (`onMorphEnd`). Toward the tactical view the canvas takes no pointer events (the flat map under it does); toward
  // 3D a press ends it first, then picks; a pointer move sends nothing while it runs.
  import { untrack } from "svelte";
  import { gpuOff } from "../gpu";
  import { metrics } from "../net";
  import type { FireEffect } from "../fire";
  import type { Cell, CellPatch, PlayFrame } from "../protocol";
  import type { Toward } from "./morph";
  import { Scene3D, makeRenderer, type MorphState, type Sight, type StackData } from "./scene";

  let {
    data,
    hidden = false,
    drawing = $bindable(false),
    clock = (now: number) => now,
    motionTime = () => null,
    onCell,
    onPan,
    onFailed = () => {},
    morph = null,
    onMorphEnd = () => {},
    flatBox = () => null,
    sight = null,
    grabbed = false,
  }: {
    data: StackData | null; // the map's levels (one, on a map without) and the one shown
    hidden?: boolean;
    drawing?: boolean;
    clock?: (now: number) => number;
    motionTime?: (now: number) => number | null;
    onCell: (action: string, ev: MouseEvent, cell: [number, number] | null, level: number) => void; // a level's cell (null: none) and which level's
    onPan: (ev: MouseEvent) => void;
    onFailed?: () => void; // no renderer: the flat map shows
    morph?: Toward | null; // the transition to play (map-3d-tactical-transition), null: none
    onMorphEnd?: (toward: Toward) => void; // the transition reached its end
    flatBox?: () => [number, number, number, number] | null; // the flat canvas's box in this canvas's (CSS pixels)
    sight?: Sight | null; // what the camera looks at (view.ts)
    grabbed?: boolean; // the middle button drags it
  } = $props();

  let canvasEl: HTMLCanvasElement | undefined = $state();
  let labelsEl: HTMLDivElement | undefined = $state(); // the name tags and the callouts, as the page's text
  let shown = $state<[number, number] | null>(null); // the canvas's CSS size: whole device pixels (scene.resize())
  // where the canvas sits in its box (CSS pixels): on whole device pixels, as the page shows the flat canvas (a
  // WebGL canvas at a fraction of a pixel is resampled by the page: blurred, and off the flat map at the handoff);
  // the page's layout keeps places to a 64th of a pixel, so the canvas is also shown `pixelated` (pixel for pixel)
  let nudge = $state<[number, number]>([0, 0]);

  /** The canvas put on whole device pixels in its box. */
  function snap(): void {
    const box = canvasEl?.parentElement;
    if (!box) return;
    const r = box.getBoundingClientRect();
    const d = window.devicePixelRatio || 1;
    const off = (v: number) => (Math.round(v * d) - v * d) / d;
    const now: [number, number] = [off(r.left), off(r.top)];
    if (Math.abs(now[0] - nudge[0]) > 1e-6 || Math.abs(now[1] - nudge[1]) > 1e-6) nudge = now;
  }
  let scene: Scene3D | null = null;
  let dressed: { look: ((x: number, y: number, cell: Cell) => Cell) | null; on?: string } = { look: null };
  let failed = $state(false);
  // the transition's handoff: the canvas's opacity (0 until the first render toward 3D) and the labels' fade
  let opacity = $state(untrack(() => (morph === "3d" ? 0 : 1)));
  let labelsFade = $state(1);

  /** What the scene says on each frame of a transition. */
  function morphed(s: MorphState): void {
    snap();
    opacity = s.opacity;
    labelsFade = s.fade;
    if (s.ended) {
      if (s.ended === "3d") opacity = labelsFade = 1;
      onMorphEnd(s.ended);
    }
  }

  /** The transition at its end now (a key, a press, a turn); false: no scene to end it. */
  export function endMorph(): boolean {
    if (!scene) return false;
    scene.endMorph();
    return true;
  }

  /** The floor's point under the mouse, in cells from the point the camera looks at (a drag's); null: no scene. */
  export function groundAt(ev: MouseEvent): [number, number] | null {
    if (!scene || !canvasEl) return null;
    const box = canvasEl.getBoundingClientRect();
    return scene.groundAt(ev.clientX - box.left, ev.clientY - box.top);
  }

  // `on`, below: the level's node (map-3d-levels); none: the level shown

  /** The view's own looks over the floor's cells, `changed` drawn again (Scene3D.dress()). */
  export function dress(look: ((x: number, y: number, cell: Cell) => Cell) | null, changed: [number, number][], on?: string): void {
    dressed = { look, on };
    scene?.dress(look, changed, on);
  }

  /** The cell under the mouse, outlined (null: none). */
  export function outline(cell: [number, number] | null, on?: string): void {
    scene?.outline(cell, on);
  }

  /** The node's cells a patch changed (Map.svelte's). */
  export function cells(patch: CellPatch[], on?: string): void {
    scene?.cells(patch, on);
  }

  /** The floor's cells a patch changed (Map.svelte's, from a `floor` op). */
  export function floor(patch: CellPatch[], on?: string): void {
    scene?.floor(patch, on);
  }

  /** A motion starts: its frames, for the cards' moves on every level (map-3d-motion). */
  export function play(frames: PlayFrame[]): void {
    scene?.play(frames);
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
    made.flatBox = () => flatBox();
    made.onMorph = morphed;
    scene = made;
    drawing = true;
    // the box is the parent's (the canvas itself is sized to whole device pixels inside it)
    const box = el.parentElement ?? el;
    const ro = new ResizeObserver(() => {
      const r = box.getBoundingClientRect();
      shown = made.resize(r.width, r.height, window.devicePixelRatio || 1);
      snap();
    });
    ro.observe(box);
    untrack(() => {
      made.see(sight, grabbed); // before the data: the first pose is the window's
      if (data) made.setLevels(data);
      made.dress(dressed.look, [], dressed.on);
      if (morph) made.morphTo(morph);
    });
    return () => {
      ro.disconnect();
      made.dispose();
      scene = null;
      drawing = false;
    };
  });

  $effect(() => {
    const [s, on] = [sight, grabbed];
    untrack(() => scene?.see(s, on));
  });

  $effect(() => {
    const d = data;
    untrack(() => {
      if (d && scene) scene.setLevels(d);
    });
  });

  // a transition started or turned back (Map.svelte's `morph`)
  $effect(() => {
    const m = morph;
    untrack(() => {
      if (m && scene) scene.morphTo(m);
      if (!m) opacity = labelsFade = 1; // ended without the scene (none yet): the view as at rest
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

  function mouse(action: string, ev: MouseEvent): void {
    if (!scene || !canvasEl) return;
    if (scene.morphing) {
      if (action === "move") return; // no hover on a moving camera
      scene.endMorph(); // a press: the transition at its end, then the pick (the camera at rest)
    }
    if (action !== "move") scene.endTurn(); // ... and so for the move to another level (map-3d-levels)
    const r = canvasEl.getBoundingClientRect();
    const hit = scene.pick(ev.clientX - r.left, ev.clientY - r.top);
    onCell(action, ev, hit?.cell ?? null, hit?.z ?? 0);
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<canvas
  bind:this={canvasEl}
  class="map3d"
  aria-hidden="true"
  style="position: absolute; left: {nudge[0]}px; top: {nudge[1]}px; z-index: 2; image-rendering: pixelated; {shown ? `width: ${shown[0]}px; height: ${shown[1]}px` : 'width: 100%; height: 100%'}; {failed || hidden ? 'display: none' : ''}; opacity: {opacity}; {morph === 'tactical' ? 'pointer-events: none' : ''}"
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
  onwheel={(ev) => {
    ev.preventDefault(); // the wheel does nothing over a map, nor to the page
    ev.stopPropagation();
  }}
></canvas>
<div
  bind:this={labelsEl}
  class="map3d-labels"
  aria-hidden="true"
  style="position: absolute; left: {nudge[0]}px; top: {nudge[1]}px; overflow: hidden; pointer-events: none; z-index: 3; {shown ? `width: ${shown[0]}px; height: ${shown[1]}px` : 'width: 100%; height: 100%'}; {failed || hidden ? 'display: none' : ''}; opacity: {opacity * labelsFade}"
></div>
{#if failed}
  <div class="map3d-off" style="position: absolute; left: 0; top: 0; z-index: 3; padding: 0 1ch; background: #000a; color: #ccc; pointer-events: none">3D needs WebGL2</div>
{/if}
