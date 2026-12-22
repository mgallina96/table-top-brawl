<script lang="ts" module>
  // what an absent field reads as: one value each, so a `set` of another field (a hover's tooltip) leaves the
  // deriveds below equal and draws nothing again (a fresh `[]` or `{}` per `set` repainted a layerless map whole)
  const EMPTY = [] as never[];
  const EMPTY_RECORD = {} as Record<string, never>;
  const MARK_STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
</script>

<script lang="ts">
  // A map on a canvas inside its box (the pane's border and title are the pane's): its cells as the server cut
  // them from the map's text, patched cell by cell, its motions played (player.ts); the mouse sent as its place on
  // the map's text (the host turns it into a map cell), never the wheel (it does nothing over a map). A node with
  // `ground` (web-ground-layers) has its marks drawn as shapes between its cells' passes (ground.ts) and its fog on a
  // canvas over the map's (fog.ts), both on the client's own clock. A motion's fire effects (web-fire-areas) burn on
  // the effects canvas between the two (fire.ts). Its `spills` (acid-splash) are a fizzing film the ground draws
  // (acid.ts), and a motion's acid sprays and burns are drawn on a canvas of their own (AcidLayer). Its `lying` fighters' labels are drawn on their side, tipping over
  // and getting up on the client's clock too (lying.ts, web-lying-labels). Its `paths`, the move previews, are lines
  // over everything, drawn again when they change (paths.ts, web-path-lines). Its `figures`, the fighters with an
  // icon, are drawn as it over their footprint as a mosaic of characters in their cells' ink, standing on the bottom
  // row's baseline, lying as their labels would (icons.ts, glyph-icons). With `guides` (icon-preview) the cell grid
  // and each figure's baseline are drawn on a canvas over it; the zoom is ctrl+plus / minus (keys). Its WATER
  // and LAVA cells (liquid-surfaces) are their liquid's loop, stepped on a clock of its own (liquid.ts), and its
  // `liquid` cells are where no mark settles (ground.ts). Its `wet` cells (wet-surfaces) are a still film over the
  // floor, drawn with the marks on their under-image, the marks cut along it and treated on it (wet.ts, ground.ts). Its `light` (web-dynamic-lighting) is drawn by a light
  // layer on two canvases over the fog and under the guides, so the fog and the flames are lit and darkened like the
  // floor (a fog drawn over the darkness showed its pale area as a box in the dark), and the guides never are
  // (light.ts); the fire layer hands it each motion's fire effects. A motion played to its end sends `played` with its
  // number (the server ends it then, animation-pace), and the effect layers run on the player's effect clock. Only
  // this client's key or press and a new view end a motion early: cells that arrive meanwhile wait for the frames'
  // end, and a resize draws the frame on show again (motion.ts, steady-motion). With `view3d` (web-map-3d) its 3D
  // view (map3d/Map3D.svelte) is laid over all of it in the detail view; motions play in it too, their effects drawn
  // by its own layers, and the flat map idles meanwhile (its state kept, nothing painted: map-3d-motion). `3` plays a
  // transition between the 3D view and the tactical view (the flat map) both ways (map-3d-tactical-transition): the
  // host draws the other view at once; toward the tactical view the last scene is held and the 3D view kept until it
  // has faded over the flat map (painted under it from the start), toward 3D the flat map's look is kept as a still
  // picture until the 3D view covers it.
  import { untrack } from "svelte";
  import { ZoomGlide, placeOver, through, type Layout } from "../zoom";
  import { DragPan, PanSender, modifiers, type Reach } from "../input";
  import { ACTOR, CellGrid, FIGURE, MapCanvas, SOLID, TOP, drawGuides } from "../grid";
  import { FogLayer, type FogData } from "../fog";
  import { FireLayer, type FireEffect } from "../fire";
  import { BurstLayer, type BurstEffect } from "../bursts";
  import { AcidLayer, type AcidEffect, type SpillsField } from "../acid";
  import { ShotLayer, type ShotEffect } from "../shots";
  import { coverStains, figureStains, labelStains, stainShape } from "../bloodied";
  import { sceneOf } from "../gore";
  import { LightLayer, type LightData } from "../light";
  import { boxCells, changedBoxes, figureBox, pathBox } from "../dirty";
  import { measure, motionStarted } from "../perf";
  import { Ground, YOUNG_FRAME_MS, type Box, type GroundMark, type LiquidCells, type MakeCanvas, type MarkStyle } from "../ground";
  import { LiquidClock, LiquidLayer, frameAt } from "../liquid";
  import type { WetField } from "../wet";
  import { Lying, type LivingEntry, type LyingEntry } from "../lying";
  import { drawPaths, type PathColours, type PathEntry } from "../paths";
  import { drawFigures, startCells, type FigureEntry, type IconShape } from "../icons";
  import { SideOverlay } from "../sideoverlay";
  import { metrics, request, send } from "../net";
  import { MapMotion } from "../motion";
  import { Player } from "../player";
  import type { Cell, CellPatch, PlayedMessage, PlayFrame } from "../protocol";
  import { cellsOf } from "../sizes";
  import { applyOps, keepCells, ui } from "../store.svelte";
  import { box as layoutBox, rulesOf } from "../style";
  import { hex, inkHex } from "../colour";
  import { framePainted, frameLate, motionCut, stalled, timings } from "../timing";
  import { maps, settleMaps } from "../maps";
  import Frame from "./Frame.svelte";
  import Map3D from "../map3d/Map3D.svelte";
  import { textPlace } from "../map3d/pick";
  import { PausableCanvas } from "../map3d/idle";
  import type { Toward } from "../map3d/morph";
  import { gpuOff } from "../gpu";
  import type { CallEntry, SceneData } from "../map3d/scene";
  import type { Solids } from "../map3d/solids";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0, pane }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const rules = $derived(rulesOf(n, { focus, within: focus, pane }));
  const b = $derived(layoutBox(rules, { ...parent, collapse }, ink, "map"));
  // what the canvas draws, as values: a `set` of another field (a tooltip) leaves them equal, so nothing is drawn
  // again and a motion playing goes on
  const id = $derived(n.id);
  const cells = $derived((n.cells as Cell[][]) ?? EMPTY);
  const cw = $derived((n.cw as number) ?? 2);
  const offX = $derived((n.offset as [number, number] | undefined)?.[0] ?? 0);
  const offY = $derived((n.offset as [number, number] | undefined)?.[1] ?? 0);
  // a zoomed map (the server fitted its window to it): every character drawn `zoom` times bigger
  const zoom = $derived((n.zoom as number | undefined) ?? 1);
  const bg = $derived(hex(b.ink.bg));
  // an `auto` size on an axis is the cells' (the canvas is what gives the box its size there)
  const autoW = $derived(rules.width === "auto");
  const autoH = $derived(rules.height === "auto");
  const needW = $derived((offX + cw * cells.reduce((w, row) => Math.max(w, row.length), 0)) * zoom);
  const needH = $derived((offY + cells.length) * zoom);
  // the ground layers: each field one raw value, swapped by a `set` (a motion's patch holds `ground` back)
  const layered = $derived(Array.isArray(n.ground));
  const marks = $derived((n.ground as GroundMark[] | undefined) ?? EMPTY);
  // stacking-marks: the node's round (the blood's age is measured against it) and the first mark the change shown made
  const roundNow = $derived(typeof n.round === "number" ? n.round : 0);
  const freshFrom = $derived(typeof n.fresh_from === "number" ? n.fresh_from : marks.length);
  const raised = $derived((n.raised as [number, number][] | undefined) ?? EMPTY);
  const living = $derived((n.living as LivingEntry[] | undefined) ?? EMPTY);
  const lyingList = $derived((n.lying as LyingEntry[] | undefined) ?? EMPTY);
  const fogData = $derived((n.fog as FogData | null | undefined) ?? null);
  const markStyle = $derived((n.mark_style as MarkStyle | undefined) ?? MARK_STYLE);
  const pathList = $derived((n.paths as PathEntry[] | undefined) ?? EMPTY);
  const pathColours = $derived((n.mark_style as { paths?: PathColours } | undefined)?.paths);
  const figureList = $derived((n.figures as FigureEntry[] | undefined) ?? EMPTY);
  const iconShapes = $derived((n.icons as Record<string, IconShape[]> | undefined) ?? EMPTY_RECORD);
  const baselines = $derived((n.baselines as Record<string, number> | undefined) ?? EMPTY_RECORD);
  const guided = $derived(!!n.guides);
  const flameCells = $derived((n.flames as [number, number][] | undefined) ?? EMPTY);
  const liquidField = $derived((n.liquid as LiquidCells | undefined) ?? null);
  const waterCells = $derived(new Set((liquidField?.water ?? []).map(([c, r]) => `${c},${r}`)));
  const wetField = $derived((n.wet as WetField | undefined) ?? null); // wet-surfaces: the puddles' still film
  const spillsField = $derived((n.spills as SpillsField | undefined) ?? null); // acid-splash: the acid's film
  const lightData = $derived((n.light as LightData | undefined) ?? null);
  // gore-effects: the flag (missing, an old server: off) and the cells where blood dries slowly
  const goreOn = $derived(n.gore === true);
  const overkillOn = $derived(n.gore_overkill === true); // overkill-unbound: its effects' raised caps
  // side-overlay: every living fighter's side drawn above every layer (the key, or a pick under way)
  const sideOn = $derived(n.side_overlay === true);
  const coldCells = $derived((n.cold as [number, number][] | undefined) ?? EMPTY);
  // web-map-3d: the 3D view, its floor and its standing cells (the detail view only)
  const view3d = $derived(n.view3d === true && cw === 2);
  const floorCells = $derived((n.floor as Cell[][] | undefined) ?? null);
  const solids = $derived((n.solids as Solids | undefined) ?? null);
  const sceneData = $derived<SceneData | null>(
    view3d && floorCells && solids
      ? {
          cells,
          floor: floorCells,
          solids,
          living,
          lying: lyingList,
          figures: figureList,
          calls: (n.calls as CallEntry[] | undefined) ?? [],
          upright: (n.upright as string[] | undefined) ?? [],
          icons: iconShapes,
          light: lightData,
          fog: fogData,
          ground: marks,
          markStyle,
          freshFrom,
          round: roundNow,
          raised,
          liquid: liquidField,
          wet: wetField,
          spills: spillsField,
          paths: pathList,
          pathColours,
          flames: flameCells,
          cold: coldCells,
          gore: goreOn,
          overkill: overkillOn,
          sideOverlay: layered && sideOn,
          cam: (n.cam as [number, number, number, number] | undefined) ?? null,
          tactical: (n.tactical as [number, number] | undefined) ?? null,
          flat: (n.flat as [number, number, number, number] | undefined) ?? null,
          zoom,
          bg,
        }
      : null,
  );
  let map3d: Map3D | undefined = $state();
  let drawing3d = $state(false); // the 3D view draws (a WebGL2 renderer was made)
  // map-3d-tactical-transition: the transition playing (its way), the scene held toward the tactical view, the view
  // switch's key (it turns a transition back instead of ending it)
  let morph = $state<Toward | null>(null);
  let held = $state<SceneData | null>(null);
  const viewKey = $derived((n.view_key as string | undefined) ?? "");
  const shownScene = $derived(sceneData ?? (morph === "tactical" ? held : null));
  // map-3d-motion: the flat map idle while the 3D view shows (its canvases not painted; painted at once on the way back)
  const idle = $derived(view3d && !!sceneData && drawing3d);

  let inner: HTMLElement | undefined = $state();
  let canvasEl: HTMLCanvasElement | undefined = $state();
  let frame = $state<[number, number]>([0, 0]);
  const grid = new CellGrid();
  let canvas: PausableCanvas | null = null;
  let player: Player | null = null;
  /** The motion's effect clock (Player.clock()): the flames, bursts, shots and the flames' light keep to the frames. */
  const effectClock = (now: number): number => (player ? player.clock(now) : now);
  // what reaches the map while a motion plays: deferred or drawn again, never a cut (steady-motion)
  const mapMotion = new MapMotion(
    () => player,
    grid,
    () => drawAll(true),
    (cells) => {
      measure("cells", () => canvas?.drawCells(grid, grid.apply(cells)));
      light?.poke();
      map3d?.cells(cells);
    },
  );
  let fogEl: HTMLCanvasElement | undefined = $state();
  let fog: FogLayer | null = null;
  let fireEl: HTMLCanvasElement | undefined = $state();
  let fireGlEl: HTMLCanvasElement | undefined = $state();
  let guidesEl: HTMLCanvasElement | undefined = $state();
  let fire: FireLayer | null = null;
  let burstEl: HTMLCanvasElement | undefined = $state();
  let bursts: BurstLayer | null = null;
  let acidEl: HTMLCanvasElement | undefined = $state();
  let acid: AcidLayer | null = null; // acid-splash: a spray, a burn's fizz
  let shotEl: HTMLCanvasElement | undefined = $state();
  let shots: ShotLayer | null = null; // web-shot-lines: a flight along the straight line
  let lightMulEl: HTMLCanvasElement | undefined = $state();
  let lightScrEl: HTMLCanvasElement | undefined = $state();
  let light: LightLayer | null = null;
  let sideEl: HTMLCanvasElement | undefined = $state();
  let side: SideOverlay | null = null; // side-overlay: the sides and the controls, above everything
  let sideQueued = false;
  const ground = new Ground();
  ground.useGpu();
  const lying = new Lying();
  let coverSig = "[]"; // the cover stains drawn (gore-effects), to draw the map again when they change
  const liquid = new LiquidLayer();
  liquid.onReady = () => invalidate(null); // a loop arrived: its cells drawn as it
  let wet: HTMLCanvasElement | null = null; // the liquids' characters at the frame shown
  // the liquids' clock: a step when the loop's frame changes, the flagged cells only, none while the tab is hidden
  const liquidClock = new LiquidClock(
    (f) => {
      if (gone || !canvas || !paintLiquid(f)) return;
      measure("liquid", () => canvas!.drawCells(grid, liquid.cells as unknown as CellPatch[]));
    },
    (fn) => requestAnimationFrame(fn),
    () => document.visibilityState === "hidden",
  );
  let under: HTMLCanvasElement | null = null;
  let over: HTMLCanvasElement | null = null;
  let lines: HTMLCanvasElement | null = null;
  let fallen: HTMLCanvasElement | null = null;
  let standing: HTMLCanvasElement | null = null;
  let ticking = false;
  let gone = false;
  const make: MakeCanvas = (w, h) => {
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    return c;
  };

  /** The liquids' characters at frame `f` on their image (the flagged cells taken from the grid again: a motion's
   * frames change them); false when no cell is flagged. The clock runs while one is. */
  function paintLiquid(f: number): boolean {
    if (!canvas) return false;
    const [w, h] = canvas.size;
    const flagged = layered && !!w && !!h && liquid.prepare(grid, waterCells, `${w},${h},${JSON.stringify(canvas.place())}`);
    if (!flagged) {
      liquidClock.stop();
      return false;
    }
    if (!wet || wet.width !== w || wet.height !== h) wet = make(w, h);
    liquid.paint(wet.getContext("2d")!, (c, r) => canvas!.cellRect(c, r), f);
    liquidClock.start();
    return true;
  }

  /** The marks' and the paths' images for the canvas's cells at `now` (none without `ground`). */
  function compose(now: number): void {
    if (!canvas) return;
    const [w, h] = canvas.size;
    const wetNow = paintLiquid(frameAt(now));
    // a canvas not sized yet (its box not measured): no slices, a 0 x 0 image in drawImage() throws and the effect
    // that threw leaves the map blank
    if (!layered || (ground.empty && !ground.filmed && !pathList.length && !figureList.length && !wetNow) || !w || !h) {
      canvas.ground = null;
      return;
    }
    if (!under || !over || !lines || !fallen || !standing || under.width !== w || under.height !== h)
      [under, over, lines, fallen, standing] = [make(w, h), make(w, h), make(w, h), make(w, h), make(w, h)];
    const lit = measure("marks", () => ground.compose(under!, over!, canvas!.place(), raised, (c, r) => canvas!.cellRect(c, r), now, make));
    const lined = measure("paths", () => drawPaths(lines!, canvas!.place(), pathList, pathColours));
    // the figures: a body's under the cells' glyphs, a living one's over them (a fighter standing on a dead dragon)
    const alive = new Set(living.map((e) => e[2]).filter((k) => k !== undefined));
    const turns = lying.keyAngles(now);
    const up = figureList.filter((f) => alive.has(f[3]));
    const down = figureList.filter((f) => !alive.has(f[3]));
    const where = { at: canvas.place(), ascent: canvas.ascent, baselines };
    const inkAt = (c: number, r: number) => {
      const cell = grid.at(c, r);
      return cell && cell[3] & FIGURE ? inkHex(cell[1], cell[2]) : null;
    };
    // gore-effects, fighter-soil: a soiled figure, living or dead, stained over its shape as a label is
    const bled = goreOn && figureList.length ? figureStains(living, lyingList, !!wetField?.light) : new Map();
    const stainers = new Map([...bled].map(([k, s]) => [k, (mask: HTMLCanvasElement) => stainShape(mask, k, s, make)]));
    const drewDown = measure("figures", () => drawFigures(fallen!, where, down, iconShapes, turns, inkAt, make, stainers));
    const actorAt = (c: number, r: number) => !!((grid.at(c, r)?.[3] ?? 0) & ACTOR); // drawn clean, no stain
    const drewUp = measure("figures", () => drawFigures(standing!, where, up, iconShapes, turns, inkAt, make, stainers, actorAt));
    const liquidImage = wetNow && wet ? { image: wet, ready: liquid.ready } : null;
    canvas.ground = { under, over: lit ? over : null, paths: lined ? lines : null, fallen: drewDown, figures: drewUp, liquid: liquidImage };
    canvas.pathStarts = new Set(pathList.filter((p) => p.cells.length).map((p) => `${p.cells[0][0]},${p.cells[0][1]}`));
    canvas.underPaths = startCells(up, canvas.pathStarts);
  }

  /** The lying labels' angles at `now` on the canvas (none without `ground`). */
  function tilt(now: number): void {
    if (!canvas) return;
    canvas.tilts = layered ? lying.angles(now, new Set(figureList.map((f) => f[3]))) : new Map();
    // gore-effects, fighter-soil: the soiled fighters' labels, living or dead
    canvas.stains = layered && goreOn ? labelStains(living, lyingList, !!wetField?.light) : new Map();
    // and the partial covers a spray reached, from their `stain` marks (map-effects)
    canvas.coverStains = layered && goreOn ? coverStains(marks, roundNow) : new Map();
  }

  /** Every cell painted again with the marks and the lying labels as they are now. */
  function repaint(): void {
    if (!canvas) return;
    const now = performance.now();
    compose(now);
    tilt(now);
    measure("redraw", () => canvas!.drawAll(grid));
  }

  /** The cells of the fighters turning at `now` (a label's cell, a figure's footprint), and of those turning on the
   * last call (a turn that just ended is painted at rest). */
  let wereTurning: Box[] = [];
  let wasPaths: typeof pathList = [];
  let wasFigures: typeof figureList = [];
  let wasDown: typeof lyingList = [];
  let wasUp: typeof living = [];
  function turningBoxes(now: number): Box[] {
    const figures = new Map(figureList.map((f) => [f[3], f]));
    const boxes = lying.turning(now).map(({ key, col, row }): Box => {
      const f = figures.get(key);
      return f ? [f[0], f[1], f[0] + f[2] - 1, f[1] + f[2] - 1] : [col, row, col, row];
    });
    const out = [...wereTurning, ...boxes];
    wereTurning = boxes;
    return out;
  }

  /** What moves at `now` painted again, and nothing else: the layers composed again, then only the cells the young
   * marks' clusters cover (Ground.changed()) and the turning fighters' (turningBoxes()); the rest of the map shows
   * what it did. */
  function repaintSome(now: number): void {
    paintBoxes(now, [...ground.changed(), ...turningBoxes(now)]);
  }

  /** The layers composed again at `now` and the cells of `boxes` painted again (the rest shows what it did). */
  function paintBoxes(now: number, boxes: Box[]): void {
    if (!canvas) return;
    compose(now);
    tilt(now);
    const cols = grid.rows.reduce((most, row) => Math.max(most, row.length), 0);
    const cells = boxCells(boxes, cols, grid.rows.length) as unknown as CellPatch[];
    measure("redraw", () => canvas!.drawCells(grid, cells));
  }

  // what the node's changes touched, painted once after them (several of the effects below fire on one patch: the
  // paths, the figures, the lying fighters, the marks at a motion's start or end)
  let pendingBoxes: Box[] = [];
  let pendingAll = false;
  let queued = false;
  /** Paint `boxes` again soon (null: the whole map), once for all the changes of one update. */
  function invalidate(boxes: Box[] | null): void {
    if (boxes === null) pendingAll = true;
    else pendingBoxes.push(...boxes);
    if (queued) return;
    queued = true;
    queueMicrotask(() => {
      queued = false;
      const [all, boxes] = [pendingAll, pendingBoxes];
      [pendingAll, pendingBoxes] = [false, []];
      if (gone) return;
      if (all) repaint();
      else if (boxes.length) paintBoxes(performance.now(), [...boxes, ...ground.changed()]);
    });
  }

  /** Something moves on its own at `now`: a young mark (its arrival) or a label turning. */
  function busy(now: number): boolean {
    return ground.young(now) || lying.moving(now);
  }

  /** Repaint while something moves, then only on a change: on every display frame while a label turns, else when
   * a young mark's characters step (every YOUNG_FRAME_MS: a repaint of the whole map in between showed the same
   * characters, and took the time a motion's frames needed). */
  function animate(): void {
    if (ticking || !busy(performance.now())) return;
    ticking = true;
    let painted = -Infinity;
    const tick = (now: number) => {
      if (gone) return;
      const step = now - painted >= YOUNG_FRAME_MS;
      if (step) painted = now;
      if (step || lying.moving(now)) repaintSome(now);
      if (busy(performance.now())) requestAnimationFrame(tick);
      else {
        ticking = false;
        repaint(); // the marks as they rest
      }
    };
    requestAnimationFrame(tick);
  }

  /** A canvas laid over the map's: its size and place. */
  function overlay(el: HTMLCanvasElement, [w, h]: [number, number]): void {
    if (!canvasEl) return;
    if (el.width !== w || el.height !== h) [el.width, el.height] = [w, h];
    el.style.width = canvasEl.style.width;
    el.style.height = canvasEl.style.height;
    el.style.left = `${canvasEl.offsetLeft}px`;
    el.style.top = `${canvasEl.offsetTop}px`;
  }

  /** The guides' canvas over the map's: the cell grid and the figures' baselines, or nothing (icon-preview). */
  function placeGuides(): void {
    if (!guidesEl || !canvasEl || !canvas) return;
    overlay(guidesEl, canvas.size);
    const g = guidesEl.getContext("2d");
    if (!g) return;
    if (!guided) {
      g.clearRect(0, 0, guidesEl.width, guidesEl.height);
      return;
    }
    const cols = grid.rows.reduce((most, row) => Math.max(most, row.length), 0);
    drawGuides(g, canvas.place(), cols, grid.rows.length, figureList, canvas.ascent);
  }

  /** The effects' canvas over the map's (its size and place), the flames told where the cells are. */
  function placeFire(): void {
    if (bursts && burstEl && canvas) {
      overlay(burstEl, canvas.size);
      bursts.setPlace((c, r) => canvas!.cellRect(c, r));
    }
    if (acid && acidEl && canvas) {
      overlay(acidEl, canvas.size);
      acid.setPlace((c, r) => canvas!.cellRect(c, r));
    }
    if (shots && shotEl && canvas) {
      overlay(shotEl, canvas.size);
      shots.setPlace(() => canvas!.place(), () => canvas!.glyphFont);
    }
    if (!fire || !fireEl || !fireGlEl || !canvasEl || !canvas) return;
    overlay(fireEl, canvas.size);
    overlay(fireGlEl, canvas.size);
    fire.setPlace(canvas.place(), (c, r) => canvas!.cellRect(c, r));
  }

  /** The living fighters' cells (flagged SOLID), as the light's shadows take them. */
  function fighterCells(): [number, number][] {
    const out: [number, number][] = [];
    grid.rows.forEach((row, r) => row.forEach((cell, c) => cell && cell[3] & SOLID && out.push([c, r])));
    return out;
  }

  /** The callouts' cells (flagged TOP): an overlay the light leaves alone, readable however dark the map. */
  function calloutCells(): [number, number][] {
    const out: [number, number][] = [];
    grid.rows.forEach((row, r) => row.forEach((cell, c) => cell && cell[3] & TOP && out.push([c, r])));
    return out;
  }

  /** The light's canvases over the map's (their size and place), showing the node's light. */
  function placeLight(): void {
    if (!light || !lightMulEl || !lightScrEl || !canvasEl || !canvas) return;
    overlay(lightMulEl, canvas.size);
    overlay(lightScrEl, canvas.size);
    const cols = grid.rows.reduce((most, row) => Math.max(most, row.length), 0);
    light.set(layered && !idle ? lightData : null, {
      cols,
      rows: grid.rows.length,
      place: canvas.place(),
      rect: (c, r) => canvas!.cellRect(c, r),
      size: canvas.size,
      fighters: fighterCells,
      unshaded: calloutCells,
    });
  }

  /** The fog's canvas over the map's (its size and place), showing the node's fog. */
  function placeFog(): void {
    placeFire();
    placeLight();
    if (!fog || !fogEl || !canvasEl || !canvas) return;
    overlay(fogEl, canvas.size);
    const cols = grid.rows.reduce((most, row) => Math.max(most, row.length), 0);
    const around = living.map(([c, r]) => [c, r] as [number, number]);
    fog.set(layered && !idle ? fogData : null, around, { ...canvas.place(), cols, rows: grid.rows.length });
  }

  /** The side overlay's canvas over every other (its size and place), drawn from the cells just painted: the sides
   * when the node says so, the controls and the paths' lines always (side-overlay). */
  function drawSide(): void {
    if (!side || !sideEl || !canvasEl || !canvas) return;
    overlay(sideEl, canvas.size);
    if (idle) {
      sideEl.getContext("2d")?.clearRect(0, 0, sideEl.width, sideEl.height); // map-3d-motion: under the 3D view
      return;
    }
    if (!canvas.size[0] || !canvas.size[1]) return; // not sized yet: a 0 x 0 source in drawImage() throws
    const mc = canvas;
    side.draw(
      {
        on: layered && sideOn,
        living,
        figures: figureList,
        icons: iconShapes,
        baselines,
        grid,
        tilts: mc.tilts,
        turns: lying.keyAngles(performance.now()),
        source: layered ? canvasEl : null,
        paths: layered ? (mc.ground?.paths ?? null) : null,
      },
      { at: mc.place(), rect: (c, r) => mc.cellRect(c, r), font: mc.glyphFont, ascent: mc.ascent, dpr: metrics.dpr },
    );
  }

  /** drawSide() once the paint under way is done (every draw of the map's canvas asks: a frame, a young mark). */
  function sideSoon(): void {
    if (sideQueued) return;
    sideQueued = true;
    queueMicrotask(() => {
      sideQueued = false;
      if (!gone) measure("sides", drawSide);
    });
  }

  /** The page's metrics at the map's zoom (a character's box and the font, `zoom` times bigger). */
  function zoomed(): typeof metrics {
    if (zoom === 1) return metrics;
    const z = zoom;
    return { ...metrics, cw: metrics.cw * z, lh: metrics.lh * z, ascent: metrics.ascent * z, fontSize: metrics.fontSize * z };
  }

  /** The canvas at its size and place now, painted (`soon`: once every change of this update is in, painted once). */
  function drawAll(soon = false): void {
    if (!canvas || !canvasEl) return;
    const w = autoW ? Math.max(frame[0], needW) : frame[0];
    const h = autoH ? Math.max(frame[1], needH) : frame[1];
    canvas.setup(zoomed(), Math.ceil(w / zoom), Math.ceil(h / zoom), [offX, offY], bg, cw);
    untrack(() => {
      if (soon) invalidate(null);
      else repaint();
      placeFog();
      placeGuides();
    });
  }

  $effect(() => {
    if (!canvasEl) return;
    canvas = new PausableCanvas(canvasEl);
    canvas.onDrawn = sideSoon; // side-overlay: the overlay follows every paint (a frame, a young mark, a patch)
    player = new Player(
      (cells) => {
        keepCells(box, cells); // the node's cells follow the frames: drawn again from them (a resize), the same
        measure("cells", () => canvas?.drawCells(grid, grid.apply(cells)));
        light?.poke(); // a fighter's shadow moved
        map3d?.cells(cells);
      },
      (fn) => requestAnimationFrame(fn),
      framePainted,
      (ops) => measure("frame ops", () => applyOps(ops)),
      (effects, start) => {
        if (idle && map3d) return map3d.effects(effects, start); // map-3d-motion: the 3D view's own layers
        placeFire();
        fire?.start(effects, start);
        bursts?.start(effects as unknown as BurstEffect[], start); // gore-effects: a crack, dust
        acid?.start(effects as unknown as AcidEffect[], start); // acid-splash: a spray, a burn
        shots?.start(effects as unknown as ShotEffect[], start); // web-shot-lines: what flies
      },
      () => {
        fire?.drop();
        bursts?.drop();
        acid?.drop();
        shots?.drop();
        map3d?.dropEffects();
      },
      () => performance.now(),
      () => {
        // the frames played to their end, or ended by a view, a new play, the map gone: the server ends the motion now
        if (playing !== null) send({ type: "played", id: mine, motion: playing } satisfies PlayedMessage);
        playing = null;
      },
      { late: frameLate, stall: stalled, cut: motionCut },
    );
    const mine = id;
    let playing: number | null = null; // the motion number of the `play` the player plays
    maps.set(mine, {
      play: (frames: PlayFrame[], after: CellPatch[], effects?: FireEffect[], motion?: number, speed?: number) => {
        endMorph(); // a turn mid-transition: played where the transition was going
        motionStarted(`${mine}: ${frames.length} frames${effects?.length ? `, ${effects.length} fire` : ""}`, frames.reduce((s, f) => s + f.ms, 0));
        map3d?.play(mine, frames); // map-3d-motion: the cards move with the frames
        player?.play(frames, after, layered ? (effects ?? []) : [], speed ?? 1);
        playing = motion ?? null;
      },
      settle: (reason, key) => {
        if (!(reason === "key" && key && key === untrack(() => viewKey))) endMorph(); // the view key turns it back
        player?.finish(reason);
      },
    });
    box.onCells = (cells) => mapMotion.cells(cells);
    box.onFloor = (cells) => map3d?.floor(cells);
    const own = player;
    return () => {
      if (maps.get(mine)?.settle) maps.delete(mine);
      box.onCells = null;
      box.onFloor = null;
      own.finish("stale"); // the map gone mid-motion (a `replace`): reported played, never waited out
    };
  });

  $effect(() => {
    if (!fireEl || !fireGlEl) return;
    const layer = new FireLayer(fireEl, make, undefined, fireGlEl);
    layer.clock = effectClock;
    layer.onBurn = (effects, t0) => light?.addEffects(effects, t0); // the flames light the map while they burn
    fire = layer;
    return () => {
      layer.setStanding([], 0); // its clock stops with nothing left to burn
      layer.drop();
      layer.release();
      fire = null;
    };
  });

  // the flights (web-shot-lines): a canvas of their own over the map's, cleared when the map goes
  $effect(() => {
    if (!shotEl) return;
    const layer = new ShotLayer(shotEl);
    layer.clock = effectClock;
    shots = layer;
    untrack(placeFire);
    return () => {
      layer.drop();
      shots = null;
    };
  });

  // the gore bursts (gore-effects): a canvas of their own over the map's, cleared when the map goes
  $effect(() => {
    if (!burstEl) return;
    const layer = new BurstLayer(burstEl);
    layer.clock = effectClock;
    bursts = layer;
    untrack(placeFire);
    return () => {
      layer.drop();
      bursts = null;
    };
  });

  // the acid's sprays and burns (acid-splash): a canvas of their own over the map's, cleared when the map goes
  $effect(() => {
    if (!acidEl) return;
    const layer = new AcidLayer(acidEl);
    layer.clock = effectClock;
    acid = layer;
    untrack(placeFire);
    return () => {
      layer.drop();
      acid = null;
    };
  });

  // the light: a layer whose WebGL2 context is made when the node first has `light`, given back when the map goes
  $effect(() => {
    if (!lightMulEl || !lightScrEl) return;
    const layer = new LightLayer(lightMulEl, lightScrEl);
    layer.effectClock = effectClock;
    light = layer;
    untrack(placeLight);
    return () => {
      layer.release();
      light = null;
    };
  });

  // the side overlay (side-overlay): its canvas over every other, cleared when the map goes
  $effect(() => {
    if (!sideEl) return;
    side = new SideOverlay(sideEl, make);
    untrack(sideSoon);
    return () => {
      side = null;
    };
  });

  // the overlay's own inputs: drawn again when the flag, the fighters or the mode change
  $effect(() => {
    void [sideOn, living, figureList, iconShapes, baselines, layered, idle];
    untrack(sideSoon);
  });

  // the node's light and the mode: shown again
  $effect(() => {
    void [lightData, layered, idle];
    untrack(placeLight);
  });

  // map-3d-motion: the flat map paints nothing while the 3D view shows, and is painted whole on the way back
  $effect(() => {
    const on = idle;
    untrack(() => {
      if (!canvas) return;
      canvas.paused = on;
      if (!on) drawAll();
    });
  });

  // the cells whose tile burns: their flames for as long as the node shows them (standing-flames)
  $effect(() => {
    const cells = flameCells;
    const on = layered && !idle;
    void fireEl;
    untrack(() => {
      placeFire();
      fire?.setStanding(on ? cells : [], performance.now());
    });
  });

  $effect(() => {
    if (!fogEl) return;
    const layer = new FogLayer(fogEl, make);
    layer.glows = (now) => [...ground.glows(now), ...(fire?.glows(now) ?? [])]; // a fresh burst, the flames: lit fog
    fog = layer;
    return () => {
      gone = true;
      ground.release();
      liquidClock.stop();
      layer.stop();
      fog = null;
    };
  });

  // the cells whole (a view, a new shape) and the frame's size: drawn again; a motion playing goes on (motion.ts)
  $effect(() => {
    const whole = cells;
    void [offX, offY, cw, bg, frame, autoW, autoH, zoom];
    mapMotion.whole(whole);
  });

  // the marks: a new list (a fresh mark the node never drew is an arrival, animated), the raised cells, the tileset's look
  $effect(() => {
    const list = marks;
    const from = freshFrom;
    const round = roundNow;
    const style = markStyle;
    const wetCells = liquidField;
    const puddles = wetField;
    const spills = spillsField;
    const scene = sceneOf(layered && goreOn, raised, flameCells, coldCells, wetCells?.water ?? [], overkillOn); // gore-effects
    void [raised, layered];
    untrack(() => {
      ground.setLiquid(layered ? wetCells : null); // no mark settles on a liquid (liquid-surfaces)
      // wet-surfaces: the puddles' film, the marks cut along it and treated on it (a new one: the whole map again)
      if (ground.setWet(layered ? puddles : null, raised)) invalidate(null);
      // acid-splash: the acid's film (a change crossfades: the whole map again, then its box while it fizzes)
      if (ground.setAcid(layered ? spills : null, puddles, raised, performance.now())) invalidate(null);
      ground.setGore(scene);
      timings.arrivals += ground.update(list, style, performance.now(), from, round);
      invalidate(ground.dirty()); // the marks added or gone (a pan, a new style: the whole map)
      // a cover's stain changed (a new `stain` mark, a round aging it, the flag): its glyph drawn again
      const covers = JSON.stringify(layered && goreOn ? [...coverStains(list, round)] : []);
      if (covers !== coverSig) {
        coverSig = covers;
        invalidate(null);
      }
      animate();
    });
  });

  // the lying labels: a fighter the node drew standing tips over, one getting up turns back (a fighter lying at the
  // first draw, or coming into the window lying, is drawn lying at once)
  $effect(() => {
    const down = lyingList;
    const up = living;
    void layered;
    untrack(() => {
      const cols = grid.rows.reduce((most, row) => Math.max(most, row.length), 0);
      const inView = (c: number, r: number) => c >= 0 && r >= 0 && c < cols && r < grid.rows.length;
      lying.update(layered ? down : [], layered ? up : [], performance.now(), inView);
      // the fighters who lay down, got up or moved while down (a figure: its footprint), and those turning now
      const figures = new Map(figureList.map((f) => [f[3], f]));
      const cell = (key: string | undefined, c: number, r: number): Box => {
        const f = key === undefined ? undefined : figures.get(key);
        return f ? figureBox(f) : [c, r, c, r];
      };
      invalidate([
        ...changedBoxes(wasDown, down, (e) => cell(e[2], e[0], e[1])),
        ...changedBoxes(wasUp, up, (e) => cell(e[2], e[0], e[1])),
        ...turningBoxes(performance.now()),
      ]);
      [wasDown, wasUp] = [down, up];
      animate();
    });
  });

  // the move previews: their cells drawn again when they change, the old ones' and the new ones' (no clock of their own)
  $effect(() => {
    const now = pathList;
    void [pathColours, layered];
    untrack(() => {
      invalidate(changedBoxes(wasPaths, now, pathBox));
      wasPaths = now;
    });
  });
  // a style or a mode change: the whole map
  $effect(() => {
    void [pathColours, iconShapes, baselines, layered];
    untrack(() => invalidate(null));
  });

  // the figures: their footprints drawn again when they change, where they were and where they are (a frame of a
  // motion moves one; a lying one turns on the labels' clock)
  $effect(() => {
    const now = figureList;
    untrack(() => {
      invalidate(changedBoxes(wasFigures, now, figureBox));
      wasFigures = now;
    });
  });

  // the guides: drawn again when they are turned on or off, or the figures move
  $effect(() => {
    void [guided, figureList, baselines];
    untrack(placeGuides);
  });

  // the fog: its density and colour, the fighters it thins round
  $effect(() => {
    void [fogData, living, layered, idle];
    untrack(placeFog);
  });

  // a zoom changes the device pixels a cell takes (not always the cells): the canvas drawn again at the new ratio
  $effect(() => {
    let ratio = window.devicePixelRatio || 1;
    const zoomed = () => {
      const now = window.devicePixelRatio || 1;
      if (now === ratio) return;
      ratio = now;
      metrics.dpr = now;
      drawAll(); // the frame on show drawn again: a motion playing goes on
    };
    window.addEventListener("resize", zoomed);
    return () => window.removeEventListener("resize", zoomed);
  });

  $effect(() => {
    if (!inner) return;
    const ro = new ResizeObserver(() => {
      if (!inner) return;
      const now = cellsOf(inner);
      if (now[0] !== frame[0] || now[1] !== frame[1]) frame = now;
    });
    ro.observe(inner);
    return () => ro.disconnect();
  });

  function at(ev: MouseEvent): [number, number] {
    const r = inner!.getBoundingClientRect();
    const m = zoomed(); // the place on the map's text, whose characters are drawn at the zoom
    return [Math.floor((ev.clientX - r.left) / m.cw), Math.floor((ev.clientY - r.top) / m.lh)];
  }

  let lastMove = "";
  function mouse(action: string, ev: MouseEvent): void {
    if (!inner) return;
    const [x, y] = at(ev);
    if (action === "move") {
      const key = `${x},${y}`;
      if (key === lastMove) return;
      lastMove = key;
    }
    send({ type: "map", id: n.id, action, x, y, button: ev.button, ...modifiers(ev) });
  }

  /** The 3D view's mouse (web-map-3d): its cell sent as the place on the map's text of that cell's first character. */
  function mouse3d(action: string, ev: MouseEvent, cell: [number, number]): void {
    const [x, y] = textPlace(cell, [offX, offY], cw);
    if (action === "move" && panEnd) return; // no hover while the middle button pans
    if (action === "down") settleMaps("press"); // the server ends the motions before it answers a press
    send({ type: "map", id: n.id, action, x, y, button: ev.button, ...modifiers(ev) });
  }

  /** The wheel does nothing over a map (the middle button's drag pans, and turning it by accident got in its way),
   * nor does it scroll or zoom the page (ctrl+wheel, a trackpad's pinch). */
  function noWheel(ev: WheelEvent): void {
    ev.preventDefault();
    ev.stopPropagation();
  }

  // the middle button held and dragged pans the window, cell by cell (never a press, a click, a zone or a hover):
  // one pan at a time, the moves meanwhile added up into the next (a frame per cell queued fell behind the mouse).
  // The slide stays until the pan's own answer is in, however late: given up on, the map went back and forth
  let grab3d = false; // the drag under way is the 3D view's
  const panSender = new PanSender((dx, dy, done) => request({ type: "map", id: n.id, action: "pan", dx, dy }, done));
  const dragPan = new DragPan(
    () => {
      if (grab3d) return [1, 1]; // web-map-3d: the drag's places are the floor's points, in cells
      const m = zoomed();
      return [m.cw * cw, m.lh];
    },
    (dx, dy) => panSender.pan(dx, dy),
  );

  // between two frames the drawn map slides with the mouse (its canvases shifted, the box clipping them), so it
  // follows the drag to the pixel; a frame moving the window takes the slide back by as much. After the release the
  // slide goes once the last pan's frame is in.
  // web-map-3d: in the 3D view the window is what its camera looks at: it moves instead, the whole level is drawn
  const win = $derived((n.win as [number, number] | undefined) ?? null);
  let sliding = false;
  function slide(): void {
    if (!inner) return;
    if (idle) {
      const [c, r] = sliding && grab3d ? dragPan.slide(win) : [0, 0]; // web-map-3d: the camera moves instead
      map3d?.hold([-c || 0, -r || 0], !!panEnd && grab3d);
    }
    const [x, y] = sliding && !idle && !grab3d ? dragPan.slide(win) : [0, 0];
    const to = x || y ? `${x}px ${y}px` : "";
    for (const c of inner.querySelectorAll("canvas")) c.style.translate = to;
  }
  panSender.onIdle = () => {
    if (panEnd || !sliding) return;
    sliding = false;
    slide();
  };
  $effect(() => {
    void win; // a frame with the window moved: the slide less what it moved
    untrack(slide);
  });

  // the drag lasts while the middle button is held: its release anywhere ends it (listened to in the capture phase,
  // as the canvas stops its own mouseup), and so does a move without it held (a release the page never saw: outside
  // the window, an alt+tab) or the window losing focus
  const MIDDLE = 4; // MouseEvent.buttons' bit for the middle button
  let panEnd: (() => void) | null = null;

  function panStart(ev: MouseEvent): void {
    ev.preventDefault(); // the browser's autoscroll
    panEnd?.();
    grab3d = idle && !!map3d?.groundAt(ev);
    const at = (e: MouseEvent): [number, number] => (grab3d && map3d?.groundAt(e)) || [e.clientX, e.clientY];
    dragPan.start(...at(ev), win, (n.reach as Reach | undefined) ?? null, sliding);
    sliding = true;
    const move = (e: MouseEvent) => {
      if (!(e.buttons & MIDDLE)) return end();
      dragPan.move(...at(e));
      slide();
    };
    const up = (e: MouseEvent) => {
      if (e.button === 1) end();
    };
    const end = () => {
      window.removeEventListener("mousemove", move, true);
      window.removeEventListener("mouseup", up, true);
      window.removeEventListener("blur", end);
      panEnd = null;
      dragPan.end(); // settled on the nearest cell
      if (panSender.idle) sliding = false;
      slide();
    };
    window.addEventListener("mousemove", move, true);
    window.addEventListener("mouseup", up, true);
    window.addEventListener("blur", end);
    panEnd = end;
  }

  $effect(() => () => panEnd?.()); // the map gone mid-drag
  $effect(() => {
    void idle; // the view switched mid-drag: the drag is over
    untrack(() => {
      panEnd?.();
      sliding = false;
      slide();
    });
  });

  // ---------------------------------------------------------------- the tactical transition (map-3d-tactical-transition)

  let lastLive: SceneData | null = null; // the last scene the node had (held toward the tactical view)
  let was: { on: boolean; cw: number } | null = null; // the view and the cell width before (null: the map's first node)
  let no3d = false; // the 3D view failed here (no renderer): `3` switches at once
  let still: HTMLCanvasElement | null = null;

  // a zoom step on the flat map (zoom.ts): before its canvases take the new node, their look is kept and they are
  // placed over it; drawn at the new zoom, they glide to their own place
  const zoomGlide = new ZoomGlide();
  let laid: Layout | null = null; // the flat map's layout as last drawn (null: none, or the 3D view)
  $effect.pre(() => {
    const now: Layout | null = win && !view3d ? { zoom, win, offset: [offX, offY], cw } : null;
    untrack(() => {
      const before = laid;
      laid = now;
      if (!before || !now || before.zoom === now.zoom || before.cw !== now.cw || !canvasEl || !inner || morph) return;
      const start = through(zoomGlide.now(canvasEl), placeOver(before, now, [metrics.cw, metrics.lh]));
      const layers = [...inner.querySelectorAll<HTMLCanvasElement>("canvas:not(.map3d):not(.map-zoom)")];
      const look = lookNow();
      if (!look) return;
      look.className = "map-zoom";
      zoomGlide.start(layers, look, start, [canvasEl.offsetLeft, canvasEl.offsetTop]);
    });
  });
  $effect(() => () => zoomGlide.end());

  // before the flat canvases take the new node: a switch by `3` (the cell width 2 before and after, not the map's
  // first node) starts a transition, or turns the running one back
  $effect.pre(() => {
    const on = view3d;
    const width = cw;
    const live = sceneData;
    untrack(() => {
      const before = was;
      was = { on, cw: width };
      if (before && before.on !== on) switched(on, before.cw === 2 && width === 2);
      if (live) lastLive = live;
    });
  });

  /** The view switched to 3D (`on`) or to the tactical view: a transition where it can play (`by3`: by the view key,
   * not the overview's), else at once. */
  function switched(on: boolean, by3: boolean): void {
    zoomGlide.end();
    if (!on) {
      if (!by3 || !drawing3d || !lastLive) return endedAt(null);
      held = lastLive;
      dropStill(); // the flat map paints the tactical view live from now on
      morph = "tactical";
      return;
    }
    if (!by3 || gpuOff || no3d) return endedAt(null);
    takeStill();
    held = null;
    morph = "3d";
  }

  /** The transition over (at `toward`, or dropped: null): the held scene and the still gone. */
  function endedAt(toward: Toward | null): void {
    void toward;
    morph = null;
    held = null;
    dropStill();
  }

  /** The transition at its destination now (a key, a press, a turn to play). */
  function endMorph(): void {
    const t = morph;
    if (!t) return;
    if (!map3d?.endMorph() || morph) endedAt(t); // no scene yet (or it said nothing): over all the same
  }

  /** The flat map's look as the page shows it now, on a canvas of the box's size (each layer at its place with its
   * page blend). */
  function lookNow(): HTMLCanvasElement | null {
    if (!inner) return null;
    const dpr = window.devicePixelRatio || 1;
    const box = inner.getBoundingClientRect();
    const c = document.createElement("canvas");
    c.setAttribute("aria-hidden", "true");
    [c.width, c.height] = [Math.max(1, Math.round(box.width * dpr)), Math.max(1, Math.round(box.height * dpr))];
    c.style.cssText = `position: absolute; left: 0; top: 0; width: ${box.width}px; height: ${box.height}px; pointer-events: none`;
    inner.prepend(c); // under the layers
    const at = c.getBoundingClientRect();
    const g = c.getContext("2d");
    if (!g) return c;
    g.fillStyle = bg;
    g.fillRect(0, 0, c.width, c.height);
    for (const el of inner.querySelectorAll("canvas")) {
      if (el === c || el.classList.contains("map3d") || !el.width || !el.height) continue;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") continue;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) continue;
      g.globalCompositeOperation = cs.mixBlendMode === "multiply" || cs.mixBlendMode === "screen" ? cs.mixBlendMode : "source-over";
      g.drawImage(el, (r.left - at.left) * dpr, (r.top - at.top) * dpr, r.width * dpr, r.height * dpr);
    }
    return c;
  }

  /** The flat map's look kept over its layers, under the 3D canvas, which fades in over it. Its `still` hook: the flat
   * canvas's `draws` then. */
  function takeStill(): void {
    dropStill();
    const c = canvasEl && lookNow();
    if (!c || !canvasEl) return;
    c.className = "map-still";
    c.style.zIndex = "1";
    inner!.appendChild(c);
    stillBox = rectOf(canvasEl); // the tactical view's canvas, before it takes the 3D node
    c.dataset.still = canvasEl.dataset.draws ?? "0";
    still = c;
  }

  function dropStill(): void {
    still?.remove();
    still = null;
  }

  /** The flat canvas's box in the 3D canvas's (CSS pixels: left, top, width, height): where the tactical view's
   * cells are, toward 3D where they were (the still's flat canvas: its place and size when it was taken). */
  let stillBox: [number, number, number, number] | null = null;
  function flatBox(): [number, number, number, number] | null {
    const box = inner?.querySelector("canvas.map3d")?.getBoundingClientRect();
    if (!box) return null;
    const flat = morph === "3d" && stillBox ? stillBox : canvasEl ? rectOf(canvasEl) : null;
    if (!flat) return null;
    // the page shows the flat canvas's buffer stretched between its box's edges rounded to whole CSS pixels, then to
    // device pixels (measured in Chromium at pixel ratios of 1 to 2: a top at 137.81 shows at 138); the 3D canvas
    // sits on a whole device pixel (Map3D's nudge): the box as it shows
    const d = window.devicePixelRatio || 1;
    const at = (v: number) => Math.round(Math.round(v) * d);
    const [l, t] = [at(flat[0]), at(flat[1])];
    return [(l - Math.round(box.left * d)) / d, (t - Math.round(box.top * d)) / d, (at(flat[0] + flat[2]) - l) / d, (at(flat[1] + flat[3]) - t) / d];
  }

  function rectOf(el: HTMLElement): [number, number, number, number] {
    const r = el.getBoundingClientRect();
    return [r.left, r.top, r.width, r.height];
  }

  $effect(() => () => dropStill()); // the map gone mid-transition
</script>

<Frame
  {b}
  id={n.id}
  kind="map"
  cls={n.cls ?? ""}
  title={(pane?.title as string) ?? ""}
  sub={(pane?.sub as string) ?? ""}
  measure={!!n.rs}
  tip={n.tip}
  bind:inner
>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <canvas
    bind:this={canvasEl}
    class="map"
    data-map={n.id}
    onmousedown={(ev) => {
      ev.stopPropagation();
      if (ev.button === 1) return panStart(ev);
      settleMaps("press"); // the server ends the motions before it answers a press
      mouse("down", ev);
    }}
    onmouseup={(ev) => {
      ev.stopPropagation();
      if (ev.button !== 1) mouse("up", ev);
    }}
    onmousemove={(ev) => {
      if (!panEnd && !morph) mouse("move", ev); // no hover while the middle button pans, nor mid-transition
    }}
    onmouseleave={() => {
      lastMove = "";
      send({ type: "map", id: n.id, action: "leave" });
    }}
    onwheel={noWheel}
  ></canvas>
  <canvas bind:this={fireEl} class="effects" aria-hidden="true" style="position: absolute; pointer-events: none; mix-blend-mode: screen"></canvas>
  <canvas bind:this={fireGlEl} class="effects-gl" aria-hidden="true" style="position: absolute; pointer-events: none; mix-blend-mode: screen; display: none"></canvas>
  <canvas bind:this={burstEl} class="bursts" aria-hidden="true" style="position: absolute; pointer-events: none"></canvas>
  <canvas bind:this={acidEl} class="acid" aria-hidden="true" style="position: absolute; pointer-events: none"></canvas>
  <canvas bind:this={shotEl} class="shots" aria-hidden="true" style="position: absolute; pointer-events: none"></canvas>
  <canvas bind:this={fogEl} class="fog" aria-hidden="true" style="position: absolute; pointer-events: none"></canvas>
  <canvas bind:this={lightMulEl} class="light-dark" aria-hidden="true" style="position: absolute; pointer-events: none; mix-blend-mode: multiply"></canvas>
  <canvas bind:this={lightScrEl} class="light-glow" aria-hidden="true" style="position: absolute; pointer-events: none; mix-blend-mode: screen"></canvas>
  <canvas bind:this={sideEl} class="sides" aria-hidden="true" style="position: absolute; pointer-events: none"></canvas>
  <canvas bind:this={guidesEl} class="guides" aria-hidden="true" style="position: absolute; pointer-events: none"></canvas>
  {#if view3d || morph === "tactical"}
    <Map3D
      bind:this={map3d}
      bind:drawing={drawing3d}
      data={shownScene}
      hidden={!shownScene}
      {morph}
      onMorphEnd={endedAt}
      {flatBox}
      clock={effectClock}
      motionTime={(now) => (player?.playing ? player.motionTime(now) : null)}
      onCell={mouse3d}
      onLeave={() => send({ type: "map", id: n.id, action: "leave" })}
      onPan={panStart}
      onFailed={() => {
        no3d = true;
        endedAt(null);
        send({ type: "map", id: n.id, action: "no3d" });
      }}
    />
  {/if}
</Frame>
