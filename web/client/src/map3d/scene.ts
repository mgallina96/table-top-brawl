// The fight map as a three.js scene (web-map-3d). Nothing is drawn again from scratch: the client's own layers draw
// on canvases as they do for the flat map (MapCanvas for the floor and for the tops, Ground's marks, the liquids'
// loop, the paths, LightLayer's darkness and glow, FogLayer) and the scene takes those canvases as textures, sent to
// the GPU again only when their canvas changed. New here: what stands up (solids.ts, faces.ts), the cards
// (cards.ts), the camera and the picking. What is drawn from the level's fields is a Level3D (level.ts); the renderer, the
// camera, the cards, the labels, the picking and the transition are here.
//
// One cell is one unit: x the node's column, z its row, y up; the scene is in the node's own cells, so every field
// the node already has (the light, the fog, the marks, the fighters) is read as it comes. It shows the window the
// host draws (the whole level shown: `floor`'s cells, from `solids.at`), from a camera looking north, tilted TILT
// degrees from straight down. The camera looks at the host's window (`cam`), the whole of it in view and centred, and
// glides there (GLIDE_MS) when it moves: the keys, a drag and the zoom move the window on the host, as on
// the flat map, and the scene around it is already there.
//
// Colours are display values throughout: the canvases' colours go in as they are (NoColorSpace) and one raw shader
// lights everything (multiply by the darkness canvas, then screen the glow, as the page blends them over the flat
// map), read at the point's place on the floor.
//
// Motions (map-3d-motion) play here too: the cards follow the frames' `living` on the motion's time (moves.ts), tip
// over on the lying labels' clock (lying.ts), lunge on a strike and take a frame's flash; the shots fly as sprites and
// the callouts float as tags. The effects are the scene's own (map-3d-vfx: vfx/): flames rise, gore and chips fly and
// land, dust rises, acid arcs and shots trail, as mosaic pieces from the flat layers' plans, with embers over the
// flames (embers.ts); a crack is drawn over the held fighter. The floor (Ground.airborne) shows a fresh mark's flying
// pieces only once they land.
//
// Sharpness: the canvas is exactly as many device pixels as it shows (no resampling of the whole picture), the
// textures are read a mip level sharper than the GPU would pick (MIP_BIAS), and the text (the name tags, the callouts)
// is the page's own, laid over the canvas (labels.ts), never a picture of text in the scene; only the chest labels,
// part of the cards' pictures (cards.ts: the world's, soiled, shaded and fogged with the card), are.
//
// What is the world and what is the player's (side-overlay, map-3d-cards): the soil, the shade and the fog may hide a
// fighter; their side's ring and name tag show only in the side overlay; the actor's marker is a control, on top.
//
// The sides get dirty (map-3d-wall-stains): stains.ts places blood, char, etch, acid and scuffs on them from the
// node's marks and paints them on one stain canvas, which the sides' own material reads through their `suv`
// attribute under the STAINS define, before the light (no draw call more). The covers' tops are stained on the
// floor's canvas, as the flat map stains their glyphs.
import * as THREE from "three";
import { stainKey } from "../bloodied";
import type { FireEffect } from "../fire";
import { ACTOR, CellGrid, MapCanvas, type Metrics } from "../grid";
import { Ground } from "../ground";
import { sceneOf } from "../gore";
import { LiquidLayer, frameAt } from "../liquid";
import { Lying } from "../lying";
import { drawPaths } from "../paths";
import type { Cell, CellPatch, PlayFrame } from "../protocol";
import { cardCanvas, cardsOf, inkAt, LEAN, looksOf, type Card } from "./cards";
import { Labels, type Label } from "./labels";
import { BACKGROUND, Level3D, ONES, Quads, UNIT, canvasTexture, litMaterial, make, type CallEntry, type SceneData, type Stage } from "./level";
import { flashAt, lungeAt, motionOf, placeAt, type CardMotion } from "./moves";
import { floorCell } from "./pick";
import { groundAt } from "./grab";
import { FOV, TILT, Transition, foldAt, poseAt, type Fold, type Layout, type Pose, type Toward } from "./morph";

export type { CallEntry, SceneData };
export const CARD_LEAST = 0.5; // a card is drawn at least this lit: a fighter in the dark can still be found
export const FOOT_AHEAD = 0.3; // a standing card's foot is this much of their footprint south of its centre
export const MARGIN = 0.92; // the window's share of the view (its edges kept clear of the pane's)
const CALL_DROP = 0.25; // a callout this much lower than a name tag's middle (cells)
export const CALLOUT_HEIGHT = 0.6; // a callout about a cell nobody is on (a trap): this high over it
export const SIDE_RING = 2; // the side overlay: the ring this many times as thick ...
export const SIDE_TAG = 1.15; // ... and the name tag this many times as big
export const GLIDE_MS = 110; // the camera's glide to a new window: the time constant of its ease (ms)
export const LYING_TAG = 0.55; // a lying fighter's name tag: this high over their card
export const SIDE_RADIUS = 0.46; // the side ring's outer radius (and the shadow's), of the footprint
export const ACTOR_RING: [number, number] = [1.04, 1.14]; // the actor's marker: from and to, of the side ring's radius
export const ACTOR_INK = "#ffffff"; // its colour (the flat overlay's OV_ACTOR) ...
export const ACTOR_ALPHA = 0.85; // ... and opacity
export const ACTOR_ORDER = 7; // drawn after the cards (3), the fog (5) and the effects (6): nothing of the world covers it
const RAD = Math.PI / 180;
const X_AXIS = new THREE.Vector3(1, 0, 0);
const Y_AXIS = new THREE.Vector3(0, 1, 0);
const ONE = new THREE.Vector3(1, 1, 1);
export const FOLD_Y = 0.03; // a card folded onto its footprint lies this high (as a lying one does)
export const SHEET_Y = 0.004; // the tactical sheet lies this high over the floor
const NEAR_FROM = 0.999; // the sheet read texel for pixel from this morph shape on (the end, held through the handoff)
const HOVER_Y = 0.012; // the hovered cell's outline: just over the floor
export const HOVER_INK = "#d7e3ee";

/** What the camera looks at, from the map's view (view.ts), in the level's cells: the loose window [col, row, cols,
 * rows], the strict one the tactical view shows for it (inside the map), the map's zoom. */
export interface Sight {
  cam: [number, number, number, number];
  flat: [number, number, number, number];
  zoom: number;
}

/** What the scene tells its view on each display frame of a transition: its hook, the 3D canvas's opacity, the
 * labels' fade, and the transition's end (null while it runs). */
export interface MorphState {
  hook: string;
  opacity: number;
  fade: number;
  ended: Toward | null;
}

/** Where the camera is: the point it looks at (cx, cz) and its distance from it. */
interface Eye {
  cx: number;
  cz: number;
  r: number;
}

/** A fighter in the scene: their card, its picture, its shadow, its ring and tag (the side overlay's) and the
 * actor's marker. */
interface Standing {
  card: Card;
  looks: string; // its looksOf(), as it was built
  body: THREE.Group;
  mesh: THREE.Mesh;
  picture: HTMLCanvasElement;
  feet: THREE.Object3D[]; // the dark disc and, in the side overlay, the side's ring (hidden once the card lies)
  marker: THREE.Object3D; // the actor's ring (map-3d-cards): shown on the actor's card only, standing or lying
  tag: THREE.Object3D | null; // the name tag's anchor (the side overlay's; a body has none): over the card, lying too
  topStand: THREE.Vector3; // over the head of the standing card (in the body's frame): the tag's place, a callout's
  top: THREE.Vector3; // ... and where that is now (the card may lie)
  litAt: string; // the floor cell the card's light is read at, as last set (the attribute follows the card)
}

/** Whether a WebGL2 renderer could be made here, by Gpu.can()'s rules (`off`: `?gpu=0`). */
export function makeRenderer(canvas: HTMLCanvasElement, off: boolean): THREE.WebGLRenderer | null {
  if (off) return null;
  try {
    const gl = canvas.getContext("webgl2", { antialias: true, failIfMajorPerformanceCaveat: true, preserveDrawingBuffer: true, alpha: false });
    if (!gl) return null;
    return new THREE.WebGLRenderer({ canvas, context: gl, antialias: true });
  } catch {
    return null;
  }
}

/** The fight map's scene on a canvas: set() with the node's fields, cells() and floor() with its patches. */
export class Scene3D implements Stage {
  renders = 0;
  lost = false;
  onLost: () => void = () => {};
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(FOV, 1, 0.5, 600);
  // the level drawn, its own cells (the flat map's): read for the callouts and the fighters' cells, never drawn (the
  // tops of the standing cells are the floor's: `floor` draws them as their tiles, with no callout and no fighter)
  private artGrid = new CellGrid();
  private level: Level3D;
  private standing: Standing[] = [];
  private cardsShared = ""; // what every card's looks depend on, as they were built (setCards())
  private shown = { cards: "", callouts: "" };
  /** The motion's own time at `now` (Player.motionTime()), null while none plays. */
  motionTime: (now: number) => number | null = () => null;
  /** The effect clock at `now` (Player.clock()): the effects' layers, the embers and the shots run on it. */
  clock: (now: number) => number = (now) => now;
  // map-3d-motion: the motion's cards, the lying clock
  private moves: CardMotion | null = null;
  private lying = new Lying();
  private turning = false; // a card still turned at the last frame (one more pose lays it flat, however late it comes)
  private callouts: CallEntry[] = [];
  private labels: Labels;
  private labelList: Label[] = [];
  private placed = ""; // the labels' places last set (set again only when they move)
  private size: [number, number, number] = [0, 0, 1];
  private eye: Eye | null = null; // the camera now
  private goal: Eye | null = null; // where it glides to (fitted to `cam`)
  private goalKey = "";
  private eyeAt = 0; // the last glide step's time
  private sight: Sight | null = null;
  private outlined: THREE.LineLoop | null = null; // the cell under the mouse
  private grabbed = false; // a drag: the camera is on the window at once, without a glide
  private running = false;
  private dirty = true;
  private ray = new THREE.Raycaster();
  // map-3d-tactical-transition: the transition running (none at rest), its fold now, where the flat canvas's corner
  // is in this canvas's box (CSS pixels, the view measures it), and what the view is told on each of its frames
  private transition: Transition | null = null;
  fold: Fold = foldAt(0);
  /** The flat canvas's box in this canvas's box (CSS pixels: left, top, width, height); null: not there. */
  flatBox: () => [number, number, number, number] | null = () => null;
  onMorph: (state: MorphState) => void = () => {};
  private readonly backdrop = new THREE.Color(BACKGROUND);
  // the tactical sheet: the window's bare floor drawn as the flat map draws it (its metrics, its rounding, its
  // canvas's box), laid on the floor and faded in over the morph's second half, so the morph ends on the flat map's
  // own drawing pixel for pixel; its own Ground (the marks composed for its place) and canvases
  private sheetCanvas = make(1, 1);
  private sheetMap = new MapCanvas(this.sheetCanvas);
  private sheetTex: THREE.CanvasTexture | null = null;
  private sheetNear: THREE.CanvasTexture | null = null; // read texel for pixel at the morph's end, as the page does
  private sheetMesh: THREE.Mesh | null = null;
  private sheetKey = "";
  private sheetGround = new Ground();
  private sheetUnder = make(1, 1);
  private sheetOver = make(1, 1);
  private sheetLines = make(1, 1);
  private sheetGrid = new CellGrid(); // the window's cells
  private sheetLiquid = new LiquidLayer(); // its water and lava, on the floor's clock (the same loop, frame for frame)
  private sheetWet = make(1, 1);
  private sheetFrame = -1; // the liquids' frame it shows
  private gone: THREE.Material[] = []; // the materials dropped since the last render (drop())

  constructor(
    readonly canvas: HTMLCanvasElement,
    readonly renderer: THREE.WebGLRenderer,
    readonly metrics: Metrics,
    labelRoot: HTMLElement | null = null, // the element laid over the canvas, for the labels (none: no text)
  ) {
    this.labels = new Labels(labelRoot);
    this.scene.background = new THREE.Color(BACKGROUND);
    this.level = new Level3D(this, this.artGrid);
    this.scene.add(this.level.group);
    this.sheetLiquid.onReady = () => (this.sheetKey = ""); // drawn again on the transition's next frame
    canvas.addEventListener("webglcontextlost", this.lose);
    canvas.dataset.mode = "gl";
    canvas.dataset.renders = "0";
    canvas.dataset.planes = "0"; // no effect is a plane in the scene (map-3d-vfx)
    canvas.dataset.vfx = "0,0,0,0,0";
  }

  private readonly lose = (ev: Event): void => {
    ev.preventDefault();
    this.lost = true;
    this.canvas.dataset.mode = "lost";
    this.onLost();
  };

  private get data(): SceneData | null {
    return this.level.data;
  }

  /** A level's test hook, on the canvas. */
  say(_level: Level3D, name: string, value: string): void {
    this.canvas.dataset[name] = value;
  }

  /** Something changed: drawn on the next display frame. */
  touch(): void {
    this.dirty = true;
    this.run();
  }

  /** The node's fields: what changed is built again. */
  set(d: SceneData): void {
    if (d.cells !== this.data?.cells) this.artGrid.set(d.cells);
    this.level.set(d);
    this.applyFold();
    const now = performance.now();
    const [c0, r0, cw, rh] = this.level.win;
    this.lying.update(d.lying, d.living, now, (c, r) => c >= c0 && r >= r0 && c < c0 + cw && r < r0 + rh);
    this.setCards(d);
    this.setCallouts();
    this.touch();
  }

  /** A motion of map `id` starts (map-3d-motion): its frames, for the cards' moves (from the `living` the node has). */
  play(id: string, frames: PlayFrame[]): void {
    this.moves = motionOf(id, frames, this.data?.living ?? []);
    this.dirty = true;
    this.run();
  }

  /** The motion's effects from `start` (effect clock), each planned once for the scene's own pieces. */
  effects(effects: FireEffect[], start: number): void {
    this.level.effects(effects, start);
  }

  /** The effects gone at once (a key cut the motion short): the motion's, not the burning tiles nor the marks. */
  dropEffects(): void {
    this.level.dropEffects();
  }

  /** The callouts (the node's `calls`): each hangs over the fighter on its cell (callAt()), unlit, over everything. */
  private setCallouts(): void {
    const calls = this.data?.calls ?? [];
    const key = JSON.stringify(calls);
    if (key === this.shown.callouts) return;
    this.shown.callouts = key;
    this.callouts = calls;
    this.setLabels();
    this.canvas.dataset.callouts = calls.map((c) => c[2]).join(";");
    this.dirty = true;
  }

  /** Where a callout about the cell (`col`, `row`) hangs: over the head of the card there now (lying: over it), a
   * living one's before a body's; over the cell when nobody is on it (a trap). */
  private callAt([col, row]: CallEntry): THREE.Vector3 {
    const on = this.standing.filter(({ card: { cell, size } }) => col >= cell[0] && col < cell[0] + size && row >= cell[1] && row < cell[1] + size);
    const who = on.find((s) => s.card.tag) ?? on[0];
    const down = new THREE.Vector3(0, -CALL_DROP, 0); // it stands on its place, the name tag is centred on it
    return who ? who.body.localToWorld(who.top.clone().add(down)) : new THREE.Vector3(col + 0.5, CALLOUT_HEIGHT, row + 0.5);
  }

  /** The node's cells a patch changed: kept (the callouts, the fighters' cells), the light told. */
  cells(patch: CellPatch[]): void {
    // a new actor comes as a patch (their cell's ACTOR flag): the cards read the cells again (the marker, the soil)
    const actorMoved = patch.some(([x, y, , , , flags]) => (flags | (this.artGrid.at(x, y)?.[3] ?? 0)) & ACTOR);
    this.artGrid.apply(patch);
    if (actorMoved && this.data) this.setCards(this.data);
    this.level.cells(patch);
    this.dirty = true;
  }

  /** The floor's cells a patch changed (in the window's cells): drawn again. */
  floor(patch: CellPatch[]): void {
    this.level.floor(patch);
  }

  /** The fighters as cards: a standing one leans back facing the camera, a lying one lies flat on their cell. A
   * card is built again only when its own looks change (not its cell, not its lying: pose() places and turns them on
   * every display frame): a turn changes two or three (the actor's soil, a wound), and a picture takes ms to draw. */
  private setCards(d: SceneData): void {
    const cards = cardsOf(d.living, d.lying, d.figures, (c, r) => this.artGrid.at(c, r), d.gore, !!d.wet?.light, d.upright); // the cells as patched
    const shared = JSON.stringify([Object.keys(d.icons), d.sideOverlay]); // what every card's looks depend on
    const looks = cards.map((card) => JSON.stringify(looksOf(card)));
    const key = JSON.stringify([shared, looks]);
    if (key === this.shown.cards) {
      cards.forEach((card, i) => (this.standing[i].card = card));
    } else {
      this.shown.cards = key;
      const had = new Map(shared === this.cardsShared ? this.standing.map((s) => [s.looks, s]) : []);
      this.cardsShared = shared;
      const was = this.standing;
      this.standing = cards.map((card, i) => {
        const same = had.get(looks[i]);
        had.delete(looks[i]);
        return same ? Object.assign(same, { card }) : this.stand(card, d, looks[i]);
      });
      const kept = new Set(this.standing);
      for (const s of was) if (!kept.has(s)) this.drop(s.body);
      this.setLabels();
    }
    this.canvas.dataset.cards = cards.map((c) => [c.key, c.w.toFixed(2), c.h.toFixed(2), c.lying ? 1 : 0, c.tag ? c.label : ""].join(":")).join(";");
    this.canvas.dataset.sides = d.sideOverlay ? "1" : "0";
    this.canvas.dataset.soil = cards.flatMap((c) => (c.stain ? [`${c.key}=${stainKey(c.stain)}`] : [])).join(";");
    this.canvas.dataset.actor = cards.find((c) => c.actor)?.key ?? "";
    this.canvas.dataset.chest = cards.flatMap((c) => (c.label.trim() ? [`${c.key}=${c.label.trim()}`] : [])).join(";");
    this.pose(performance.now());
  }

  /** The labels: each card's name tag (the side overlay's: stand() makes the anchors only then), then each callout (labels.ts: the page's text over the canvas). */
  private setLabels(): void {
    const side = this.data?.sideOverlay ? SIDE_TAG : 1;
    this.labelList = [
      ...this.standing
        .filter((s) => s.tag)
        .map((s): Label => ({ key: `t:${s.card.key}`, text: s.card.label, kind: "tag", fg: s.card.colour, bg: "", scale: side })),
      ...this.callouts.map(([, , text, fg, bg], i): Label => ({ key: `c:${i}`, text, kind: "callout", fg, bg, scale: 1 })),
    ];
    this.labels.set(this.labelList);
    this.placed = "";
  }

  /** Each label at its anchor's place on screen (CSS pixels), hidden off the canvas or behind the camera. */
  private placeLabels(): void {
    const [w, h] = this.size;
    const v = new THREE.Vector3();
    const at = (p: THREE.Vector3): [number, number] | null => {
      v.copy(p).project(this.camera);
      if (v.z > 1 || v.x < -1 || v.x > 1 || v.y < -1 || v.y > 1) return null;
      return [((v.x + 1) / 2) * w, ((1 - v.y) / 2) * h];
    };
    const places: [string, [number, number] | null][] = [];
    for (const s of this.standing) if (s.tag) places.push([`t:${s.card.key}`, s.tag.visible ? at(s.tag.getWorldPosition(new THREE.Vector3())) : null]);
    this.callouts.forEach((c, i) => places.push([`c:${i}`, at(this.callAt(c))]));
    const key = places.map(([k, p]) => `${k}@${p ? p.map(Math.round).join(",") : "-"}`).join(";");
    if (key === this.placed) return;
    this.placed = key;
    this.labels.place(places, [w, h]);
  }

  private stand(card: Card, d: SceneData, looks: string): Standing {
    const picture = cardCanvas(card, d.icons, make);
    const q = new Quads();
    const [w, h] = [card.w, card.h];
    const [cx, cz] = [card.cell[0] + card.size / 2, card.cell[1] + card.size / 2];
    q.add(
      [
        [-w / 2, 0, 0],
        [w / 2, 0, 0],
        [w / 2, h, 0],
        [-w / 2, h, 0],
      ],
      UNIT,
      Array(4).fill([cx, cz]),
      ONES,
    );
    const material = this.material(this.texture(picture), CARD_LEAST, { transparent: true, side: THREE.DoubleSide });
    if (d.sideOverlay) {
      const c = new THREE.Color(card.colour);
      material.uniforms.sideInk.value.set(c.r, c.g, c.b, 1); // unlit, one colour (side-overlay)
    }
    const mesh = new THREE.Mesh(q.build(), material);
    mesh.renderOrder = 3;
    const body = new THREE.Group();
    body.position.set(cx, 0, cz);
    const flat = (g: THREE.BufferGeometry, color: string, opacity: number, y: number) => {
      const o = new THREE.Mesh(g.rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false }));
      o.userData.alpha = opacity; // its own opacity (the transition fades it)
      o.position.y = y;
      o.renderOrder = 1;
      return o;
    };
    const r = SIDE_RADIUS * card.size;
    // the shadow is the world's; the side's ring is the player's, on demand (side-overlay, map-3d-cards)
    const feet: THREE.Object3D[] = [flat(new THREE.CircleGeometry(r, 32), "#000000", 0.5, 0.012)];
    if (d.sideOverlay) feet.push(flat(new THREE.RingGeometry(r * (1 - 0.1 * SIDE_RING), r, 40), card.colour, 0.9, 0.02));
    // the actor's marker: a control, unlit, after the fog and the flames, depth-tested (a wall in front hides it)
    const marker = flat(new THREE.RingGeometry(r * ACTOR_RING[0], r * ACTOR_RING[1], 48), ACTOR_INK, ACTOR_ALPHA, 0.025);
    marker.renderOrder = ACTOR_ORDER;
    marker.visible = card.actor;
    body.add(...feet, marker, mesh);
    let tag: THREE.Object3D | null = null;
    const lean = LEAN * RAD;
    const topStand = new THREE.Vector3(0, Math.cos(lean) * h * 1.02 + 0.3, FOOT_AHEAD * card.size - Math.sin(lean) * h * 1.02);
    if (card.tag && d.sideOverlay) {
      // the tag's anchor: the label over everything (a tall thing in front never hides who is behind it)
      tag = new THREE.Object3D();
      tag.position.copy(topStand);
      body.add(tag);
    }
    this.scene.add(body);
    return { card, looks, body, mesh, picture, feet, marker, tag, topStand, top: topStand.clone(), litAt: `${cx},${cz}` };
  }

  /** Every card placed and turned at `now`: its cell (the motion's slide and hop, map-3d-motion), the strike's lunge,
   * the frame's flash, and its turn between standing and lying on the lying clock (lying.ts). */
  private pose(now: number): void {
    const t = this.motionTime(now);
    const angles = this.lying.keyAngles(now);
    const places: string[] = [];
    const lits: string[] = [];
    const tags: string[] = [];
    const rings: string[] = [];
    for (const s of this.standing) {
      const { card } = s;
      const at = placeAt(this.moves, card.key, card.cell, t);
      const centre: [number, number] = [at.x + card.size / 2, at.z + card.size / 2];
      const [lx, lz] = lungeAt(this.moves, card.key, centre, t);
      s.body.position.set(centre[0] + lx, at.y, centre[1] + lz);
      // the turn: 0 standing, 1 lying flat toward the side (the angle's sign); the lying clock knows every lying
      // card (one never drawn standing lies at once), and a turn just started reads 0 (not in keyAngles())
      const angle = angles.get(card.key) ?? 0;
      const share = Math.min(1, Math.abs(angle) / (Math.PI / 2));
      const side = angle < 0 ? -1 : 1;
      const foot = FOOT_AHEAD * card.size;
      // the tactical transition's fold (map-3d-tactical-transition): a standing card turns down about its foot to
      // the north, shrinking to its footprint, so it ends lying where the flat map writes the label
      const e = this.fold.e;
      const qStand = new THREE.Quaternion().setFromEuler(new THREE.Euler(-(LEAN + (90 - LEAN) * e) * RAD, 0, 0));
      const qLie = new THREE.Quaternion().setFromAxisAngle(Y_AXIS, -side * (Math.PI / 2)).multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, 0)));
      const pStand = new THREE.Vector3(0, FOLD_Y * e, foot + (card.size / 2 - foot) * e);
      const sStand = new THREE.Vector3(1 + (card.size / card.w - 1) * e, 1 + (card.size / card.h - 1) * e, 1);
      const pLie = new THREE.Vector3(0, 0.03, card.h / 2).applyAxisAngle(Y_AXIS, -side * (Math.PI / 2));
      s.mesh.quaternion.slerpQuaternions(qStand, qLie, share);
      s.mesh.position.lerpVectors(pStand, pLie, share);
      s.mesh.scale.lerpVectors(sStand, ONE, share);
      for (const f of s.feet) f.visible = share < 0.5 && card.tag;
      s.marker.visible = card.actor; // set on every update: a new actor needs no rebuild
      for (const o of [...s.feet, s.marker]) ((o as THREE.Mesh).material as THREE.MeshBasicMaterial).opacity = (o.userData.alpha as number) * this.fold.fade;
      // a fighter down keeps their name: the tag (and a callout) comes down over the middle of the lying card
      s.top.lerpVectors(s.topStand, new THREE.Vector3(pLie.x, LYING_TAG, pLie.z), share);
      s.tag?.position.copy(s.top);
      // the light is read where the card stands now (its cell's middle), not where it was made
      const litAt = `${centre[0].toFixed(3)},${centre[1].toFixed(3)}`;
      if (litAt !== s.litAt) {
        s.litAt = litAt;
        const lit = s.mesh.geometry.getAttribute("lit") as THREE.BufferAttribute;
        for (let i = 0; i < lit.count; i++) lit.setXY(i, centre[0], centre[1]);
        lit.needsUpdate = true;
      }
      lits.push(`${card.key}:${s.litAt}`);
      if (s.tag?.visible) tags.push(card.key);
      if (s.feet[1]?.visible) rings.push(card.key); // the side's ring (the overlay's)
      // a frame's flash on the cards of the flashed cells
      const cells: [number, number][] = [];
      for (let i = 0; i < card.size; i++) for (let j = 0; j < card.size; j++) cells.push([Math.round(at.x) + i, Math.round(at.z) + j]);
      const flash = flashAt(this.moves, cells, t);
      const uniforms = (s.mesh.material as THREE.ShaderMaterial).uniforms;
      [uniforms.mul.value, uniforms.scr.value] = [this.level.mul, this.level.scr]; // made again when the level's shape changes
      (uniforms.cells.value as THREE.Vector2).set(Math.max(1, this.level.cols), Math.max(1, this.level.rows));
      const tint = uniforms.tint.value as THREE.Vector4;
      if (flash) {
        const c = new THREE.Color(flash[0]);
        tint.set(c.r, c.g, c.b, Math.min(1, flash[1]) * 0.85);
      } else tint.set(0, 0, 0, 0);
      places.push(`${card.key}:${s.body.position.x.toFixed(3)},${at.y.toFixed(3)},${s.body.position.z.toFixed(3)},${(side * share).toFixed(2)},${flash ? flash[0] : ""}`);
    }
    this.canvas.dataset.places = places.join(";");
    this.canvas.dataset.lit = lits.join(";"); // where each card's light is read
    this.canvas.dataset.tags = tags.join(";"); // the cards whose name tag shows
    this.canvas.dataset.rings = rings.join(";"); // ... and whose side ring
  }

  /** `o` out of the scene, its geometry and its own textures given back (not `kept`'s); its materials after the next
   * render: three.js throws a shader away with the last material using it, so the ones made in its place would compile
   * it again (over 100 ms, at the start of most turns). */
  drop(o: THREE.Object3D, kept: (THREE.Texture | null)[] = []): void {
    o.removeFromParent();
    o.traverse((x) => {
      const mesh = x as THREE.Mesh;
      mesh.geometry?.dispose();
      for (const mat of [mesh.material].flat() as (THREE.Material & { map?: THREE.Texture; uniforms?: Record<string, THREE.IUniform> })[]) {
        if (!mat) continue;
        if (mat.map) mat.map.dispose();
        const own = mat.uniforms?.map?.value as THREE.Texture | undefined;
        if (own && !kept.includes(own)) own.dispose();
        this.gone.push(mat);
      }
    });
  }

  private texture(c: HTMLCanvasElement, sharp = false): THREE.CanvasTexture {
    return canvasTexture(this.renderer, c, sharp);
  }

  private material(map: THREE.Texture, least = 0, opts: THREE.ShaderMaterialParameters = {}): THREE.ShaderMaterial {
    const material = litMaterial(this.level, map, { least }, opts);
    this.foldMaterial(material);
    return material;
  }

  /** The dropped materials given back. */
  private sweep(): void {
    for (const m of this.gone) m.dispose();
    this.gone = [];
  }

  /** The canvas's size: `w` x `h` CSS pixels at `dpr`. The drawing buffer is whole device pixels (at most 2 a CSS
   * pixel) and the canvas is shown at exactly that size (its CSS size returned, maybe a fraction of a pixel less):
   * a buffer a fraction of a pixel off its box has the page resample the whole picture, and blur it. */
  resize(w: number, h: number, dpr: number): [number, number] {
    const pr = Math.min(2, dpr);
    const [bw, bh] = [Math.max(1, Math.floor(w * pr)), Math.max(1, Math.floor(h * pr))];
    const css: [number, number] = [bw / pr, bh / pr];
    if (css[0] === this.size[0] && css[1] === this.size[1] && dpr === this.size[2]) return css;
    this.size = [css[0], css[1], dpr];
    this.renderer.setPixelRatio(1);
    this.renderer.setSize(bw, bh, false);
    this.canvas.dataset.buffer = `${bw},${bh}`;
    this.dirty = true;
    this.run();
    return css;
  }

  // ------------------------------------------------------------ the tactical transition (map-3d-tactical-transition)

  /** A transition toward `toward`: started, or the one running turned back from where it is. */
  morphTo(toward: Toward): void {
    if (!this.transition) this.transition = new Transition(toward);
    else if (this.transition.toward !== toward) this.transition.reverse();
    this.canvas.dataset.morph = this.transition.hook();
    this.dirty = true;
    this.run();
  }

  /** Whether a transition runs. */
  get morphing(): boolean {
    return this.transition !== null;
  }

  /** The transition at its end at once (a key, a press, a turn): the camera there now (a pick reads it), the view
   * told. */
  endMorph(): void {
    if (!this.transition) return;
    this.transition.finish();
    this.morphFrame(performance.now(), false);
  }

  /** Where the tactical view draws the window, as this canvas sees it (null: no window, no place, no size yet). */
  private layout(): Layout | null {
    const s = this.sight;
    const [w, h] = this.size;
    if (!s || !w || !h) return null;
    const z = s.zoom || 1;
    const m = this.metrics;
    const zoomed = z === 1 ? [m.cw, m.lh] : [m.cw * z, m.lh * z]; // as the flat map's zoomed() metrics
    const size: [number, number] = [this.canvas.width, this.canvas.height];
    const box = this.flatBox();
    const corner: [number, number] = box ? [box[0], box[1]] : [0, 0];
    // the flat canvas starts at the window's first cell: its corner has the padding and the rulers in it
    return { cam: s.flat, tactical: [0, 0], cw: zoomed[0], lh: zoomed[1], dpr: m.dpr, pr: size[0] / w, size, corner };
  }

  /** The page's metrics at the map's zoom, as the flat map's zoomed() gives them. */
  private zoomed(): Metrics {
    const z = this.sight?.zoom || 1;
    const m = this.metrics;
    return z === 1 ? m : { ...m, cw: m.cw * z, lh: m.lh * z, ascent: m.ascent * z, fontSize: m.fontSize * z };
  }

  /** The tactical sheet for layout `l` (the flat canvas's box `box`): drawn again when the layout or the floor
   * changed. Its canvas is set up as the flat map sets up its own (the same metrics, the box's characters and lines,
   * the window's first cell where the tactical view puts it), with the window's cells of the bare floor alone, so
   * its pixels are the flat canvas's for every cell no fighter, body or figure stands on. */
  private setSheet(l: Layout, box: [number, number, number, number], now: number): void {
    const d = this.data;
    if (!d) return;
    const m = this.zoomed();
    const chars = Math.max(1, Math.round(box[2] / m.cw));
    const lines = Math.max(1, Math.round(box[3] / m.lh));
    const key = JSON.stringify([l.cam, l.tactical, m.cw, m.lh, m.dpr, box[2], box[3], this.level.floorRev, d.bg]);
    if (key === this.sheetKey && this.sheetMesh) return this.stepSheet(now);
    const [c0, r0, cw, rh] = l.cam;
    const offset: [number, number] = [l.tactical[0] - 2 * c0, l.tactical[1] - r0];
    const sized = this.sheetMap.size.join();
    this.sheetMap.setup(m, chars, lines, offset, d.bg);
    const [w, h] = this.sheetMap.size;
    for (const c of [this.sheetUnder, this.sheetOver, this.sheetLines, this.sheetWet]) if (c.width !== w || c.height !== h) [c.width, c.height] = [w, h];
    const g = this.sheetGround;
    g.airborne = true;
    g.setLiquid(d.liquid);
    g.setWet(d.wet, d.raised);
    g.setAcid(d.spills, d.wet, d.raised, now);
    g.setGore(sceneOf(d.gore, d.raised, d.flames, d.cold, d.liquid?.water ?? [], d.overkill));
    g.update(d.ground, d.markStyle, now, d.ground.length, d.round); // none fresh: the marks as they lie
    const place = this.sheetMap.place();
    const lit = g.compose(this.sheetUnder, this.sheetOver, place, d.raised, (x, y) => this.sheetMap.cellRect(x, y), now, make);
    const lined = drawPaths(this.sheetLines, place, d.paths, d.pathColours);
    // the liquids as both views show them: taken from the whole floor, so the window's edge is no shore
    const water = new Set((d.liquid?.water ?? []).map(([x, y]) => `${x},${y}`));
    const flows = this.sheetLiquid.prepare(this.level.floorGrid, water, `${w},${h},${JSON.stringify(place)}`);
    this.sheetKey = key; // after the loops asked for: one here already is in this drawing
    this.sheetFrame = frameAt(now);
    if (flows) this.sheetLiquid.paint(this.sheetWet.getContext("2d")!, (x, y) => this.sheetMap.cellRect(x, y), this.sheetFrame);
    const liquid = flows ? { image: this.sheetWet, ready: this.sheetLiquid.ready } : null;
    this.sheetMap.ground = { under: this.sheetUnder, over: lit ? this.sheetOver : null, paths: lined ? this.sheetLines : null, liquid };
    this.sheetMap.coverStains = this.level.floorMap.coverStains;
    this.sheetGrid.rows = this.level.floorGrid.rows.map((row, y) => {
      const out: Cell[] = [];
      if (y >= r0 && y < r0 + rh) for (let x = c0; x < c0 + cw; x++) if (row[x]) out[x] = row[x];
      return out;
    });
    this.sheetMap.drawAll(this.sheetGrid);
    if (!this.sheetTex || !this.sheetNear || sized !== this.sheetMap.size.join()) {
      this.sheetTex?.dispose();
      this.sheetNear?.dispose();
      this.sheetTex = this.texture(this.sheetCanvas);
      this.sheetNear = this.texture(this.sheetCanvas, true);
      this.sheetNear.minFilter = THREE.NearestFilter;
      this.sheetNear.generateMipmaps = false;
    } else this.sheetTex.needsUpdate = this.sheetNear.needsUpdate = true;
    // the window's quad, its texture the window's place on the sheet, stretched over the box as the page stretches
    // the flat canvas's buffer over its box (on whole device pixels)
    if (this.sheetMesh) {
      this.scene.remove(this.sheetMesh);
      this.sheetMesh.geometry.dispose();
      (this.sheetMesh.material as THREE.Material).dispose();
    }
    const q = new Quads();
    const p = [
      [c0, SHEET_Y, r0 + rh],
      [c0 + cw, SHEET_Y, r0 + rh],
      [c0 + cw, SHEET_Y, r0],
      [c0, SHEET_Y, r0],
    ];
    const uv = p.map(([x, , z]) => [((l.tactical[0] + 2 * (x - c0)) * m.cw) / box[2], 1 - ((l.tactical[1] + (z - r0)) * m.lh) / box[3]]);
    q.add(p, uv, p.map((v) => [v[0], v[2]]), ONES);
    this.sheetMesh = new THREE.Mesh(q.build(), this.material(this.sheetTex, 0, { transparent: true, depthWrite: false }));
    this.sheetMesh.renderOrder = 1;
    this.scene.add(this.sheetMesh);
    this.canvas.dataset.sheet = `${chars},${lines}`;
  }

  /** The sheet's liquids drawn again when their loop stepped. */
  private stepSheet(now: number): void {
    const f = frameAt(now);
    if (f === this.sheetFrame || !this.sheetLiquid.cells.length) return;
    this.sheetFrame = f;
    this.sheetLiquid.paint(this.sheetWet.getContext("2d")!, (x, y) => this.sheetMap.cellRect(x, y), f);
    this.sheetMap.drawCells(this.sheetGrid, this.sheetLiquid.cells as unknown as CellPatch[]); // the window's alone
    if (this.sheetTex && this.sheetNear) this.sheetTex.needsUpdate = this.sheetNear.needsUpdate = true;
  }

  /** The sheet gone (the transition over). */
  private dropSheet(): void {
    if (this.sheetMesh) {
      this.scene.remove(this.sheetMesh);
      this.sheetMesh.geometry.dispose();
      (this.sheetMesh.material as THREE.Material).dispose();
    }
    this.sheetMesh = null;
    this.sheetKey = "";
  }

  /** One display frame of the transition (its clock moved when `step`, from the scene's first render on): the fold,
   * the camera's pose (from the 3D view's fitted camera to the tactical layout), the view told; at its end the scene
   * is at rest again (toward 3D) or about to go (toward the tactical view). */
  private morphFrame(now: number, step: boolean): void {
    const t = this.transition;
    if (!t) return;
    const hold = typeof window !== "undefined" && !!(window as unknown as { __fights?: { holdMorph?: boolean } }).__fights?.holdMorph;
    if (step && this.renders > 0) t.step(now, hold);
    this.fold = foldAt(t.p);
    const l = this.layout();
    const box = this.flatBox();
    if (l && box && this.fold.outside > 0) this.setSheet(l, box, now);
    const start = this.goal;
    if (this.fold.e > 0 && l && start) this.posed(poseAt(this.fold.e, start, l));
    else this.steer(now);
    this.applyFold();
    const ended = t.done ? t.toward : null;
    const hook = t.hook();
    if (ended) this.transition = null;
    if (ended === "3d") this.dropSheet();
    this.canvas.dataset.morph = ended ? "" : hook;
    this.viewHook();
    this.onMorph({ hook, opacity: ended === "tactical" ? 0 : this.fold.opacity, fade: this.fold.fade, ended });
    this.dirty = true;
  }

  /** The camera set from a pose: turned about x (lookAt() is undefined straight down with `up` (0, 1, 0)), its
   * projection written with its inverse (the picking and the labels read both). */
  private posed(p: Pose): void {
    const cam = this.camera;
    cam.position.set(...p.eye);
    cam.quaternion.setFromAxisAngle(X_AXIS, (p.pitch - 90) * RAD);
    cam.updateMatrixWorld(true);
    cam.near = p.near;
    cam.far = p.far;
    cam.projectionMatrix.fromArray(p.proj);
    cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
  }

  /** The fold on everything it reaches: the standing cells' heights, the fog's planes, the embers, the
   * effects, the background beyond the level, the shared uniforms (the cards are folded by pose()). */
  private applyFold(): void {
    const f = this.fold;
    for (const m of [this.sheetMesh, ...this.standing.map((s) => s.mesh)]) if (m) this.foldMaterial(m.material as THREE.ShaderMaterial);
    if (this.sheetMesh) {
      const u = (this.sheetMesh.material as THREE.ShaderMaterial).uniforms;
      u.alpha.value = f.outside;
      // at the morph's end the sheet lies on the flat canvas's pixels: read as the page shows that canvas (whole
      // texels, its buffer stretched over its box with no filtering), before it filtered (it was moving)
      u.map.value = f.e >= NEAR_FROM ? this.sheetNear : this.sheetTex;
    }
    this.level.applyFold();
    this.backdrop.set(BACKGROUND).lerp(new THREE.Color(this.data?.bg ?? BACKGROUND), f.outside);
    this.scene.background = this.backdrop;
  }

  /** The fold's shared uniforms on a material of the scene's shader. */
  foldMaterial(material: THREE.ShaderMaterial): void {
    const f = this.fold;
    const u = material.uniforms;
    u.flatten.value = f.e;
    u.keep.value = 1 - f.e;
    u.outside.value = f.outside;
    const [c0, r0, cw, rh] = this.sight?.flat ?? this.level.win;
    (u.inside.value as THREE.Vector4).set(c0, r0, c0 + cw, r0 + rh);
    (u.bgInk.value as THREE.Color).setStyle(this.data?.bg ?? BACKGROUND, THREE.NoColorSpace); // a display value
  }

  /** The `view` hook: the projection x view matrix (a test projects a scene point onto the page with it). */
  private viewHook(): void {
    const m = new THREE.Matrix4().multiplyMatrices(this.camera.projectionMatrix, this.camera.matrixWorldInverse);
    this.canvas.dataset.view = m.elements.map((v) => v.toFixed(6)).join(",");
  }

  /** The camera aimed from `e`: looking at (cx, 0, cz) from `r` away, tilted TILT degrees from straight down. */
  private aim(e: Eye): void {
    const cam = this.camera;
    const [w, h] = this.size;
    const t = TILT * RAD;
    cam.aspect = Math.max(0.1, w / Math.max(1, h));
    cam.position.set(e.cx, e.r * Math.cos(t), e.cz + e.r * Math.sin(t));
    cam.up.set(0, 1, 0);
    cam.lookAt(e.cx, 0, e.cz);
    cam.updateMatrixWorld();
    cam.updateProjectionMatrix();
  }

  /** Where the camera must be for the whole of `target` [col, row, cols, rows] (and its walls) to show, centred. */
  private fit([c0, r0, cw, rh]: [number, number, number, number]): Eye {
    const cam = this.camera;
    const [cx, cz] = [c0 + cw / 2, r0 + rh / 2];
    const points = [
      [c0, 0, r0],
      [c0 + cw, 0, r0],
      [c0, 0, r0 + rh],
      [c0 + cw, 0, r0 + rh],
      [c0, 1.2, r0],
      [c0 + cw, 1.2, r0],
    ].map(([x, y, z]) => new THREE.Vector3(x, y, z));
    const fits = (r: number) => {
      this.aim({ cx, cz, r });
      return points.every((p) => {
        const v = p.clone().project(cam);
        return Math.abs(v.x) <= MARGIN && Math.abs(v.y) <= MARGIN && v.z < 1;
      });
    };
    cam.far = 10000; // while the distance is looked for: a far point past it would never fit
    let [lo, hi] = [1, 2000];
    for (let i = 0; i < 40; i++) {
      const mid = (lo + hi) / 2;
      if (fits(mid)) hi = mid;
      else lo = mid;
    }
    return { cx, cz, r: hi };
  }

  /** The camera at `now`: its goal fitted again when the window or the pane changed (a new pane, or none yet: there
   * at once), then a step of its glide there; whether it still moves. */
  private steer(now: number): boolean {
    const target = this.sight?.cam ?? this.level.win;
    const [w, h] = this.size;
    const key = `${target.join()}|${w},${h}`;
    if (key !== this.goalKey) {
      const resized = !this.goalKey || this.goalKey.split("|")[1] !== `${w},${h}`;
      this.goalKey = key;
      this.goal = this.fit(target);
      this.canvas.dataset.cam = target.map((v) => Math.round(v * 1000) / 1000).join(",");
      if (resized || !this.eye) this.eye = { ...this.goal };
    }
    const [e, goal] = [this.eye, this.goal];
    if (!e || !goal) return false;
    const g = goal;
    if (this.grabbed) [e.cx, e.cz] = [g.cx, g.cz]; // under the mouse: no glide
    const k = 1 - Math.exp(-Math.max(0, Math.min(100, now - this.eyeAt)) / GLIDE_MS);
    this.eyeAt = now;
    const far = Math.abs(g.cx - e.cx) + Math.abs(g.cz - e.cz) + Math.abs(g.r - e.r);
    const still = far < 0.002;
    if (still) Object.assign(e, g);
    else {
      e.cx += (g.cx - e.cx) * k;
      e.cz += (g.cz - e.cz) * k;
      e.r *= (g.r / e.r) ** k; // a zoom: the same share of the size at each moment, near or far
    }
    this.aim(e);
    this.camera.far = e.r * 3 + 50;
    this.camera.updateProjectionMatrix();
    this.viewHook();
    this.canvas.dataset.gliding = still ? "0" : "1";
    return !still || far > 0;
  }

  /** The floor's point at (`x`, `y`) of the canvas (CSS pixels), in cells from the point looked at (a drag's). */
  groundAt(x: number, y: number): [number, number] {
    const [w, h] = this.size;
    if (!this.goal || !w || !h) return [0, 0];
    return groundAt((x / w) * 2 - 1, 1 - (y / h) * 2, this.goal.r, w / h, TILT * RAD, FOV * RAD);
  }

  /** The map's view moved: the camera glides to its window, or is there at once while `grabbed` (a drag). */
  see(sight: Sight | null, grabbed = false): void {
    this.sight = sight;
    this.grabbed = grabbed;
    this.dirty = true;
    this.run();
  }

  /** The view's own looks over the floor's cells (the cursor), `changed` drawn again. */
  dress(look: ((x: number, y: number, cell: Cell) => Cell) | null, changed: [number, number][]): void {
    this.level.dress(look, changed);
  }

  /** The cell under the mouse, outlined on the floor (null: none). */
  outline(cell: [number, number] | null): void {
    if (this.outlined) this.drop(this.outlined);
    this.outlined = null;
    if (cell) {
      const [x, z] = cell;
      const corners = [[x, z], [x + 1, z], [x + 1, z + 1], [x, z + 1]].map(([a, b]) => new THREE.Vector3(a, HOVER_Y, b));
      const line = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(corners), new THREE.LineBasicMaterial({ color: HOVER_INK }));
      line.renderOrder = 2;
      this.scene.add(line);
      this.outlined = line;
    }
    this.canvas.dataset.hover = cell ? cell.join(",") : "";
    this.dirty = true;
    this.run();
  }

  /** The render loop, while something moves or changed (and the scene shows). */
  private run(): void {
    if (this.running) return;
    this.running = true;
    const tick = (now: number) => {
      if (!this.running) return;
      this.frame(now);
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  /** Stop drawing (the view hidden). */
  stop(): void {
    this.running = false;
  }

  /** Draw again (the view shown). */
  start(): void {
    this.dirty = true;
    this.run();
  }

  /** One display frame: what moves, the textures whose canvas changed, then the render if anything did. */
  private frame(now: number): void {
    if (this.lost || !this.data || !this.size[0] || !this.size[1]) return;
    let moved = this.steer(now) || this.dirty;
    if (this.transition) {
      this.morphFrame(now, true); // the camera posed over the steer's, the fold set (the cards' pose reads it)
      moved = true;
    }
    moved = this.level.step(now) || moved;
    // map-3d-motion: the cards while a motion plays (and once at its end), a turn; then the effects (map-3d-vfx)
    const t = this.motionTime(now);
    const turning = this.lying.moving(now);
    if (t !== null || this.moves || turning || this.turning || moved) {
      this.turning = turning;
      if (t === null) this.moves = null; // the motion over: every card at its cell as the node has it
      this.pose(now);
      moved = true;
    }
    moved = this.level.stepEffects(now, moved);
    if (!moved) return;
    this.dirty = false;
    this.renderer.render(this.scene, this.camera);
    this.sweep();
    this.canvas.dataset.calls = String(this.renderer.info.render.calls); // the draw calls of the last render
    this.placeLabels(); // after the render: the cards' and the camera's matrices are this frame's
    this.renders++;
    this.canvas.dataset.renders = String(this.renders);
  }

  /** The node's cell under the pointer at (`x`, `y`) CSS pixels from the canvas's corner: a card where it has ink,
   * then a standing cell's top or side, then the floor; null over no cell of the window. */
  cellAt(x: number, y: number): [number, number] | null {
    const [w, h] = this.size;
    if (!w || !h) return null;
    this.ray.setFromCamera(new THREE.Vector2((x / w) * 2 - 1, 1 - (y / h) * 2), this.camera);
    for (const s of this.standing) {
      const hit = this.ray.intersectObject(s.mesh)[0];
      if (hit?.uv && inkAt(s.picture, hit.uv.x, hit.uv.y)) return s.card.cell;
    }
    const hit = this.ray.intersectObjects(this.level.solids)[0];
    if (hit?.face) {
      const n = hit.face.normal;
      const p = hit.point;
      const cell = floorCell(p.x - n.x * 0.01, p.z - n.z * 0.01, this.level.win);
      if (cell) return cell;
    }
    const p = this.ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
    return p ? floorCell(p.x, p.z, this.level.win) : null;
  }

  /** Everything given back (the map goes, or the view is switched off). */
  dispose(): void {
    this.running = false;
    this.labels.clear();
    this.canvas.removeEventListener("webglcontextlost", this.lose);
    this.level.dispose();
    for (const o of [...this.scene.children]) this.drop(o);
    this.sweep();
    this.dropSheet();
    this.sheetGround.release();
    for (const t of [this.sheetTex, this.sheetNear]) t?.dispose();
    this.renderer.dispose();
    this.canvas.dataset.mode = "off";
  }
}
