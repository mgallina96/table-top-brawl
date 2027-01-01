<script lang="ts" module>
  // what an absent field reads as: one value each, so a `set` of another field (a hover's tooltip) leaves the
  // deriveds below equal and draws nothing again (a fresh `[]` or `{}` per `set` repainted a layerless map whole)
  const EMPTY = [] as never[];
  const EMPTY_RECORD = {} as Record<string, never>;
  const OVER = "position: absolute; left: 0; top: 0; pointer-events: none"; // a canvas over the map's
  const MARK_STYLE = { opacity: 0.65, blood: "#6a0d0d", scorch: "#060403" };
</script>

<script lang="ts">
  // A map on a canvas inside its box (the pane's border and title are the pane's). The node holds the whole map, one
  // with levels every level as a child of its own (its cells and layers: `lv` is the one shown); what
  // shows of it is the view's (view.ts, one a map, outside this component): the window, the zoom, the cursor, taken
  // from the node's fields and moved by the keys (App.svelte, through `act`) and the middle button with no message.
  // The canvas is the window's cells; a drag gives it some more round them and slides it. The cells are as the server
  // cut them from the map's text, patched cell by cell, its motions played (player.ts); the mouse is sent as the map
  // cell under it, never the wheel (it does nothing over a map). The cursor and the callouts are the view's looks over
  // the cells, put on as they are painted (`dressing`), the rulers and the off-screen line the page's text. A node with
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
  // end, and a resize draws the frame on show again (motion.ts, steady-motion). Whether the 3D view and the sides show
  // is the page's (screen.ts, kept in `ui.fight`), for a map on the fight screen. With `view3d` (web-map-3d) its 3D
  // view (map3d/Map3D.svelte) is laid over all of it in the detail view; motions play in it too, their effects drawn
  // by its own layers, and the flat map idles meanwhile (its state kept, nothing painted: map-3d-motion). `3` plays a
  // transition between the 3D view and the tactical view (the flat map) both ways (map-3d-tactical-transition): the
  // node holds what both draw; toward the tactical view the last scene is held and the 3D view kept until it
  // has faded over the flat map (painted under it from the start), toward 3D the flat map's look is kept as a still
  // picture until the 3D view covers it.
  import { untrack } from "svelte";
  import { ZoomGlide, corner, placeOver, type Layout } from "../zoom";
  import { modifiers } from "../input";
  import { ACTOR, CELL_CHARS, CellGrid, FIGURE, LABEL, SOLID, TOP, drawGuides } from "../grid";
  import { sidesOn, type PanesNode } from "../screen";
  import { offScreen, placeCalls, viewOf, type Call, type LevelInfo, type Rect, type ViewFields, type ViewLayout, type XY } from "../view";
  import { FogLayer, type FogData } from "../fog";
  import { FireLayer, type FireEffect } from "../fire";
  import { BurstLayer, type BurstEffect } from "../bursts";
  import { AcidLayer, type AcidEffect, type SpillsField } from "../acid";
  import { ShotLayer, type ShotEffect } from "../shots";
  import { coverStains, figureStains, labelStains, stainShape } from "../bloodied";
  import { sceneOf } from "../gore";
  import { COVER } from "../map3d/cardsoil";
  import { SLIP, TEARING, type Rip } from "../map3d/tears";
  import { LightLayer, type LightData } from "../light";
  import { boxCells, changedBoxes, figureBox, pathBox } from "../dirty";
  import { measure, motionStarted } from "../perf";
  import { Ground, YOUNG_FRAME_MS, type Box, type GroundMark, type LiquidCells, type MakeCanvas, type MarkStyle } from "../ground";
  import { LiquidClock, LiquidLayer, frameAt } from "../liquid";
  import type { WetField } from "../wet";
  import { Lying, type LivingEntry, type LyingEntry } from "../lying";
  import { drawPaths, type PathColours, type PathEntry } from "../paths";
  import { drawFigures, startCells, type FigureEntry, type IconShape } from "../icons";
  import { CONTROL, SideOverlay } from "../sideoverlay";
  import { metrics, send, sendCursor } from "../net";
  import { MapMotion } from "../motion";
  import { Player } from "../player";
  import { around as boxRound, FallWait, focusAt, LEAD_MS, RELEASE_MS, withLead } from "../follow";
  import type { Cell, CellPatch, Node as ServerNode, PlayedMessage, PlayFrame, PlayMessage } from "../protocol";
  import { cellsOf } from "../sizes";
  import { applyOps, around, keepCells, stale, titled, titleOf, ui, type NodeBox } from "../store.svelte";
  import { box as layoutBox, rulesOf } from "../style";
  import { hex, inkHex } from "../colour";
  import { framePainted, frameLate, motionCut, stalled, timings } from "../timing";
  import { maps, page, settleMaps } from "../maps";
  import Frame from "./Frame.svelte";
  import Map3D from "../map3d/Map3D.svelte";
  import type { Portrait } from "../map3d/cards";
  import { cause, Hand } from "../map3d/hand";
  import { Twitches, type TwitchEntry } from "../map3d/twitch";
  import type { FallEntry, LostEntry } from "../map3d/ragdoll";
  import { PausableCanvas } from "../map3d/idle";
  import type { Toward } from "../map3d/morph";
  import { HOVER_INK } from "../map3d/scene";
  import { gpuOff } from "../gpu";
  import type { CallEntry, SceneData, Sight, StackData } from "../map3d/scene";
  import type { LevelSmears } from "../map3d/smears";
  import type { Solids } from "../map3d/solids";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0, pane }: KitProps = $props();

  const n = $derived(box.n);
  // the level shown (view.ts says which): its own box on a map with levels, the map's on another
  let moved = $state(0); // counts the view's changes
  const view = $derived(viewOf(n.id, (n.map_id as string | undefined) ?? ""));
  const at = $derived.by<NodeBox>(() => {
    void moved;
    return box.kids[Math.min(view.level, box.kids.length - 1)] ?? box;
  });
  const lv = $derived(at.n);
  const leveled = $derived(box.kids.length > 0);
  // the fight screen's switches (screen.ts), for a map in its panes; the pane it is in not shown: at rest
  const panes = $derived(around(box, "Panes")?.n as PanesNode | undefined);
  const shows = $derived(panes && ui.fight?.key === panes.fight ? ui.fight.state : null);
  const holder = $derived(around(box, "Pane"));
  const away = $derived(!!holder?.hidden);
  const focus = $derived(ui.focus === n.id);
  const rules = $derived(rulesOf(n, { focus, within: focus, pane }));
  const b = $derived(layoutBox(rules, { ...parent, collapse }, ink, "map"));
  // what the canvas draws, as values: a `set` of another field (a tooltip) leaves them equal, so nothing is drawn
  // again and a motion playing goes on
  const id = $derived(n.id);
  const levelId = $derived(lv.id); // an effect that reads `lv.id` itself runs on every `set`: the node is a new object
  const cells = $derived((lv.cells as Cell[][]) ?? EMPTY);
  const bg = $derived(hex(b.ink.bg));
  const autoW = $derived(rules.width === "auto");
  const autoH = $derived(rules.height === "auto");
  // the ground layers: each field one raw value, swapped by a `set` (a motion's patch holds `ground` back)
  const layered = $derived(Array.isArray(lv.ground));
  const marks = $derived((lv.ground as GroundMark[] | undefined) ?? EMPTY);
  // stacking-marks: the node's round (the blood's age is measured against it) and the first mark the change shown made
  const roundNow = $derived(typeof lv.round === "number" ? lv.round : 0);
  // ... none on a level the player just turned to: its marks have been there
  let turnedTo: [string, GroundMark[], boolean] | null = null;
  const freshFrom = $derived.by(() => {
    const [on, list] = [lv.id, marks];
    if (turnedTo?.[0] !== on) turnedTo = [on, list, turnedTo !== null];
    if (turnedTo[2] && turnedTo[1] === list) return list.length;
    return typeof lv.fresh_from === "number" ? lv.fresh_from : list.length;
  });
  const raised = $derived((lv.raised as [number, number][] | undefined) ?? EMPTY);
  const living = $derived((lv.living as LivingEntry[] | undefined) ?? EMPTY);
  const lyingList = $derived((lv.lying as LyingEntry[] | undefined) ?? EMPTY);
  const fogData = $derived((lv.fog as FogData | null | undefined) ?? null);
  const markStyle = $derived((lv.mark_style as MarkStyle | undefined) ?? MARK_STYLE);
  const pathList = $derived((lv.paths as PathEntry[] | undefined) ?? EMPTY);
  const pathColours = $derived((lv.mark_style as { paths?: PathColours } | undefined)?.paths);
  const figureList = $derived((lv.figures as FigureEntry[] | undefined) ?? EMPTY);
  const iconShapes = $derived((lv.icons as Record<string, IconShape[]> | undefined) ?? EMPTY_RECORD);
  const baselines = $derived((lv.baselines as Record<string, number> | undefined) ?? EMPTY_RECORD);
  const guided = $derived(!!n.guides);
  const flameCells = $derived((lv.flames as [number, number][] | undefined) ?? EMPTY);
  const liquidField = $derived((lv.liquid as LiquidCells | undefined) ?? null);
  const waterCells = $derived(new Set((liquidField?.water ?? []).map(([c, r]) => `${c},${r}`)));
  const wetField = $derived((lv.wet as WetField | undefined) ?? null); // wet-surfaces: the puddles' still film
  const spillsField = $derived((lv.spills as SpillsField | undefined) ?? null); // acid-splash: the acid's film
  const lightData = $derived((lv.light as LightData | undefined) ?? null);
  // gore-effects: the flag (missing, an old server: off) and the cells where blood dries slowly
  const goreOn = $derived(lv.gore === true);
  const overkillOn = $derived(lv.gore_overkill === true); // overkill-unbound: its effects' raised caps
  // side-overlay: every living fighter's side drawn above every layer (the page's key, or a pick under way)
  const sideOn = $derived(sidesOn(n.picking, shows));
  const coldCells = $derived((lv.cold as [number, number][] | undefined) ?? EMPTY);
  // web-map-3d: the 3D view, its floor and its standing cells
  const view3d = $derived(!!shows?.view3d && layered && Array.isArray(lv.floor));
  /** A level's node as the scene takes it (null: its cells haven't come). */
  function levelScene(l: ServerNode, fresh: number): SceneData | null {
    if (!Array.isArray(l.floor) || !l.solids || !l.cells) return null;
    const ground = (l.ground as GroundMark[] | undefined) ?? EMPTY;
    return {
      cells: l.cells as Cell[][],
      floor: l.floor as Cell[][],
      solids: l.solids as Solids,
      living: (l.living as LivingEntry[] | undefined) ?? EMPTY,
      lying: (l.lying as LyingEntry[] | undefined) ?? EMPTY,
      covered: (l.covered as LyingEntry[] | undefined) ?? EMPTY,
      figures: (l.figures as FigureEntry[] | undefined) ?? EMPTY,
      calls: (l.calls as CallEntry[] | undefined) ?? EMPTY,
      upright: (l.upright as string[] | undefined) ?? EMPTY,
      icons: (l.icons as Record<string, IconShape[]> | undefined) ?? EMPTY_RECORD,
      portraits: (l.portraits as Record<string, Portrait> | undefined) ?? EMPTY_RECORD,
      portraitOf: (l.portrait_of as Record<string, string> | undefined) ?? EMPTY_RECORD,
      falls: (l.falls as Record<string, FallEntry> | undefined) ?? EMPTY_RECORD,
      lost: (l.lost as Record<string, LostEntry> | undefined) ?? EMPTY_RECORD,
      twitches: (l.twitches as Record<string, TwitchEntry> | undefined) ?? EMPTY_RECORD,
      rips: (l.rips as Record<string, Rip[]> | undefined) ?? EMPTY_RECORD,
      tearing: typeof l.tearing === "number" ? l.tearing : TEARING,
      shoesSlip: typeof l.shoes_slip === "number" ? l.shoes_slip : SLIP,
      light: (l.light as LightData | undefined) ?? null,
      fog: (l.fog as FogData | null | undefined) ?? null,
      ground,
      markStyle: (l.mark_style as MarkStyle | undefined) ?? MARK_STYLE,
      freshFrom: l.id === lv.id ? fresh : typeof l.fresh_from === "number" ? l.fresh_from : ground.length,
      round: typeof l.round === "number" ? l.round : 0,
      raised: (l.raised as [number, number][] | undefined) ?? EMPTY,
      liquid: (l.liquid as LiquidCells | undefined) ?? null,
      wet: (l.wet as WetField | undefined) ?? null,
      spills: (l.spills as SpillsField | undefined) ?? null,
      paths: (l.paths as PathEntry[] | undefined) ?? EMPTY,
      pathColours: (l.mark_style as { paths?: PathColours } | undefined)?.paths,
      flames: (l.flames as [number, number][] | undefined) ?? EMPTY,
      cold: (l.cold as [number, number][] | undefined) ?? EMPTY,
      gore: l.gore === true,
      overkill: l.gore_overkill === true,
      mostCovered: typeof l.gore_most_covered === "number" ? l.gore_most_covered : COVER[0],
      spareFace: typeof l.gore_spare_face === "number" ? l.gore_spare_face : COVER[1],
      sideOverlay: layered && sideOn,
      bg,
    };
  }
  // the levels' scenes as last made (map-3d-levels): one whose fields are all the same stays the same object, so a
  // `set` on one level (or of a tooltip) has the scene look at that level alone
  const scenes = new Map<string, SceneData>();
  function keptScene(l: ServerNode, fresh: number): SceneData | null {
    const now = levelScene(l, fresh);
    const had = scenes.get(l.id);
    if (now && had && (Object.keys(now) as (keyof SceneData)[]).every((k) => now[k] === had[k])) return had;
    if (now) scenes.set(l.id, now);
    return now;
  }
  const sceneData = $derived.by<StackData | null>(() => {
    if (!view3d || !lv.solids) return null;
    const nodes = leveled ? box.kids.map((k) => k.n) : [n];
    return { levels: nodes.map((l, z) => ({ id: l.id, z, data: keptScene(l, freshFrom) })), shown: Math.max(0, nodes.findIndex((l) => l.id === lv.id)) };
  });
  let map3d: Map3D | undefined = $state();
  let drawing3d = $state(false); // the 3D view draws (a WebGL2 renderer was made)
  let no3d = $state(false); // the 3D view failed here (no renderer): the flat map shows, `v` switches at once
  // map-3d-tactical-transition: the transition playing (its way), the scene held toward the tactical view, the view
  // switch's key (it turns a transition back instead of ending it)
  let morph = $state<Toward | null>(null);
  let held = $state.raw<StackData | null>(null);
  const shownScene = $derived(sceneData ?? (morph === "tactical" ? held : null));
  // map-3d-motion: the flat map idle while the 3D view shows (its canvases not painted; painted at once on the way back)
  const idle = $derived(away || (view3d && !!sceneData && drawing3d));

  // map-3d-drag: the grab mode, and what it moved: kept here, as the scene goes with each switch to the tactical view
  const grabbing = $derived(!!shows?.grab && view3d && !no3d);
  const hand = new Hand();
  const twitches = new Twitches(); // map-3d-ragdoll: how the bodies' own movements have them, kept as long
  let smears = $state.raw<LevelSmears | null>(null); // the shown level's, and the change of them the flat map is to show
  let smearsRev = $state(0);
  $effect.pre(() => {
    const nodes = leveled ? box.kids.map((k) => k.n) : [n];
    const known = nodes.map((l) => (l.cells ? { falls: (l.falls ?? EMPTY_RECORD) as Record<string, FallEntry>, lost: (l.lost ?? EMPTY_RECORD) as Record<string, LostEntry> } : null));
    hand.forget((key, z) => {
      const on = known[z];
      return on ? cause(on.falls[key], on.lost[key]) : undefined;
    });
    if (known.every((l) => l)) twitches.keep(new Set(known.flatMap((l) => Object.keys(l!.falls)))); // up again in the tactical view
    // map-3d-smears: what the bodies bleed on and wipe up, a level at a time; the flat map shows it too
    nodes.forEach((l, z) => {
      if (!l.cells || !l.solids) return;
      const list = <T,>(v: unknown): T[] => (v as T[] | undefined) ?? EMPTY;
      hand.smears.level(z).set({
        solids: l.solids as Solids,
        ground: list<GroundMark>(l.ground),
        markStyle: (l.mark_style as MarkStyle | undefined) ?? MARK_STYLE,
        round: typeof l.round === "number" ? l.round : 0,
        gore: l.gore === true,
        overkill: l.gore_overkill === true,
        raised: list<XY>(l.raised),
        flames: list<XY>(l.flames),
        cold: list<XY>(l.cold),
        liquid: (l.liquid as LiquidCells | undefined) ?? null,
        wet: (l.wet as WetField | undefined) ?? null,
      });
    });
    smears = hand.smears.level(Math.max(0, nodes.findIndex((l) => l.id === lv.id)));
    smearsRev = smears.rev; // a death undone, what stood there gone, another level
  });

  let inner: HTMLElement | undefined = $state();
  let stage: HTMLElement | undefined = $state(); // the map's room: the box, less the off-screen line
  let clip: HTMLElement | undefined = $state(); // the window's cells
  let layers: HTMLElement | undefined = $state(); // every canvas, slid by a drag
  let canvasEl: HTMLCanvasElement | undefined = $state();
  let frame = $state<[number, number]>([0, 0]);

  // ---------------------------------------------------------------- the view (view.ts)

  const lineOff = $derived(n.offscreen === true);
  const infoOf = (l: ServerNode): LevelInfo => {
    const rows = (l.cells as Cell[][] | undefined) ?? EMPTY;
    const size = (l.size as XY | undefined) ?? [rows.reduce((w, row) => Math.max(w, row.length), 0), rows.length];
    return { z: (l.z as number | undefined) ?? 0, name: (l.name as string | undefined) ?? "", size, origin: (l.origin as XY | undefined) ?? [0, 0], ready: !!l.cells };
  };
  const levels = $derived((leveled ? box.kids.map((k) => k.n) : [n]).map(infoOf));
  const here = $derived((void moved, levels[Math.min(view.level, levels.length - 1)] ?? levels[0]));
  const fields = $derived<ViewFields>({
    levels,
    shade: (n.shade as "all" | XY[] | undefined) ?? (EMPTY as XY[]),
    home: (n.home as XY | null | undefined) ?? null,
    actor: (n.actor as XY | null | undefined) ?? null,
    name: (n.name as string | undefined) ?? "",
    jumps: (n.jumps as XY[] | undefined) ?? (EMPTY as XY[]),
    // an answer from before the page moved the focus says nothing of the cursor
    cursor: panes && stale() ? undefined : ((n.cursor as [number, number, number] | null | undefined) ?? null),
    look: (n.look as [number, number, number, string] | null | undefined) ?? null,
    opens: n.opens === "grow" && !untrack(() => view3d) ? "" : ((n.opens as string | undefined) ?? ""), // a small map grows only opening in 3D
    fixed: n.fixed_zoom ? ((n.zoom as number | undefined) ?? 1) : null,
    rulers: n.rulers === true,
    loose: view3d && !gpuOff && !no3d,
  });
  $effect.pre(() => {
    const [v, f] = [view, fields];
    untrack(() => {
      v.hooks = {
        changed: () => moved++,
        cursorMoved: ([x, y]) => sendCursor({ type: "map", id, action: "cursor", x, y }),
        levelShown: (level, at) => sendCursor({ type: "map", id, action: "cursor", ...(at && { x: at[0], y: at[1] }), level, look: 1 }),
        notice: (text, severity) => page.note(text, severity),
      };
      v.take(f);
    });
  });
  $effect.pre(() => {
    const [v, [chars, lines], w, h] = [view, frame, autoW, autoH];
    const room = lines - (lineOff ? 1 : 0);
    untrack(() => v.resize(chars, room, w, h));
  });
  // as text, so an unchanged layout leaves everything drawn from it alone
  const layKey = $derived((void moved, JSON.stringify([view.layout(), view.dragging])));
  const lay = $derived((JSON.parse(layKey) as [ViewLayout, boolean])[0]);
  const dragging = $derived((JSON.parse(layKey) as [ViewLayout, boolean])[1]);
  const zoom = $derived(lay.zoom);
  // the cells on the canvas: the window's, with SPARE more round them while a drag slides it (drawn again only when it
  // runs out of them)
  const SPARE = 6;
  let regionNow: Rect = [0, 0, 1, 1];
  const regionKey = $derived.by(() => {
    const [x, y, cols, rows] = lay.win;
    const [w, h] = here.size;
    const [x1, y1] = [Math.ceil(x + cols), Math.ceil(y + rows)];
    if (!dragging || view3d) regionNow = [Math.round(x), Math.round(y), cols, rows];
    else {
      const [rx, ry, rc, rr] = regionNow;
      if (x < rx || y < ry || x1 > rx + rc || y1 > ry + rr) {
        const [a, b] = [Math.max(0, Math.floor(x) - SPARE), Math.max(0, Math.floor(y) - SPARE)];
        regionNow = [a, b, Math.min(w, x1 + SPARE) - a, Math.min(h, y1 + SPARE) - b];
      }
    }
    return regionNow.join();
  });
  const region = $derived(regionKey.split(",").map(Number) as Rect);
  /** A place on the page's own pixels, so the canvases are never resampled. */
  const px = (v: number) => Math.round(v * metrics.dpr) / metrics.dpr;
  const place = $derived.by(() => {
    const [w, h] = [CELL_CHARS * metrics.cw * zoom, metrics.lh * zoom];
    return {
      left: px(lay.tactical[0] * metrics.cw * zoom),
      top: px(lay.tactical[1] * h),
      width: lay.win[2] * w,
      height: lay.win[3] * h,
      dx: px((region[0] - lay.win[0]) * w),
      dy: px((region[1] - lay.win[1]) * h),
      w,
      h,
    };
  });
  // an `auto` side is the map's own size; the other the box's
  const stageCss = $derived.by(() => {
    const r = Number(lay.ruler);
    const line = lineOff ? metrics.lh : 0;
    if (!autoW && !autoH) return `position: absolute; left: 0; top: 0; right: 0; bottom: ${line}px`;
    const w = autoW ? `${(here.size[0] + r) * place.w}px` : "100%";
    const h = autoH ? `${(here.size[1] + r) * place.h}px` : `${Math.max(0, frame[1] * metrics.lh - line)}px`;
    return `position: relative; width: ${w}; height: ${h}`;
  });
  /** The map cell's in the level's cells. */
  const inLevel = ([x, y]: XY): XY => [x - here.origin[0], y - here.origin[1]];
  /** The level a map cell is on (map-3d-levels: in 3D the mouse finds the cells of the levels below too). */
  const levelAt = ([, y]: XY): number => {
    const on = levels.findIndex((l) => y >= l.origin[1] && y < l.origin[1] + l.size[1]);
    return on < 0 ? levels.indexOf(here) : on;
  };
  const same = (a: XY | null, b: XY | null) => a === b || (!!a && !!b && a[0] === b[0] && a[1] === b[1]);

  // the view's own looks over the cells: [column, row, characters (null: the cell's own), ink, background, flags]
  type Dress = [number, number, string | null, string | null, string, number];
  const callList = $derived((lv.calls as Call[] | undefined) ?? (EMPTY as Call[]));
  const dressKey = $derived.by(() => {
    void moved;
    const out: Dress[] = [];
    const look = n.cursor_look as { bg: string; foot?: number; ghost?: string } | null | undefined;
    if (view.cursor && look) {
      const [x, y] = inLevel(view.cursor);
      const foot = look.foot ?? 1;
      for (let i = 0; i < foot * foot; i++) {
        const at: XY = [x + (i % foot), y + Math.floor(i / foot)];
        const taken = living.some((e) => e[0] === at[0] && e[1] === at[1]);
        const ghost = !i && look.ghost && !taken ? look.ghost : null;
        out.push([...at, ghost && ghost.padEnd(CELL_CHARS).slice(0, CELL_CHARS), ghost && hex(b.ink.fg), look.bg, CONTROL | (ghost ? BOLD | ITALIC : 0)]);
      }
    }
    if (!idle && callList.length) {
      const [x, y, cols, rows] = lay.win;
      for (const c of placeCalls(callList, [Math.ceil(x), Math.ceil(y), cols, rows]))
        c.chars.forEach((t, i) => out.push([c.cell[0] + i, c.cell[1], t, c.fg, c.bg, BOLD | TOP]));
    }
    return JSON.stringify(out);
  });
  const BOLD = 1;
  const ITALIC = 2;
  let dressing = new Map<string, Dress>();
  // on the actor, drawn reversed, the cursor is their label's ink, and nothing on their figure (its ink is one colour)
  const dress = (x: number, y: number, cell: Cell): Cell => {
    const d = dressing.get(`${x},${y}`);
    if (!d) return cell;
    if (d[2] === null) return cell[3] & ACTOR ? [cell[0], cell[3] & FIGURE ? cell[1] : d[4], cell[2], cell[3] | d[5]] : [cell[0], cell[1], d[4], cell[3] | d[5]];
    return [d[2], d[3]!, d[4], d[5] | (d[5] & TOP ? 0 : cell[3] & ~LABEL)];
  };
  /** The grid as it is painted, the view's looks on it (the side overlay reads the controls' cells). */
  function dressedGrid(): CellGrid {
    if (!dressing.size) return grid;
    const out = new CellGrid();
    out.rows = [...grid.rows];
    for (const [x, y] of dressing.values()) {
      const cell = grid.at(x, y);
      if (!cell) continue;
      if (out.rows[y] === grid.rows[y]) out.rows[y] = [...grid.rows[y]];
      out.rows[y][x] = dress(x, y, cell);
    }
    return out;
  }

  const cursorAt = $derived((void moved, view.cursor?.join(",") ?? "")); // the tests' hook

  // the words of the view in the pane's border, before the host's own
  const recentre = $derived((n.free_keys as Record<string, string> | undefined)?.["ctrl+home"] ? "^home" : "c"); // its key here
  const words = $derived((void moved, [...view.words(recentre), ...(shows?.sides ? ["sides"] : []), ...(grabbing ? ["grab"] : [])].join(" · ")));
  const sub = $derived([words, (pane?.sub as string) ?? ""].filter(Boolean).join(" · "));
  $effect(() => {
    const frameOf = pane ? null : holder;
    if (!frameOf) return;
    const said = words;
    const level = leveled ? here.name : "";
    untrack(() => ([frameOf.lead, frameOf.level] = [said, level]));
    return () => ([frameOf.lead, frameOf.level] = ["", ""]);
  });
  const offLine = $derived.by(() => {
    if (!lineOff) return [];
    const win = fields.loose ? lay.cam : lay.win;
    const fighters = living.map((e): [XY, string] => [[e[0], e[1]], String(e[5] ?? "")]);
    return offScreen(fighters, win, fields.actor && inLevel(fields.actor), (lv.elsewhere as [string, string, number][] | undefined) ?? [], frame[0]);
  });

  // the cell under the mouse: outlined at once, its words shown when they come, while the mouse is still on it
  let hover = $state.raw<XY | null>(null);
  const tipOf = $derived(n.tip as unknown as [number, number, string] | undefined | null);
  const tip = $derived(hover ? (tipOf && same(hover, [tipOf[0], tipOf[1]]) ? tipOf[2] : "") : undefined);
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
  /** A motion's cells painted: on the level shown, and kept for the others (the player may turn to them mid-motion). */
  function paintFrame(cells: CellPatch[], levels?: Record<string, CellPatch[]>): void {
    for (const [on, there] of Object.entries(levels ?? {})) {
      const kid = box.kids.find((k) => k.n.id === on);
      if (!kid || kid === at) continue;
      keepCells(kid, there);
    }
    const mine = levels?.[at.n.id];
    const now = mine ? [...cells, ...mine] : cells;
    keepCells(at, now); // the node's cells follow the frames: drawn again from them (a resize), the same
    measure("cells", () => canvas?.drawCells(grid, grid.apply(now)));
    light?.poke(); // a fighter's shadow moved
    for (const [on, there] of Object.entries(levels ?? {})) if (on !== at.n.id) map3d?.cells(there, on);
    map3d?.cells(now);
  }
  // the playing motion's frames and effects, for a level turned to in the middle of it
  let motionNow: { frames: PlayFrame[]; effects: FireEffect[]; start: number | null } | null = null;
  // follow-camera: the playing motion's boxes to keep in view and their frames' ms; its wait for the bodies it threw
  let following: { focus: (Rect | null)[]; ms: number[] } | null = null;
  let fallWait: FallWait | null = null;
  let releasing: ReturnType<typeof setTimeout> | undefined;
  /** The camera on what matters at this display frame of the motion (the flat map: on all of it from the start). */
  function aim(now: number): void {
    if (following && player?.playing && idle) view.frame(focusAt(following.focus, following.ms, player.motionTime(now)));
  }
  /** The motion over: the next turn's look takes the camera back, or a moment with none does. */
  function release(): void {
    following = fallWait = null;
    clearTimeout(releasing);
    const v = view;
    releasing = setTimeout(() => v.frame(null), RELEASE_MS);
  }
  $effect(() => () => clearTimeout(releasing));
  function startEffects(effects: FireEffect[], start: number): void {
    if (idle && map3d) return map3d.effects(effects, start); // map-3d-motion: the 3D view's own layers, on every level
    const on = leveled ? effects.filter((e) => (e as { level?: string }).level === at.n.id) : effects;
    if (away) return;
    placeFire();
    fire?.start(on, start);
    bursts?.start(on as unknown as BurstEffect[], start); // gore-effects: a crack, dust
    acid?.start(on as unknown as AcidEffect[], start); // acid-splash: a spray, a burn
    shots?.start(on as unknown as ShotEffect[], start); // web-shot-lines: what flies
  }
  function dropEffects(): void {
    fire?.drop();
    bursts?.drop();
    acid?.drop();
    shots?.drop();
    map3d?.dropEffects();
  }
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
    if (!layered || (ground.empty && !ground.filmed && !ground.smeared && !pathList.length && !figureList.length && !wetNow) || !w || !h) {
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
    canvas.ground = { under, over: lit ? over : null, paths: lined ? lines : null, fallen: drewDown, figures: drewUp, tops: ground.tops, liquid: liquidImage };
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

  /** Every cell painted again with the marks and the lying labels as they are now (under the 3D view nothing, not even
   * the layers composed: a pan there made them anew at every cell it crossed). */
  function repaint(): void {
    if (!canvas || canvas.paused) return;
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
    if (!canvas || canvas.paused) return;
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

  /** A canvas laid over the map's: its size (they all start at the layers' corner). */
  function overlay(el: HTMLCanvasElement, [w, h]: [number, number]): void {
    if (!canvasEl) return;
    if (el.width !== w || el.height !== h) [el.width, el.height] = [w, h];
    el.style.width = canvasEl.style.width;
    el.style.height = canvasEl.style.height;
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

  /** The callouts' cells: an overlay the light leaves alone, readable however dark the map. */
  function calloutCells(): [number, number][] {
    return [...dressing.values()].filter((d) => d[5] & TOP).map((d) => [d[0], d[1]]);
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
        grid: dressedGrid(),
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
    canvas.setup(zoomed(), region[2] * CELL_CHARS, region[3], [-region[0] * CELL_CHARS, -region[1]], bg, CELL_CHARS);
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
    canvas.dress = dress;
    canvas.onDrawn = sideSoon; // side-overlay: the overlay follows every paint (a frame, a young mark, a patch)
    player = new Player(
      paintFrame,
      (fn) => requestAnimationFrame(fn),
      (now) => {
        framePainted(now);
        aim(now);
      },
      (ops) => measure("frame ops", () => applyOps(ops)),
      (effects, start) => {
        if (motionNow) motionNow.start = start;
        startEffects(effects, start);
      },
      dropEffects,
      () => performance.now(),
      () => {
        // the frames played to their end, or ended by a view, a new play, the map gone: the server ends the motion now
        if (playing !== null) send({ type: "played", id: mine, motion: playing } satisfies PlayedMessage);
        playing = motionNow = null;
        release();
      },
      { late: frameLate, stall: stalled, cut: motionCut },
      (now) => !!fallWait?.waits(now),
    );
    const mine = id;
    let playing: number | null = null; // the motion number of the `play` the player plays
    maps.set(mine, {
      play: (frames: PlayFrame[], after: CellPatch[], effects?: FireEffect[], motion?: number, speed?: number, more?: Pick<PlayMessage, "focus" | "rest">) => {
        endMorph(); // a turn mid-transition: played where the transition was going
        const solid = idle && !!map3d;
        if (more?.rest && solid) frames = [...frames, { ms: 0, cells: [], ops: more.rest }]; // the bodies fall before the turn is over
        let focus = more?.focus ? [...more.focus, ...(frames.length > more.focus.length ? more.focus.slice(-1) : [])] : [];
        if (!solid) focus = focus.map(() => boxRound(more!.focus!)); // drawn anew at each zoom: one shot for it all
        player?.finish("stale"); // before the camera leaves for this one
        clearTimeout(releasing);
        if (focus.length && untrack(() => view).frame(focusAt(focus, frames.map((f) => f.ms), 0))) {
          [frames, effects] = withLead(frames, effects ?? [], LEAD_MS / (speed ?? 1));
          focus = [focus[0], ...focus];
        }
        motionStarted(`${mine}: ${frames.length} frames${effects?.length ? `, ${effects.length} fire` : ""}`, frames.reduce((s, f) => s + f.ms, 0));
        const shown = layered ? (effects ?? []) : [];
        map3d?.play(frames, solid ? more?.rest : []); // map-3d-motion: the cards move with the frames, and who falls to another level falls in them
        player?.play(frames, after, shown, speed ?? 1);
        motionNow = { frames, effects: player ? player.effectsNow : shown, start: null };
        playing = motion ?? null;
        following = { focus, ms: frames.map((f) => f.ms) };
        fallWait = more?.rest && solid ? new FallWait(() => !!map3d?.falling()) : null;
      },
      settle: (reason) => {
        endMorph();
        if (player?.playing) release();
        player?.finish(reason);
      },
      act: (action) => {
        endMorph(); // the view the player sees is the one that moves
        if (action.startsWith("step")) player?.finish("key"); // taking a turn; looking around leaves the motion playing
        return untrack(() => view).act(action);
      },
      focus: () => untrack(() => view).focus(),
      blur: () => untrack(() => view).blur(),
      look: (kind) => {
        const v = untrack(() => view);
        const dest = fields.home && !same(fields.home, fields.actor) ? fields.home : null; // where the actor is to go
        v.lookAt(kind === "turn" ? (v.cursor ?? dest ?? fields.actor) : (dest ?? v.cursor ?? fields.actor), kind);
      },
      in3d: () => untrack(() => view3d && !!sceneData && drawing3d && !no3d && !away),
      holding: () => !!hand.held,
      turnOver: (again) => {
        if (!again) hand.held?.rag.flip();
      },
    });
    const own = player;
    return () => {
      if (maps.get(mine)?.settle) maps.delete(mine);
      own.finish("stale"); // the map gone mid-motion (a `replace`): reported played, never waited out
    };
  });

  // the cells patched: the level's shown painted, another's (in its node already) only behind a motion's frames
  $effect(() => {
    const [shown, all] = [at, leveled ? box.kids : [box]];
    for (const b of all) {
      const on = leveled ? b.n.id : undefined;
      const other = (cells: CellPatch[]) => (player?.playing ? player.defer(cells, on) : map3d?.cells(cells, on));
      b.onCells = b === shown || !on ? (cells) => mapMotion.cells(cells, on) : other;
      b.onFloor = (cells) => map3d?.floor(cells, on);
    }
    return () => {
      for (const b of all) b.onCells = b.onFloor = null;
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
  let levelDrawn: string | null = null;
  $effect(() => {
    const [whole, on] = [cells, levelId];
    void [regionKey, bg, zoom, layKey.length && canvasEl];
    untrack(() => {
      if (levelDrawn === null || levelDrawn === on) return mapMotion.whole(whole, leveled ? on : undefined);
      mapMotion.level(whole); // another level: at once, the motion on it from here
      hover = null;
      if (!player?.playing || !motionNow || idle) return; // in 3D the scene has every level: the motion goes on
      dropEffects();
      if (motionNow.start !== null) startEffects(motionNow.effects, motionNow.start);
    });
    levelDrawn = on;
  });

  // the view's looks over the cells (the cursor, the callouts): what they left and what they cover painted again
  $effect(() => {
    const now = JSON.parse(dressKey) as Dress[];
    untrack(() => {
      const before = [...dressing.values()];
      dressing = new Map(now.map((d) => [`${d[0]},${d[1]}`, d]));
      const touched = [...before, ...now].map((d): Box => [d[0], d[1], d[0], d[1]]);
      if (touched.length) invalidate(touched);
      if ([...before, ...now].some((d) => d[5] & TOP)) placeLight();
    });
  });
  $effect(() => {
    void dressKey;
    if (!map3d || !drawing3d) return;
    const scene = map3d;
    untrack(() => {
      // the cursor may be on another level than the one shown: its cells are in that one's there (map-3d-levels)
      const own = levels[view.cursor ? levelAt(view.cursor) : levels.indexOf(here)] ?? here;
      const [dx, dy] = [here.origin[0] - own.origin[0], here.origin[1] - own.origin[1]];
      const on = leveled ? box.kids[levels.indexOf(own)]?.n.id : undefined;
      const look = dx || dy ? (x: number, y: number, cell: Cell): Cell => dress(x - dx, y - dy, cell) : dress;
      const dressedNow = (JSON.parse(dressKey) as Dress[]).filter((d) => !(d[5] & TOP)).map((d): Dress => [d[0] + dx, d[1] + dy, d[2], d[3], d[4], d[5]]);
      const list = dressedNow.map((d): XY => [d[0], d[1]]);
      const key = JSON.stringify([on, dressedNow]);
      if (key === onFloor.key) return scene.dress(look, [], on); // another level shown, the same cells dressed: nothing to draw
      if (onFloor.on !== on) scene.dress(null, onFloor.cells, onFloor.on);
      scene.dress(look, [...(onFloor.on === on ? onFloor.cells : []), ...list], on);
      onFloor = { key, on, cells: list };
    });
  });
  let onFloor: { key: string; on: string | undefined; cells: XY[] } = { key: "", on: undefined, cells: [] }; // the cells the 3D floor shows dressed
  $effect(() => {
    if (!map3d || !drawing3d) return;
    if (!hover || dragging) return map3d.outline(null);
    const [scene, [x, y]] = [map3d, hover];
    untrack(() => {
      const z = levelAt([x, y]);
      const { origin } = levels[z];
      scene.outline([x - origin[0], y - origin[1]], leveled ? box.kids[z].n.id : undefined);
    });
  });

  // map-3d-smears: what the dragged bodies laid and wiped on the level shown. While the 3D view drags them the flat map isn't
  // painted: it takes them as they are then on the way back
  $effect(() => {
    const now = smears;
    const changed = smearsRev > 0 || !!ground.smears?.rev;
    untrack(() => {
      ground.smears = now;
      if (changed) invalidate(null);
    });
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

  /** The mouse on map cell `cell` (null: on none), told to the server: a move once a cell, a leave once. */
  function mouse(action: string, ev: MouseEvent, cell: XY | null): void {
    if (action === "down") page.focus(id);
    if (action === "move") {
      if (dragging || morph || same(cell, hover)) return; // no hover while the middle button pans, nor mid-transition
      hover = cell;
      if (!cell) return send({ type: "map", id, action: "leave" });
    }
    const at = cell ? { x: cell[0], y: cell[1] } : {};
    send({ type: "map", id, action, ...at, button: ev.button, ...modifiers(ev) });
  }

  function leave(): void {
    if (hover && !hand.held) send({ type: "map", id, action: "leave" });
    hover = null;
  }

  /** The map cell under the mouse on the flat map. */
  function cellAt(ev: MouseEvent): XY | null {
    const r = stage!.getBoundingClientRect();
    return view.cellAt(ev.clientX - r.left, ev.clientY - r.top, metrics.cw, metrics.lh);
  }

  /** Whether the mouse is on the 3D view's canvas, which finds its own cell: its moves still come up through the page,
   * whose tooltip follows them (App.svelte's onMove()). */
  const on3d = (ev: MouseEvent): boolean => (ev.target as Element).classList.contains("map3d");

  /** The wheel does nothing over a map (the middle button's drag pans, and turning it by accident got in its way),
   * nor does it scroll or zoom the page (ctrl+wheel, a trackpad's pinch). */
  function noWheel(ev: WheelEvent): void {
    ev.preventDefault();
    ev.stopPropagation();
  }

  // the middle button held and dragged moves the window with the mouse, to the pixel (in 3D the floor's point pressed
  // stays under it), and tells nobody: no press, no click, no zone, no hover
  // the drag lasts while the middle button is held: its release anywhere ends it (listened to in the capture phase,
  // as the canvas stops its own mouseup), and so does a move without it held (a release the page never saw: outside
  // the window, an alt+tab) or the window losing focus
  const MIDDLE = 4; // MouseEvent.buttons' bit for the middle button
  let panEnd: (() => void) | null = null;

  function panStart(ev: MouseEvent): void {
    ev.preventDefault(); // the browser's autoscroll
    panEnd?.();
    endMorph();
    leave();
    const v = view;
    v.grab();
    const cell = [metrics.cw * CELL_CHARS * zoom, metrics.lh * zoom];
    const in3d = idle && !!map3d?.groundAt(ev);
    // the mouse's place in cells: on the flat map from the page's corner, in 3D the floor's point from the camera's
    const at = (e: MouseEvent): XY => (in3d && map3d?.groundAt(e)) || [e.clientX / cell[0], e.clientY / cell[1]];
    const from = at(ev);
    const move = (e: MouseEvent) => {
      if (!(e.buttons & MIDDLE)) return end();
      const now = at(e);
      v.drag(now[0] - from[0], now[1] - from[1]);
    };
    const up = (e: MouseEvent) => {
      if (e.button === 1) end();
    };
    const end = () => {
      window.removeEventListener("mousemove", move, true);
      window.removeEventListener("mouseup", up, true);
      window.removeEventListener("blur", end);
      panEnd = null;
      v.drop(); // settled on the nearest cell
    };
    window.addEventListener("mousemove", move, true);
    window.addEventListener("mouseup", up, true);
    window.addEventListener("blur", end);
    panEnd = end;
  }

  $effect(() => () => panEnd?.()); // the map gone mid-drag
  $effect(() => {
    void view3d; // the view switched mid-drag: the drag is over
    untrack(() => panEnd?.());
  });

  // ---------------------------------------------------------------- the tactical transition (map-3d-tactical-transition)

  let lastLive: StackData | null = null; // the last scene the node had (held toward the tactical view)
  let was: boolean | null = null; // the view before (null: the map's first node)
  let lastSight: Sight | null = null;
  // what the camera looks at: the view's window, the last one kept while the scene is held toward the tactical view
  const sight = $derived.by(() => {
    if (view3d) lastSight = { cam: lay.cam, look: lay.look, flat: lay.win, zoom: lay.zoom };
    return lastSight;
  });
  let still: HTMLCanvasElement | null = null;

  // a zoom step on the flat map (zoom.ts): before its canvases take the new node, their look is kept and they are
  // placed over it; drawn at the new zoom, they glide to their own place
  const zoomGlide = new ZoomGlide();
  let laid: Layout | null = null; // the flat map's layout as last drawn (null: none, or the 3D view)
  $effect.pre(() => {
    const now: Layout | null = view3d ? null : { zoom, win: [lay.win[0], lay.win[1]], offset: lay.tactical, cw: CELL_CHARS };
    untrack(() => {
      const before = laid;
      laid = now;
      if (!before || !now || before.zoom === now.zoom || !layers || !stage || morph) return;
      const cell: XY = [metrics.cw, metrics.lh];
      const start = placeOver(before, now, cell, zoomGlide.now(layers));
      const look = lookNow();
      if (!look) return;
      look.className = "map-zoom";
      zoomGlide.start([layers], look, start, corner(now, cell));
    });
  });
  $effect(() => () => zoomGlide.end());

  // before the flat canvases take the new node: a switch by `3` (not the map's first node) starts a transition, or turns the running one back
  $effect.pre(() => {
    const on = view3d;
    const live = sceneData;
    untrack(() => {
      const before = was;
      was = on;
      if (before !== null && before !== on) switched(on);
      if (live) lastLive = live;
    });
  });

  /** The view switched to 3D (`on`) or to the tactical view: a transition where it can play, else at once. */
  function switched(on: boolean): void {
    zoomGlide.end();
    if (!on) {
      if (!drawing3d || !lastLive) return endedAt(null);
      held = lastLive;
      dropStill(); // the flat map paints the tactical view live from now on
      morph = "tactical";
      return;
    }
    if (gpuOff || no3d) return endedAt(null);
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
    if (!stage || !clip) return null;
    const dpr = window.devicePixelRatio || 1;
    const shown = clip.getBoundingClientRect(); // a drag's spare cells are outside it
    const box = stage.getBoundingClientRect();
    const c = document.createElement("canvas");
    c.setAttribute("aria-hidden", "true");
    [c.width, c.height] = [Math.max(1, Math.round(box.width * dpr)), Math.max(1, Math.round(box.height * dpr))];
    c.style.cssText = `position: absolute; left: 0; top: 0; width: ${box.width}px; height: ${box.height}px; pointer-events: none`;
    stage.prepend(c); // under the layers
    const at = c.getBoundingClientRect();
    const g = c.getContext("2d");
    if (!g) return c;
    g.fillStyle = bg;
    g.fillRect(0, 0, c.width, c.height);
    g.beginPath();
    g.rect((shown.left - at.left) * dpr, (shown.top - at.top) * dpr, shown.width * dpr, shown.height * dpr);
    g.clip();
    for (const el of clip.querySelectorAll("canvas")) {
      if (!el.width || !el.height) continue;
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
    stage!.appendChild(c);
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
    const box = stage?.querySelector("canvas.map3d")?.getBoundingClientRect();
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
  title={titled(titleOf(holder, pane), leveled ? here.name : "")}
  {sub}
  measure={!!n.rs}
  {tip}
  innerExtra=";position:relative;overflow:hidden"
  bind:inner
>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    bind:this={stage}
    class="map-stage"
    style="{stageCss}; overflow: hidden"
    onmousedown={(ev) => {
      ev.stopPropagation();
      if (ev.button === 1) return panStart(ev);
      settleMaps("press"); // the server ends the motions before it answers a press
      mouse("down", ev, cellAt(ev));
    }}
    onmouseup={(ev) => {
      ev.stopPropagation();
      if (ev.button !== 1) mouse("up", ev, cellAt(ev));
    }}
    onmousemove={(ev) => {
      if (!on3d(ev)) mouse("move", ev, cellAt(ev));
    }}
    onmouseleave={leave}
    onwheel={noWheel}
  >
    {#if lay.ruler}
      <div class="map-ruler" aria-hidden="true" style="position: absolute; inset: 0; overflow: hidden; white-space: pre; font-size: {metrics.fontSize * zoom}px; line-height: {place.h}px">
        <div class="map-ruler-top" style="position: absolute; left: {place.left}px; top: {place.top - place.h}px; width: {place.width}px; height: {place.h}px; overflow: hidden">
          {#each { length: region[2] } as _, i (i)}{@const x = region[0] + i}<span style="position: absolute; left: {place.dx + i * place.w}px; {x % 5 ? 'opacity: 0.6' : 'font-weight: 700'}">{x % 10}</span>{/each}
        </div>
        <div class="map-ruler-left" style="position: absolute; left: {place.left - place.w}px; top: {place.top}px; width: {place.w}px; height: {place.height}px; overflow: hidden">
          {#each { length: region[3] } as _, i (i)}{@const y = region[1] + i}<span style="position: absolute; top: {place.dy + i * place.h}px; {y % 5 ? 'opacity: 0.6' : 'font-weight: 700'}">{String(y % 100).padStart(2)}</span>{/each}
        </div>
      </div>
    {/if}
    <div bind:this={clip} class="map-clip" style="position: absolute; left: {place.left}px; top: {place.top}px; width: {place.width}px; height: {place.height}px; overflow: hidden">
      <div bind:this={layers} class="map-layers" style="position: absolute; left: {place.dx}px; top: {place.dy}px; width: {region[2] * place.w}px; height: {region[3] * place.h}px; isolation: isolate">
        <canvas
          bind:this={canvasEl}
          class="map"
          style="position: absolute; left: 0; top: 0"
          data-map={n.id}
          data-window={(fields.loose ? lay.cam : lay.win).join(",")}
          data-zoom={zoom}
          data-level={here.z}
          data-cursor={cursorAt}
          data-hover={hover ? hover.join(",") : ""}
        ></canvas>
        <canvas bind:this={fireEl} class="effects" aria-hidden="true" style="{OVER}; mix-blend-mode: screen"></canvas>
        <canvas bind:this={fireGlEl} class="effects-gl" aria-hidden="true" style="{OVER}; mix-blend-mode: screen; display: none"></canvas>
        <canvas bind:this={burstEl} class="bursts" aria-hidden="true" style={OVER}></canvas>
        <canvas bind:this={acidEl} class="acid" aria-hidden="true" style={OVER}></canvas>
        <canvas bind:this={shotEl} class="shots" aria-hidden="true" style={OVER}></canvas>
        <canvas bind:this={fogEl} class="fog" aria-hidden="true" style={OVER}></canvas>
        <canvas bind:this={lightMulEl} class="light-dark" aria-hidden="true" style="{OVER}; mix-blend-mode: multiply"></canvas>
        <canvas bind:this={lightScrEl} class="light-glow" aria-hidden="true" style="{OVER}; mix-blend-mode: screen"></canvas>
        <canvas bind:this={sideEl} class="sides" aria-hidden="true" style={OVER}></canvas>
        <canvas bind:this={guidesEl} class="guides" aria-hidden="true" style={OVER}></canvas>
        {#if hover && !idle && !dragging}
          {@const [hx, hy] = inLevel(hover)}
          <div class="map-hover" style="{OVER}; left: {(hx - region[0]) * place.w}px; top: {(hy - region[1]) * place.h}px; width: {place.w}px; height: {place.h}px; box-sizing: border-box; border: 1px solid {HOVER_INK}"></div>
        {/if}
      </div>
    </div>
    {#if view3d || morph === "tactical"}
      <Map3D
        bind:this={map3d}
        bind:drawing={drawing3d}
        data={shownScene}
        hidden={!shownScene || away}
        {morph}
        onMorphEnd={endedAt}
        {flatBox}
        {sight}
        grabbed={dragging}
        grab={grabbing}
        {hand}
        {twitches}
        onHeld={leave}
        clock={effectClock}
        motionTime={(now) => (player?.playing ? player.motionTime(now) : null)}
        onCell={(action, ev, cell, level) => {
          if (action === "down") settleMaps("press"); // the server ends the motions before it answers a press
          const { origin } = levels[level] ?? here;
          mouse(action, ev, cell && [cell[0] + origin[0], cell[1] + origin[1]]);
        }}
        onPan={panStart}
        onFailed={() => {
          no3d = true;
          if (shows?.grab) shows.grab = false; // nothing to grab on the flat map
          endedAt(null);
        }}
      />
    {/if}
  </div>
  {#if lineOff}
    <div class="map-off" style="position: absolute; left: 0; right: 0; bottom: 0; height: {metrics.lh}px; overflow: hidden; white-space: pre">{#each offLine as p, i (i)}<span style="{p.bold ? 'font-weight: 700;' : ''}{p.dim ? 'opacity: 0.6;' : ''}{p.colour ? `color: ${p.colour}` : ''}">{p.t}</span>{/each}</div>
  {/if}
</Frame>
