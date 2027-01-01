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
// over on the lying labels' clock (lying.ts) or, a body with parts, go limp (map-3d-ragdoll: bodies.ts; what a kill took off lies as cards of its own, its blood a plane on the floor: dismemberment), lunge on a strike and take a frame's flash; the shots fly as sprites and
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
// In the grab mode a body that lies there is dragged about (map-3d-drag): the hand (hand.ts) keeps what it moved, outside the
// scene; here are what is under the mouse, the frames that step it and its drawing (dragmesh.ts), in place of the card's.
//
// What is the world and what is the player's (side-overlay, map-3d-cards): the soil, the shade and the fog may hide a
// fighter; their side's ring and name tag show only in the side overlay; the actor's marker is a control, on top.
//
// The sides get dirty (map-3d-wall-stains): stains.ts places blood, char, etch, acid and scuffs on them from the
// node's marks and paints them on one stain canvas, which the sides' own material reads through their `suv`
// attribute under the STAINS define, before the light (no draw call more). The covers' tops are stained on the
// floor's canvas, as the flat map stains their glyphs.
//
// One who falls from a level to another and will lie goes limp at the edge (map-3d-ragdoll): the `play` says from the start how the
// turn leaves them (`rest`), so their body falls from the frame they leave the open air, on its own clock, while the motion goes on.
//
// On a map with levels (map-3d-levels) the scene is a building: a Level3D for each level at or below the one shown,
// which stands at y = 0 whichever it is (levels.ts). The levels above are cut away, their living fighters left as
// ghosts; a fighter below seen through open air but hidden by the slab's edge has a silhouette. Turning to another
// level moves the building past the camera (Turn). The cards belong to the scene, not to a level: they cross them.
import * as THREE from "three";
import { stainKey } from "../bloodied";
import type { FireEffect } from "../fire";
import { Gpu } from "../gpu";
import { ACTOR, CellGrid, MapCanvas, type Metrics } from "../grid";
import { Ground } from "../ground";
import { sceneOf } from "../gore";
import { LiquidLayer, frameAt } from "../liquid";
import { Lying } from "../lying";
import { drawPaths } from "../paths";
import type { Cell, CellPatch, Op, PlayFrame } from "../protocol";
import { POOL_PX } from "../onepool";
import { Body, cutOf, fallAt, fallOf, wornCut, type Cut, type Picture } from "./bodies";
import { Bloody, ownBlood, rawEnds } from "./smears";
import { SIDE } from "./bleeding";
import { BORDER_PX, borderCanvas, cardCanvas, cardSide, cardsOf, inkAt, LEAN, looksOf, PERSON_CELLS, PORTRAIT_PX, RIM_PX, type Card, type Portrait } from "./cards";
import { Rag, Room, type V } from "./drag";
import { DragMesh } from "./dragmesh";
import { cause, Hand, nearestPart, type Over, type Thing } from "./hand";
import { Labels, type Label } from "./labels";
import { BACKGROUND, FLOOR_DPR, Level3D, ONES, Quads, UNIT, canvasTexture, litMaterial, make, type CallEntry, type SceneData, type Stage } from "./level";
import { FLOOR_DPR_STACKED, GHOST, SILHOUETTE, STACKED, THROUGH, STOREY, Turn, cellSet, dimOf, heightOf, overhead, roofed, stairHeight, veilOf } from "./levels";
import { LooseShoe } from "./loose";
import { cardAt, comingOf, droppedAt, flashAt, lungeAt, motionOn, type CardMotion, type CardPlace, type Coming, type Place } from "./moves";
import { groundAt } from "./grab";
import { airOf, CELL, FallClock, firstOf, FLOOR, FOOT, partsOff, type FallEntry } from "./ragdoll";
import { FEET, Fit, flightOf, settled, Shoes } from "./shoes";
import type { Solids } from "./solids";
import { clothesOf, goneOf, knockedOff, SLIP, type Clothes, type Torn } from "./tears";
import { Twitches, type Twitch } from "./twitch";
import { MAX_VFX } from "./vfx/arc";
import type { Rising } from "./vfx/shots";
import { FOV, TILT, Transition, foldAt, poseAt, type Fold, type Layout, type Pose, type Toward } from "./morph";

export type { CallEntry, SceneData };
export const CARD_LEAST = 0.5; // a card is drawn at least this lit: a fighter in the dark can still be found
const BORDER_BACK = 0.004; // a portrait's border is this far behind its picture, in cells (no two planes in one)
export const FOOT_AHEAD = 0.3; // a standing card's foot is this much of their footprint south of its centre
const WALL_ROOM = 1.2; // cells of height kept in view over the window's far edge, for its walls ...
const WALL_SHARE = 0.1; // ... and at most this share of the window's rows, but for a level in view whole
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
export const BODY_Y = 0.028; // ... and a body in parts: under a living fighter who lies on the cell it reaches over
export const SHEET_Y = 0.004; // the tactical sheet lies this high over the floor
const POOL_Y = 0.008; // the shadow of a piece in the air: over the floor, under every ring and card
const PIECE_GAP = 0.0002; // a piece that came off lies this much over the body, and over the piece before it
const STACK_STEP = 0.001; // bodies that lie over one another: each this much lower than the one before ...
const STACK = 5; // ... so many of them
const [SHADE_R, SHADE_FLAT, SHADE_ALPHA, SHADE_AT] = [10.8, 0.54, 0.47, 12]; // a piece's shadow (the fall's units): its radius, its depth's share of it, as dark as this from so high
const DROP_FAT = 1.3; // a dragged body's drop in the air, times its spot's radius (in the floor's pixels)
const FLATTENED = 0.01; // a dragged body's heights, in the tactical transition: down to this share of them
const NEAR_FROM = 0.999; // the sheet read texel for pixel from this morph shape on (the end, held through the handoff)
const LINE_ALPHA = 0.8; // a ghost's line down to the level shown: its opacity
const SHOE_TOP = 4; // the hand has a body by the shoe from so many of the parts' pixels over its line
const MISS = 6; // a body is taken by a press up to this many of its picture's pixels off its ink
const HOVER_Y = 0.012; // the hovered cell's outline: just over the floor
export const HOVER_INK = "#d7e3ee";

/** A level of the map as the scene takes it: its node's id, its number and its fields (null: not come yet). */
export interface LevelData {
  id: string;
  z: number;
  data: SceneData | null;
}

/** A picture's box on its card's plane, in cells from the card's foot: [left, bottom, right, top]. */
type Box = [number, number, number, number];

/** A body's picture (map-3d-ragdoll), `px` cells a pixel: wider than a card and reaching under the floor's line, which
 * is the rim's width up, as in a standing portrait's. */
function bodyBox(body: Body, px: number): Box {
  const [x, y] = [body.foot[0], body.foot[1] - RIM_PX];
  return [-x * px, -y * px, (body.canvas.width - x) * px, (body.canvas.height - y) * px];
}

/** A place in cells, in units of which one is `unit` cells. */
const inUnits = (at: V, unit: number): V => [at[0] / unit, at[1] / unit, at[2] / unit];

/** A picture's box as a geometry, lit from the floor's point `centre`. */
function plate([x0, y0, x1, y1]: Box, centre: [number, number]): THREE.BufferGeometry {
  const q = new Quads();
  q.add([[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]], UNIT, Array(4).fill(centre), ONES);
  return q.build();
}

/** The map as the scene takes it: its levels from the ground up (one, on a map without levels) and the one shown. */
export interface StackData {
  levels: LevelData[];
  shown: number;
}

/** A level of the map in the scene: its fields, its own cells (the flat map's: read for the callouts and the
 * fighters' cells, never drawn) and, once it was drawn, its Level3D. */
interface Storey extends LevelData {
  grid: CellGrid;
  drawn: Level3D | null;
  built: string; // what its Level3D was last set from beside its data: the cells with a floor over them
  given: SceneData | null; // its data as its Level3D was last given it
}

/** What the camera looks at, from the map's view (view.ts), in the level's cells: the loose window [col, row, cols,
 * rows], the strict one the tactical view shows for it (inside the map), the map's zoom. */
export interface Sight {
  cam: [number, number, number, number];
  look?: [number, number, number, number]; // what the camera frames, to the fraction of a cell (none: `cam`)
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

/** A piece that came off a body (dismemberment): a card of its own on the body's. */
interface Plate {
  picture: Picture;
  mesh: THREE.Mesh;
  border: THREE.Mesh | null;
  shadow: THREE.Mesh; // on the floor under it while it flies
}

/** A fighter in the scene: their card, its picture, its shadow, its ring and tag (the side overlay's) and the
 * actor's marker. */
interface Standing {
  card: Card;
  z: number; // the level they are on
  looks: string; // its looksOf(), as it was built
  body: THREE.Group;
  mesh: THREE.Mesh;
  picture: HTMLCanvasElement;
  feet: THREE.Object3D[]; // the dark disc and, in the side overlay, the side's ring (hidden once the card lies)
  marker: THREE.Object3D; // the actor's ring (map-3d-cards): shown on the actor's card only, standing or lying
  tag: THREE.Object3D | null; // the name tag's anchor (the side overlay's; a body has none): over the card, lying too
  topStand: THREE.Vector3; // over the head of the standing card (in the body's frame): the tag's place, a callout's
  top: THREE.Vector3; // ... and where that is now (the card may lie)
  clothes: Clothes | null; // as their rips left them (null: whole, or a portrait with no layers)
  fallen: Body | null; // a body gone limp, or going (map-3d-ragdoll): its picture is drawn again as it falls
  border: THREE.Mesh | null; // a portrait's border in its side's colour (the side overlay's)
  pieces: Plate[]; // what came off the body
  dragged: DragMesh[]; // what of it the hand moved (map-3d-drag): drawn instead of the card or the piece
  shades: THREE.Mesh[]; // their silhouette, the card's and its pieces', once they had one (map-3d-levels)
  line: THREE.Line | null; // a ghost's line down to the level shown, once they were one
  ghost: boolean; // on a level above the one shown, now
  hidden: boolean; // under a floor of the level shown: no tag, no callout
  litAt: string; // the floor cell the card's light is read at, as last set (the attribute follows the card)
}

/** A fighter's card and the pieces that came off it. */
const meshesOf = (s: Standing): THREE.Mesh[] => [s.mesh, ...s.pieces.map((p) => p.mesh)];

/** ... with what of them the hand moved. */
const everyMesh = (s: Standing): THREE.Mesh[] => [...meshesOf(s), ...s.dragged.map((d) => d.mesh)];

/** What a press in the grab mode takes: a body or a piece of one that lies there, at a place of its level (cells). */
interface Reached {
  s: Standing;
  piece: number;
  dragged: DragMesh | null; // null: it was never moved
  at: V;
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
  // the map's levels, the ground first (one on a map without levels), and the one shown; `at`: the level at y = 0 now
  private storeys: Storey[] = [];
  private shownZ = 0;
  private at = 0;
  private turn: Turn | null = null;
  private everTurned = false; // a level that comes in from then on was there all along: nothing on it is fresh
  readonly lightGpu = new Gpu(make(1, 1)); // the levels' light is worked out on one WebGL context
  private plainMul: THREE.Texture; // no darkness and no glow: a ghost's light
  private plainScr: THREE.Texture;
  private motionFx: { effects: FireEffect[]; start: number } | null = null; // the last motion's effects (a level may come in)
  private flights = new Map<number, string>(); // each level's shots now (the hook)
  private dressed: { z: number; look: ((x: number, y: number, cell: Cell) => Cell) | null } = { z: 0, look: null };
  private standing: Standing[] = [];
  private cardsShared = ""; // what every card's looks depend on, as they were built (setCards())
  private shown = { cards: "", callouts: "" };
  /** The motion's own time at `now` (Player.motionTime()), null while none plays. */
  motionTime: (now: number) => number | null = () => null;
  /** The grab mode's hand (map-3d-drag): the map's, which outlives the scene. */
  hand = new Hand();
  /** What the bodies do by themselves (map-3d-ragdoll): the map's, as the hand is. */
  twitches = new Twitches();
  private rooms = new WeakMap<Solids, Map<number, Room>>(); // what stands on a level, by the cell's side in a body's units
  private loose = new Map<string, LooseShoe>(); // the shoes that came off (torn-clothes), by the fighter's key and the foot
  private mouse: [number, number] = [0, 0]; // while a body is held, on the canvas (CSS pixels)
  /** The effect clock at `now` (Player.clock()): the effects' layers, the embers and the shots run on it. */
  clock: (now: number) => number = (now) => now;
  // map-3d-motion: the motion's cards, the lying clock
  private moves: CardMotion | null = null;
  private coming = new Map<string, Coming>(); // the falls between levels the motion has in it, until the node has them
  private lying = new Lying();
  private falling = new FallClock();
  private turning = false; // a card still turned at the last frame (one more pose lays it flat, however late it comes)
  private callouts: { call: CallEntry; z: number }[] = [];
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
    this.plainMul = this.plain([0, 0, 0, 0]);
    this.plainScr = this.plain([0, 0, 0, 0]);
    this.storeys = [this.storey({ id: "", z: 0, data: null })];
    this.raise(this.storeys[0]);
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

  /** The level shown: what the camera, the drag, the zoom and the transition work on. */
  private get level(): Level3D {
    return this.storeys[this.shownZ].drawn as Level3D;
  }

  private get data(): SceneData | null {
    return this.storeys[this.shownZ].data;
  }

  /** The floors' device pixels a CSS pixel: fewer on a map of many levels, which all have a canvas. */
  get floorDpr(): number {
    return this.storeys.length >= STACKED ? FLOOR_DPR_STACKED : FLOOR_DPR;
  }

  /** The hooks on the canvas are those of the level shown. */
  say(level: Level3D, name: string, value: string): void {
    if (level === this.storeys[this.shownZ]?.drawn) this.canvas.dataset[name] = value;
  }

  /** The `shots` hook: every level's, at their heights in the scene. */
  shots(level: Level3D, places: [number, number, number][][]): void {
    const text = places.map((shot) => shot.map(([x, y, z]) => [x, y + level.group.position.y, z].map((v) => v.toFixed(3)).join(",")).join("|")).join(";");
    this.flights.set(level.z, text);
    this.canvas.dataset.shots = [...this.flights.values()].filter(Boolean).join(";");
  }

  /** A texture of one pixel. */
  private plain(rgba: [number, number, number, number]): THREE.Texture {
    const t = new THREE.DataTexture(new Uint8Array(rgba), 1, 1);
    t.colorSpace = THREE.NoColorSpace;
    t.needsUpdate = true;
    return t;
  }

  private storey(l: LevelData): Storey {
    return { ...l, grid: new CellGrid(), drawn: null, built: "", given: null };
  }

  /** A level's Level3D made and hung in the scene. */
  private raise(s: Storey): Level3D {
    const made = new Level3D(this, s.z, s.grid);
    s.drawn = made;
    this.scene.add(made.group);
    return made;
  }

  /** Something changed: drawn on the next display frame. */
  touch(): void {
    this.dirty = true;
    this.run();
  }

  /** The fields of a map with one level: what changed is built again. */
  set(d: SceneData): void {
    this.setLevels({ levels: [{ id: "", z: 0, data: d }], shown: 0 });
  }

  /** The map's levels, from the ground up, and the one shown: what changed is built again. Another level shown than
   * before turns the view to it. */
  setLevels({ levels, shown }: StackData): void {
    const first = !this.data;
    for (const s of this.storeys.splice(levels.length)) s.drawn?.dispose();
    levels.forEach((l, i) => {
      const s = (this.storeys[i] ??= this.storey(l));
      if (l.data && l.data.cells !== s.data?.cells) s.grid.set(l.data.cells);
      Object.assign(s, l);
    });
    if (this.motionTime(performance.now()) === null) this.coming.clear(); // the turn is over: the node has them, or they were undone
    const was = Math.min(this.shownZ, levels.length - 1);
    if (shown !== was || shown !== this.shownZ) this.show(shown, first);
    const s = this.storeys[shown];
    if (!s.data) return;
    if (!s.drawn || s.drawn.resting) this.bringIn(s, !first); // the level shown at once, the others one a display frame
    this.arrange();
    this.applyFold();
    this.setEveryone();
    this.touch();
  }

  /** Level `shown` is the one shown: the view turns to it, or is there at once (`now`: nothing was drawn yet). */
  private show(shown: number, now: boolean): void {
    const before = this.storeys[this.shownZ]?.drawn?.hooks ?? {};
    this.hand.release();
    this.shownZ = shown;
    if (now) this.at = shown;
    this.turn = now ? null : new Turn(this.at, shown);
    this.everTurned ||= !now;
    this.sheetKey = "";
    this.canvas.dataset.turning = this.turn ? "1" : "";
    const hooks = this.storeys[shown].drawn?.hooks ?? {};
    for (const name of Object.keys(before)) if (!(name in hooks)) delete this.canvas.dataset[name];
    Object.assign(this.canvas.dataset, hooks);
  }

  /** The turn to another level at its end at once (a press). */
  endTurn(): void {
    if (!this.turn) return;
    this.at = this.turn.to;
    this.turned();
    this.pose(performance.now());
    this.touch();
  }

  /** The turn over: the levels above cut away, the walls under the one shown at their height. */
  private turned(): void {
    this.turn = null;
    this.canvas.dataset.turning = "";
    this.arrange();
  }

  /** A level that wasn't drawn comes in. `known`: what lies on its floor lies there (nothing on it is fresh), and a
   * motion that plays plays on it from here. */
  private bringIn(s: Storey, known: boolean): void {
    const level = s.drawn ?? this.raise(s);
    if (!s.data) return;
    s.built = this.builtOn(s);
    s.given = s.data;
    if (this.dressed.z === s.z) level.floorMap.dress = this.dressed.look;
    level.set(known ? { ...s.data, freshFrom: s.data.ground.length } : s.data, this.roofOver(s));
    if (this.motionFx && this.motionTime(performance.now()) !== null) {
      const { effects, start } = this.motionFx;
      const own = this.effectsOn(s, effects);
      if (own.length) level.effects(own, start);
      this.flyShots();
    }
  }

  /** The cells of level `s` with a drawn floor over them; null: the level over it isn't drawn. While the view turns the
   * walls stand as at whichever end of the turn has the lower level: the slab hides them as they change. */
  private roofOver(s: Storey): Set<string> | null {
    const top = this.turn ? Math.floor(Math.min(this.turn.from, this.turn.to)) : this.shownZ;
    const above = this.storeys[s.z + 1]?.data;
    return above && s.data && s.z + 1 <= top ? roofed(s.data.solids, above.solids) : null;
  }

  /** roofOver() as a key. */
  private builtOn(s: Storey): string {
    const roof = this.roofOver(s);
    return roof ? `under ${[...roof].join(";")}` : "";
  }

  /** The levels drawn given what changed, those above the one shown put at rest (not while the view leaves them), and
   * every one placed. */
  private arrange(): void {
    const top = this.turn ? Math.max(this.shownZ, Math.ceil(this.at)) : this.shownZ;
    for (const s of this.storeys) {
      if (!s.drawn || s.drawn.resting) continue;
      if (s.z > top || !s.data) {
        s.drawn.rest();
        s.built = "";
        continue;
      }
      const built = this.builtOn(s);
      if (s.given === s.data && s.built === built && this.leveled) continue;
      [s.given, s.built] = [s.data, built];
      s.drawn.set(s.data, this.roofOver(s));
    }
    this.place();
  }

  /** Every level at its height. */
  private place(): void {
    const standing = this.inScene();
    for (const { z, drawn } of standing) drawn.place(heightOf(z, this.at), veilOf(z, this.at), dimOf(z, this.at), z === this.shownZ);
    const up = standing.filter((s) => s.drawn.ready || s.z === this.shownZ).sort((a, b) => a.z - b.z);
    this.canvas.dataset.levels = up.map((s) => `${s.z}:${heightOf(s.z, this.at).toFixed(3)}`).join(";");
  }

  /** The levels in the scene, the one shown first, then downwards, then one the view leaves. */
  private inScene(): (Storey & { drawn: Level3D })[] {
    const order = (s: Storey) => (s.z <= this.shownZ ? this.shownZ - s.z : this.storeys.length + s.z);
    return this.storeys.filter((s): s is Storey & { drawn: Level3D } => !!s.drawn && !s.drawn.resting && !!s.data).sort((a, b) => order(a) - order(b));
  }

  private get leveled(): boolean {
    return this.storeys.length > 1;
  }

  /** The fighters, their turns and the callouts of every level. */
  private setEveryone(): void {
    const all = this.storeys.flatMap((s) => (s.data ? [s.data] : []));
    const [c0, r0, cw, rh] = this.level.win;
    const inView = (c: number, r: number) => c >= c0 && r >= r0 && c < c0 + cw && r < r0 + rh;
    this.lying.update(all.flatMap((d) => [...d.lying, ...d.covered]), all.flatMap((d) => d.living), performance.now(), inView);
    const alive = all.flatMap((d) => d.living).filter((e) => inView(e[0], e[1]) && e[2] !== undefined);
    for (const [key, { entry, z }] of this.coming) if (JSON.stringify(this.storeys[z]?.data?.falls[key]) === JSON.stringify(entry)) this.coming.delete(key); // the turn's end came
    const falls = [...all.flatMap((d) => Object.entries(d.falls)).filter(([key]) => !this.coming.get(key)?.on), ...this.begun().map(([key, c]) => [key, c.entry] as [string, FallEntry])];
    if (all.length === this.storeys.length) this.twitches.keep(new Set(falls.map(([key]) => key)));
    this.falling.update(falls, alive.map((e) => e[2]!), performance.now());
    this.setCards();
    this.setCallouts();
  }

  /** The falls between levels of the motion that have begun. */
  private begun(): [string, Coming][] {
    return [...this.coming].filter(([, c]) => c.on);
  }

  /** At `t` of the motion (null: it is over): the bodies whose fall between levels is due go over the edge, once the frame that has
   * them below was painted. */
  private stepComing(t: number | null): void {
    if (!this.coming.size) return;
    const due = [...this.coming].filter(([key, c]) => !c.on && t !== null && t >= c.step.start && this.storeys[c.z]?.data?.living.some((e) => e[2] === key));
    for (const [, c] of due) c.on = true;
    if (t === null) for (const [key, c] of this.coming) if (!c.on) this.coming.delete(key); // one begun goes on till the node has it
    if (due.length) this.setEveryone();
  }

  /** A motion starts (map-3d-motion): its frames, for the cards' moves (from the `living` the levels have); `rest`: how its turn
   * leaves the fallen. */
  play(frames: PlayFrame[], rest: readonly Op[] = []): void {
    const levels = this.storeys.map((s) => ({ id: s.id, z: s.z, living: s.data?.living ?? [] }));
    this.moves = motionOn(levels, frames);
    this.coming = comingOf(this.moves, rest, levels);
    this.dirty = true;
    this.run();
  }

  /** Whether a body still falls (map-3d-ragdoll); its blood may go on after. */
  get fallsNow(): boolean {
    return this.running && this.standing.some((s) => s.fallen?.limp);
  }

  /** The motion's effects from `start` (effect clock), each planned once for the scene's own pieces, on its level. */
  effects(effects: FireEffect[], start: number): void {
    if (!this.leveled) return this.level.effects(effects, start);
    this.motionFx = { effects, start };
    for (const s of this.inScene()) s.drawn.effects(this.effectsOn(s, effects), start);
    this.flyShots();
  }

  /** Level `s`'s own effects, the shots left out (flyShots()). */
  private effectsOn(s: Storey, effects: FireEffect[]): FireEffect[] {
    return effects.filter((e) => (e as { level?: string }).level === s.id && (e.kind as string) !== "shot");
  }

  /** The motion's shots handed to the levels: each once, to the level it leaves when that is drawn, else to the one it
   * ends on; none between two levels that aren't. (Every level's node has every shot; the one whose floor it leaves
   * says where it ends.) */
  private flyShots(): void {
    if (!this.motionFx) return;
    const { effects, start } = this.motionFx;
    const inScene = new Map(this.inScene().map((s) => [s.z, s.drawn]));
    for (const level of inScene.values()) level.dropShots();
    this.flights.clear();
    for (const e of effects as unknown as Rising[]) {
      const from = this.storeys.find((s) => s.id === e.level);
      const rows = from?.data?.solids;
      if (e.kind !== "shot" || !from || !rows || e.from[1] < rows.at[1] || e.from[1] >= rows.at[1] + rows.cells.length) continue;
      const to = e.to_level ?? from.z;
      const rise = (to - from.z) * STOREY;
      const start0 = inScene.get(from.z);
      const host = start0 ?? inScene.get(to);
      host?.effects([{ ...e, y0: start0 ? 0 : -rise, rise } as unknown as FireEffect], start);
    }
  }

  /** The effects gone at once (a key cut the motion short): the motion's, not the burning tiles nor the marks. */
  dropEffects(): void {
    this.motionFx = null;
    for (const s of this.storeys) s.drawn?.dropEffects();
  }

  /** The callouts (the nodes' `calls`, not those of the levels above nor under the floor of the one shown): each hangs over the fighter on its cell (callAt()), unlit, over everything. */
  private setCallouts(): void {
    const calls = this.storeys
      .slice(0, this.shownZ + 1)
      .flatMap((s) => (s.data?.calls ?? []).map((call) => ({ call, z: s.z })))
      .filter(({ call, z }) => this.over(call[0], call[1], z) === "open");
    const key = JSON.stringify(calls);
    if (key === this.shown.callouts) return;
    this.shown.callouts = key;
    this.callouts = calls;
    this.setLabels();
    this.canvas.dataset.callouts = calls.map((c) => c.call[2]).join(";");
    this.dirty = true;
  }

  /** Where a callout about the cell (`col`, `row`) hangs: over the head of the card there now (lying: over it), a
   * living one's before a body's; over the cell when nobody is on it (a trap). */
  private callAt({ call: [col, row], z }: { call: CallEntry; z: number }): THREE.Vector3 {
    const on = this.standing.filter(({ z: level, card: { cell, size } }) => level === z && col >= cell[0] && col < cell[0] + size && row >= cell[1] && row < cell[1] + size);
    const who = on.find((s) => s.card.tag) ?? on[0];
    const down = new THREE.Vector3(0, -CALL_DROP, 0); // it stands on its place, the name tag is centred on it
    return who ? who.body.localToWorld(who.top.clone().add(down)) : new THREE.Vector3(col + 0.5, CALLOUT_HEIGHT + heightOf(z, this.at), row + 0.5);
  }

  /** What is over a cell of level `z` up to the one shown: open air, or a floor. */
  private over(col: number, row: number, z: number): "open" | "floor" {
    return overhead(col, row, z, this.shownZ, (k) => this.airOf(k));
  }

  /** Level `z`'s open air, as a set. */
  private airOf(z: number): ReadonlySet<string> | undefined {
    const solids = this.storeys[z]?.data?.solids;
    if (!solids) return undefined;
    let air = this.air.get(solids);
    if (!air) this.air.set(solids, (air = cellSet(solids.open ?? [])));
    return air;
  }
  private air = new WeakMap<Solids, ReadonlySet<string>>();

  /** The level of the node `id` (none: the one shown). */
  private storeyOf(id?: string): Storey {
    return (id !== undefined && this.storeys.find((s) => s.id === id)) || this.storeys[this.shownZ];
  }

  /** The cells a patch changed on level `id`: kept (the callouts, the fighters' cells), the light told. */
  cells(patch: CellPatch[], id?: string): void {
    const s = this.storeyOf(id);
    // a new actor comes as a patch (their cell's ACTOR flag): the cards read the cells again (the marker, the soil)
    const actorMoved = patch.some(([x, y, , , , flags]) => (flags | (s.grid.at(x, y)?.[3] ?? 0)) & ACTOR);
    s.grid.apply(patch);
    if (actorMoved && this.data) this.setCards();
    s.drawn?.cells(patch);
    this.dirty = true;
  }

  /** The floor's cells a patch changed on level `id` (in the window's cells): drawn again. */
  floor(patch: CellPatch[], id?: string): void {
    this.storeyOf(id).drawn?.floor(patch); // one cut away too: a few cells, and it is ready to come in
  }

  /** The fighters as cards: a standing one leans back facing the camera, a lying one lies flat on their cell. A
   * card is built again only when its own looks change (not its cell, not its lying: pose() places and turns them on
   * every display frame): a turn changes two or three (the actor's soil, a wound), and a picture takes ms to draw. */
  private setCards(): void {
    const everyone = this.cardsNow();
    const stood = new Set(this.standing.map((s) => s.card.key)); // before: a shoe of theirs that goes now is seen to fly
    const cards = everyone.map((c) => c.card);
    const icons = Object.assign({}, ...this.storeys.map((s) => s.data?.icons)) as SceneData["icons"];
    const portraits = Object.assign({}, ...this.storeys.map((s) => s.data?.portraits)) as SceneData["portraits"];
    const sideOverlay = !!this.data?.sideOverlay;
    const shared = JSON.stringify([Object.keys(icons).sort(), Object.keys(portraits).sort(), sideOverlay]); // what every card's looks depend on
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
        return same ? this.recoloured(Object.assign(same, { card })) : this.stand(card, { icons, portraits, sideOverlay }, looks[i]);
      });
      const kept = new Set(this.standing);
      for (const s of was) if (!kept.has(s)) for (const o of [s.body, ...s.dragged.map((d) => d.group)]) this.drop(o);
      this.setLabels();
    }
    everyone.forEach(({ z }, i) => (this.standing[i].z = z));
    for (const { card, fallen } of this.standing) if (card.twitch) fallen?.own?.turn(card.twitch);
    this.sayTwitches();
    this.setDragged();
    this.setLoose(stood);
    this.canvas.dataset.cards = cards.map((c) => [c.key, c.w.toFixed(2), c.h.toFixed(2), c.lying ? 1 : 0, c.tag ? c.label : ""].join(":")).join(";");
    this.canvas.dataset.portraits = cards.flatMap((c) => (c.portrait ? [`${c.key}=${c.portrait}`] : [])).join(";");
    this.canvas.dataset.borders = this.standing.flatMap((s) => (s.border ? [s.card.key] : [])).join(";"); // bordered, not filled
    this.canvas.dataset.sides = sideOverlay ? "1" : "0";
    this.canvas.dataset.soil = cards.flatMap((c) => (c.stain ? [`${c.key}=${stainKey(c.stain)}`] : [])).join(";");
    this.canvas.dataset.lost = this.standing.flatMap((s) => (s.pieces.length ? [`${s.card.key}=${s.pieces.map((p) => p.picture.loose!.root).join(",")}`] : [])).join(";");
    this.canvas.dataset.torn = this.standing.flatMap((s) => (s.clothes ? [`${s.card.key}=${goneOf(s.clothes)}`] : [])).join(";");
    this.canvas.dataset.actor = cards.find((c) => c.actor)?.key ?? "";
    this.canvas.dataset.chest = cards.flatMap((c) => (c.label.trim() && !(c.portrait && portraits?.[c.portrait]) ? [`${c.key}=${c.label.trim()}`] : [])).join(";");
    this.pose(performance.now());
  }

  /** The cards of every level's fighters, each with their level. */
  private cardsNow(): { card: Card; z: number }[] {
    const out: { card: Card; z: number }[] = [];
    const begun = this.begun();
    const own = new Set(begun.map(([key]) => key));
    for (const { data: d, grid, z } of this.storeys) {
      if (!d) continue;
      const here = begun.filter(([, c]) => c.z === z);
      const lying = [...[...d.lying, ...d.covered].filter((e) => !own.has(e[2])), ...here.map(([, c]) => c.lying)];
      const more = <T,>(field: Record<string, T>, of: (c: Coming) => T | null): Record<string, T> => (here.length ? { ...field, ...Object.fromEntries(here.flatMap(([key, c]) => (of(c) ? [[key, of(c)!]] : []))) } : field);
      const falls = more(d.falls, (c) => c.entry);
      for (const card of cardsOf(d.living, lying, d.figures, (c, r) => grid.at(c, r), d.gore, !!d.wet?.light, d.upright, d.portraitOf, falls, more(d.lost, (c) => c.lost), [d.mostCovered, d.spareFace], (key) => this.tornOf(key, d), more(d.twitches, (c) => c.twitch))) out.push({ card, z }); // the cells as patched
    }
    if (!this.leveled) return out;
    // one card a fighter, on whichever level they live
    const alive = new Set(out.filter((c) => c.card.tag).map((c) => c.card.key));
    const seen = new Set<string>();
    return out.filter(({ card }) => {
      if (seen.has(card.key) || (!card.tag && alive.has(card.key))) return false;
      seen.add(card.key);
      return true;
    });
  }

  /** What a fighter's rips on a level's node, and the hand, did to their clothes (null: nothing). */
  private tornOf(key: string, d: SceneData): Torn | null {
    const [rips, bare] = [d.rips?.[key] ?? [], this.hand.bare(key)];
    if (!rips.length && !bare[0] && !bare[1]) return null;
    return { rips, tearing: d.tearing, slip: d.shoesSlip, gore: d.gore, bare };
  }

  /** The shoes that came off (torn-clothes): a hit's by the rips of each level, on the one whose cell they name, whoever wore
   * it; the hand's by the bodies it moved. One of a fighter in `stood` that wasn't off flies, any other lies there. */
  private setLoose(stood: Set<string>): void {
    const kept = new Map<string, LooseShoe>();
    const keep = (id: string, z: number, own: boolean, made: () => LooseShoe | null) => {
      const had = this.loose.get(id);
      const shoe = had && had.z === z && had.own === own ? had : made();
      if (shoe) kept.set(id, shoe);
    };
    const looks = {
      texture: (c: HTMLCanvasElement) => this.texture(c),
      material: (map: THREE.Texture) => this.material(map, CARD_LEAST, { transparent: true, side: THREE.DoubleSide }),
    };
    const scale = (p: Portrait) => (PERSON_CELLS / cardSide(p)) * (PORTRAIT_PX / p.parts!.scale);
    for (const { data: d, z } of this.storeys) {
      for (const [key, rips] of Object.entries(d?.rips ?? {})) {
        const portrait = d!.portraits[d!.portraitOf[key]];
        const torn: Torn = { rips, tearing: d!.tearing, slip: d!.shoesSlip, gore: d!.gore, bare: [false, false] };
        knockedOff(portrait, torn, key).forEach((off, i) => {
          if (!off?.cell) return;
          const id = `${key}/${FEET[i]}`;
          keep(`${id}#${off.seed}`, z, true, () => {
            const room = this.roomOf(z, 1 / CELL);
            const shoe = room && flightOf(off, i, room);
            if (!room || !shoe) return null;
            const flies = stood.has(key) && !this.turn;
            // as it was on the foot when it went: what came after isn't on it
            const then = clothesOf(portrait, { ...torn, rips: rips.slice(0, rips.findIndex((r) => r[2] === off.seed) + 1) }, key, this.standing.find((s) => s.card.key === key)?.card.look)!;
            return new LooseShoe(id, z, flies ? shoe : settled(shoe, room), room, true, then, scale(portrait), looks);
          });
        });
      }
    }
    for (const s of this.standing)
      for (const { thing } of s.dragged)
        thing.shoes?.off.forEach((shoe, i) => {
          if (!shoe || !s.clothes || s.clothes.knocked[i]) return;
          keep(`${thing.id}/${FEET[i]}`, thing.z, false, () => new LooseShoe(`${s.card.key}/${FEET[i]}`, thing.z, shoe, thing.rag.room, false, s.clothes!, scale(s.clothes!.own.portrait), looks));
        });
    for (const [id, shoe] of this.loose) if (kept.get(id) !== shoe) this.drop(shoe.mesh);
    for (const shoe of kept.values()) if (!shoe.mesh.parent) this.scene.add(shoe.mesh);
    this.loose = kept;
    this.canvas.dataset.shoes = [...kept.values()].map((s) => s.hook).join(";");
  }

  /** A display frame of the shoes that fly: whether any did. */
  private stepLoose(now: number): boolean {
    let moving = false;
    for (const shoe of this.loose.values()) moving = shoe.step(now) || moving;
    if (moving) this.canvas.dataset.shoes = [...this.loose.values()].map((s) => s.hook).join(";");
    return moving;
  }

  /** The labels: each card's name tag (the side overlay's: stand() makes the anchors only then), then each callout (labels.ts: the page's text over the canvas). */
  private setLabels(): void {
    const side = this.data?.sideOverlay ? SIDE_TAG : 1;
    this.labelList = [
      ...this.standing
        .filter((s) => s.tag)
        .map((s): Label => ({ key: `t:${s.card.key}`, text: s.card.label, kind: "tag", fg: s.card.colour, bg: "", scale: side })),
      ...this.callouts.map(({ call: [, , text, fg, bg] }, i): Label => ({ key: `c:${i}`, text, kind: "callout", fg, bg, scale: 1 })),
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
    for (const s of this.standing) if (s.tag) places.push([`t:${s.card.key}`, s.tag.visible && s.body.visible ? at(s.tag.getWorldPosition(new THREE.Vector3())) : null]);
    this.callouts.forEach((c, i) => places.push([`c:${i}`, at(this.callAt(c))]));
    const key = places.map(([k, p]) => `${k}@${p ? p.map(Math.round).join(",") : "-"}`).join(";");
    if (key === this.placed) return;
    this.placed = key;
    this.labels.place(places, [w, h]);
  }

  private stand(card: Card, d: Pick<SceneData, "icons" | "portraits" | "sideOverlay">, looks: string): Standing {
    const portrait = card.portrait ? d.portraits[card.portrait] : undefined;
    const whole = card.fall ? cutOf(portrait) : null;
    const clothes = clothesOf(portrait, card.torn, card.key, card.look);
    const cut = whole && wornCut(whole, clothes);
    const fallen = cut ? new Body(cut, card.fall!, card.key, card.stain, make, d.sideOverlay, card.lost, card.look, this.ownOf(card, cut)) : null;
    fallen?.draw(this.falling.since(card.key, performance.now()), performance.now());
    const picture = fallen?.canvas ?? cardCanvas(card, d.icons, make, d.portraits, clothes);
    const [cx, cz] = [card.cell[0] + card.size / 2, card.cell[1] + card.size / 2];
    const px = card.w / (portrait ? cardSide(portrait) : picture.width); // a pixel of the picture, in cells
    // a portrait's arm held up reaches over the card's height
    const [w, h] = portrait && !fallen ? [picture.width * px, picture.height * px] : [card.w, card.h];
    const box: Box = fallen ? bodyBox(fallen, px) : [-w / 2, 0, w / 2, h];
    const { mesh, border } = this.plate(card, picture, d.sideOverlay && portrait ? (fallen?.border ?? borderCanvas(portrait, make)) : null, box, px);
    const material = mesh.material as THREE.ShaderMaterial;
    if (d.sideOverlay && !portrait) {
      const c = new THREE.Color(card.colour);
      material.uniforms.sideInk.value.set(c.r, c.g, c.b, 1); // unlit, one colour (side-overlay)
    }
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
    const pieces = (fallen?.pieces ?? []).map((of): Plate => {
      const own = this.plate(card, of.canvas, of.border, [0, 0, of.canvas.width * px, of.canvas.height * px], px);
      const shadow = flat(new THREE.CircleGeometry(1, 24).scale(1, SHADE_FLAT, 1), "#000000", SHADE_ALPHA, POOL_Y);
      mesh.add(own.mesh);
      body.add(shadow);
      return { picture: of, shadow, ...own };
    });
    this.scene.add(body);
    return { card, z: 0, clothes, fallen, border, pieces, dragged: [], shades: [], line: null, ghost: false, hidden: false, looks, body, mesh, picture, feet, marker, tag, topStand, top: topStand.clone(), litAt: `${cx},${cz}` };
  }

  /** What the body of `card` does by itself: what it did, when this is its card made again. */
  private ownOf({ key, fall, lost, twitch }: Card, cut: Cut): Twitch | null {
    if (!fall || !twitch) return null;
    const now = performance.now();
    return this.twitches.of(key, fall, lost, (whole) => fallOf(cut, fall, whole ? null : lost), twitch, this.falling.since(key, now), now);
  }

  /** `s` kept, its border in the colour its card has now (a body's looks leave it out: looksOf()). */
  private recoloured(s: Standing): Standing {
    const c = new THREE.Color().setStyle(s.card.colour, THREE.NoColorSpace);
    for (const { border } of [s, ...s.pieces, ...s.dragged]) if (border) (border.material as THREE.ShaderMaterial).uniforms.sideInk.value.set(c.r, c.g, c.b, 1);
    return s;
  }

  /** A picture as a card's plane, `box` on it (`px` cells a pixel), with its `outline` behind it. */
  private plate(card: Card, picture: HTMLCanvasElement, outline: HTMLCanvasElement | null, box: Box, px: number): Pick<Plate, "mesh" | "border"> {
    const material = this.material(this.texture(picture), CARD_LEAST, { transparent: true, side: THREE.DoubleSide });
    const mesh = new THREE.Mesh(plate(box, [card.cell[0] + card.size / 2, card.cell[1] + card.size / 2]), material);
    mesh.renderOrder = 3;
    const border = outline ? this.border(card, outline, box, BORDER_PX * px) : null;
    if (border) mesh.add(border);
    return { mesh, border };
  }

  /** A portrait's border in the side overlay: `canvas` (borderCanvas(), or a body's) unlit in the side's colour, `out`
   * cells wider than the picture's `box` on every side, just behind it; the picture stays as the world lights it. A
   * child of the card: it moves and folds with it. */
  private border(card: Card, canvas: HTMLCanvasElement, [x0, y0, x1, y1]: Box, out: number): THREE.Mesh {
    const material = this.material(this.texture(canvas), 0, { transparent: true, side: THREE.DoubleSide });
    const c = new THREE.Color().setStyle(card.colour, THREE.NoColorSpace); // a display value, as it goes out
    material.uniforms.sideInk.value.set(c.r, c.g, c.b, 1);
    const centre: [number, number] = [card.cell[0] + card.size / 2, card.cell[1] + card.size / 2];
    const mesh = new THREE.Mesh(plate([x0 - out, y0 - out, x1 + out, y1 + out], centre), material);
    mesh.position.z = -BORDER_BACK;
    mesh.renderOrder = 3; // with the cards, drawn far to near: after those behind it, before its own picture
    return mesh;
  }

  /** Every card placed and turned at `now`: its cell (the motion's slide and hop, map-3d-motion), the strike's lunge,
   * the frame's flash, and its turn between standing and lying on the lying clock (lying.ts); its height and what it
   * is from the level shown (map-3d-levels): there, a ghost, or a silhouette behind the slab. */
  private pose(now: number): void {
    const t = this.motionTime(now);
    const angles = this.lying.keyAngles(now);
    const places: string[] = [];
    const lits: string[] = [];
    const tags: string[] = [];
    const rings: string[] = [];
    const ghosts: string[] = [];
    const silhouettes: string[] = [];
    let bodies = 0;
    for (const { drawn, z } of this.storeys) {
      if (!drawn) continue;
      const drops = this.hand.smears.level(z).drops; // the dragged bodies' (map-3d-smears)
      drawn.spurts = drops.map((d) => ({ at: [d.x, d.y, d.z], size: (d.size * DROP_FAT) / POOL_PX, ink: [d.ink[0] / 255, d.ink[1] / 255, d.ink[2] / 255] }));
      drawn.bled = [];
    }
    for (const s of this.standing) {
      const { card } = s;
      const at = this.placeOf(s, now, t);
      const airborne = at.level > s.z && !!s.fallen; // a body between two levels
      const centre: [number, number] = [at.x + card.size / 2, at.z + card.size / 2];
      const [lx, lz] = lungeAt(this.moves, card.key, centre, t);
      const [low, high] = [at.from, at.to].map((p) => heightOf(p[2], this.at) + this.lift(p) * (1 - this.fold.e));
      const y = low + (high - low) * at.way + at.y;
      s.body.position.set(centre[0] + lx, y, centre[1] + lz);
      // how far they are over the level shown: from 0 (one of it, or below) to 1 (a ghost, a body not drawn at all)
      const up = Math.min(1, Math.max(0, at.level - this.at));
      s.ghost = up > 0.5;
      if (s.ghost && (card.tag || airborne)) ghosts.push(card.key);
      // the turn: 0 standing, 1 lying flat toward the side (the angle's sign); the lying clock knows every lying
      // card (one never drawn standing lies at once), and a turn just started reads 0 (not in keyAngles())
      const angle = angles.get(card.key) ?? 0;
      if (s.fallen) this.collapse(s, s.fallen, now, bodies++ % STACK);
      const share = s.fallen ? s.fallen.tip : Math.min(1, Math.abs(angle) / (Math.PI / 2));
      const side = s.fallen ? card.side : angle < 0 ? -1 : 1;
      const foot = FOOT_AHEAD * card.size;
      // the tactical transition's fold (map-3d-tactical-transition): a standing card turns down about its foot to
      // the north, shrinking to its footprint, so it ends lying where the flat map writes the label
      const e = this.fold.e;
      const qStand = new THREE.Quaternion().setFromEuler(new THREE.Euler(-(LEAN + (90 - LEAN) * e) * RAD, 0, 0));
      const qLie = new THREE.Quaternion().setFromAxisAngle(Y_AXIS, -side * (Math.PI / 2)).multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, 0)));
      const pStand = new THREE.Vector3(0, FOLD_Y * e, foot + (card.size / 2 - foot) * e);
      const sStand = new THREE.Vector3(1 + (card.size / card.w - 1) * e, 1 + (card.size / card.h - 1) * e, 1);
      const pLie = new THREE.Vector3(0, 0.03, card.h / 2).applyAxisAngle(Y_AXIS, -side * (Math.PI / 2));
      if (!s.fallen) {
        s.mesh.quaternion.slerpQuaternions(qStand, qLie, share);
        s.mesh.position.lerpVectors(pStand, pLie, share);
        s.mesh.scale.lerpVectors(sStand, ONE, share);
      }
      for (const f of s.feet) f.visible = share < 0.5 && card.tag && !s.ghost && !card.fall?.[7]; // nothing flat under one in the air
      s.marker.visible = card.actor && !s.ghost; // set on every update: a new actor needs no rebuild
      for (const o of [...s.feet, s.marker]) ((o as THREE.Mesh).material as THREE.MeshBasicMaterial).opacity = (o.userData.alpha as number) * this.fold.fade * (1 - up);
      // a fighter down keeps their name: the tag (and a callout) comes down over the middle of the lying card
      s.top.lerpVectors(s.topStand, new THREE.Vector3(pLie.x, LYING_TAG, pLie.z), share);
      s.tag?.position.copy(s.top);
      // the light is read where the card stands now (its cell's middle), not where it was made
      const litAt = `${centre[0].toFixed(3)},${centre[1].toFixed(3)}`;
      if (litAt !== s.litAt) {
        s.litAt = litAt;
        for (const mesh of meshesOf(s)) {
          const lit = mesh.geometry.getAttribute("lit") as THREE.BufferAttribute;
          for (let i = 0; i < lit.count; i++) lit.setXY(i, centre[0], centre[1]);
          lit.needsUpdate = true;
        }
      }
      lits.push(`${card.key}:${s.litAt}`);
      // a frame's flash on the cards of the flashed cells
      const cells: [number, number][] = [];
      for (let i = 0; i < card.size; i++) for (let j = 0; j < card.size; j++) cells.push([Math.round(at.x) + i, Math.round(at.z) + j]);
      const z = Math.round(at.level); // the level they are on, or nearest to
      const below = this.leveled && z < this.shownZ;
      const lies = s.dragged.find((d) => d.thing.piece < 0)?.mesh.position; // ... or were dragged to
      if (lies) cells.splice(0, cells.length, [Math.floor(lies.x), Math.floor(lies.z)]);
      s.hidden = below && cells.every(([c, r]) => this.over(c, r, z) === "floor");
      if (s.tag) s.tag.visible = !s.hidden;
      if (s.tag?.visible) tags.push(card.key);
      if (s.feet[1]?.visible) rings.push(card.key); // the side's ring (the overlay's)
      const flash = airborne ? null : flashAt(this.moves, cells, t, z); // the landing cell's isn't theirs yet
      const on = this.storeys[z]?.drawn;
      const lit = on && !on.resting ? on : null; // a ghost has no light: their level isn't drawn
      // a ghost: a living fighter on a level above, faded out by the tactical view; their dead aren't drawn, but one who falls from there
      const seen = card.tag || airborne ? 1 - (1 - GHOST * this.fold.fade) * up : 1 - up;
      const shine = ({ material }: THREE.Mesh, veil: number) => {
        const { uniforms } = material as THREE.ShaderMaterial;
        [uniforms.mul.value, uniforms.scr.value] = lit ? [lit.mul, lit.scr] : [this.plainMul, this.plainScr]; // made again when the level's shape changes
        (uniforms.cells.value as THREE.Vector2).set(Math.max(1, this.level.cols), Math.max(1, this.level.rows));
        uniforms.dim.value = dimOf(at.level, this.at);
        uniforms.veil.value = veil;
        const tint = uniforms.tint.value as THREE.Vector4;
        if (flash) {
          const c = new THREE.Color(flash[0]);
          tint.set(c.r, c.g, c.b, Math.min(1, flash[1]) * 0.85);
        } else tint.set(0, 0, 0, 0);
      };
      for (const mesh of everyMesh(s)) {
        shine(mesh, seen);
        (mesh.material as THREE.ShaderMaterial).depthWrite = !s.ghost;
      }
      s.mesh.visible = seen > 0; // and its pieces with it
      for (const d of s.dragged) {
        d.group.visible = seen > 0;
        d.group.position.y = heightOf(s.z, this.at);
        d.group.scale.y = 1 - this.fold.e * (1 - FLATTENED); // it lies on the floor as the camera comes over it
        d.shadow.material.opacity = d.shade * seen * this.fold.fade;
      }
      for (const border of [s.border, ...s.pieces.map((p) => p.border), ...s.dragged.map((d) => d.border)]) {
        if (!border) continue;
        const m = border.material as THREE.ShaderMaterial;
        m.uniforms.veil.value = seen;
        m.depthWrite = !s.ghost;
      }
      if (s.fallen?.bled) {
        if (!airborne) this.bleed(s, s.fallen, lit);
        for (const { shadow } of s.pieces) (shadow.material as THREE.MeshBasicMaterial).opacity *= seen * this.fold.fade;
      }
      this.ghostLine(s, y, card.tag ? up : 0);
      // one who fell between levels is seen through the edges in front of them as they are, from the moment they pass one
      const fell = !!s.fallen && !!card.fall?.[7];
      const shaded = (below || (fell && airborne && at.level < this.shownZ)) && !s.hidden;
      this.silhouette(s, shaded ? this.fold.fade : 0, fell);
      if (shaded && fell) for (const shade of s.shades) shine(shade, THROUGH * this.fold.fade);
      if (shaded) silhouettes.push(card.key);
      places.push(`${card.key}:${s.body.position.x.toFixed(3)},${y.toFixed(3)},${s.body.position.z.toFixed(3)},${(side * share).toFixed(2)},${flash ? flash[0] : ""}`);
    }
    for (const shoe of this.loose.values()) {
      const on = this.storeys[shoe.z]?.drawn;
      shoe.place(heightOf(shoe.z, this.at));
      shoe.mesh.visible = !!on && !on.resting && this.fold.fade > 0;
      if (!on) continue;
      const { uniforms } = shoe.mesh.material;
      [uniforms.mul.value, uniforms.scr.value] = [on.mul, on.scr];
      (uniforms.cells.value as THREE.Vector2).set(Math.max(1, this.level.cols), Math.max(1, this.level.rows));
      uniforms.dim.value = dimOf(shoe.z, this.at);
      uniforms.veil.value = veilOf(shoe.z, this.at) * this.fold.fade; // the flat map has none
    }
    for (const { drawn, z } of this.storeys) if (drawn) this.hand.smears.level(z).bled(drawn.bled);
    this.canvas.dataset.falls = this.standing.flatMap((s) => (s.fallen ? [`${s.card.key},${s.fallen.still ? "rest" : "running"}`] : [])).join(";");
    this.canvas.dataset.places = places.join(";");
    this.canvas.dataset.lit = lits.join(";"); // where each card's light is read
    this.canvas.dataset.tags = tags.join(";"); // the cards whose name tag shows
    this.canvas.dataset.rings = rings.join(";"); // ... and whose side ring
    this.canvas.dataset.ghosts = ghosts.join(";"); // the fighters on the levels above
    this.canvas.dataset.silhouettes = silhouettes.join(";"); // ... and those below seen through open air
  }

  /** Where a fighter is at `now`, `t` of the motion: as the motion has it, but for one who fell between levels, whose body falls on
   * its own time. */
  private placeOf({ card, z, fallen }: Standing, now: number, t: number | null): CardPlace {
    const coming = this.coming.get(card.key);
    const drop = card.fall?.[7];
    const since = drop ? this.falling.since(card.key, now) : Infinity;
    if (fallen && drop && (coming || since < airOf(card.fall!))) return droppedAt(drop, coming?.step.to ?? card.cell, z, since);
    const then = coming && t !== null ? Math.min(t, coming.step.start) : t; // at the edge until it goes: never a card on the way down
    return cardAt(this.moves, card.key, card.cell, z, then, (p) => this.lift(p) > 0);
  }

  /** A body's picture and its card at `now` (map-3d-ragdoll): the pose of the time since it fell. The card tips from its
   * lean back onto the floor about its foot, which stays where they stood but for what the blow carries it up or down the
   * map: the body lies where it fell. One killed lying is flat throughout, the middle of the card they lay on on their
   * cell's. The tactical transition lays it flat sooner. What came off lies on the same plane, each piece's own card
   * where its canvas is. `under`: how many bodies lie over it, where they cross. */
  private collapse(s: Standing, body: Body, now: number, under: number): void {
    if (!body.still && body.draw(this.falling.since(s.card.key, now), now))
      for (const m of [s.border, ...meshesOf(s), ...s.pieces.map((p) => p.border)]) if (m) ((m.material as THREE.ShaderMaterial).uniforms.map.value as THREE.Texture).needsUpdate = true;
    const flat = Math.max(body.tip, this.fold.e);
    const px = s.card.w / cardSide(body.whole.portrait);
    const foot = this.footOf(s, body);
    const pitch = body.pitch * (1 - this.fold.e) * RAD; // in the air, about the card's middle
    const half = (body.lay ?? 0) * px;
    s.mesh.quaternion.setFromAxisAngle(X_AXIS, pitch - (LEAN + (90 - LEAN) * flat) * RAD);
    s.mesh.position.set(0, (BODY_Y - under * STACK_STEP) * flat - half * Math.sin(pitch), foot - half * (1 - Math.cos(pitch)));
    const unit = px * body.unit; // one of the fall's, in cells
    s.pieces.forEach(({ picture, mesh, shadow }, i) => {
      const [x, y] = picture.foot;
      mesh.position.set(-x * px, (RIM_PX - y) * px, (i + 1) * PIECE_GAP + picture.lift * px);
      const [east, south, up] = picture.over;
      shadow.position.set(east * unit, POOL_Y, south * unit);
      shadow.scale.setScalar(SHADE_R * unit);
      (shadow.material as THREE.MeshBasicMaterial).opacity = SHADE_ALPHA * Math.min(1, up / SHADE_AT);
      shadow.visible = !body.still && up > 0 && body.landed;
    });
  }

  /** A display frame of what the bodies at rest do by themselves (map-3d-ragdoll): of those whose picture changes, on a level
   * that is drawn and not in the hand, the one that waited longest drawn; whether there was one. */
  private stepTwitches(now: number): boolean {
    let [first, since]: [Standing | null, number] = [null, Infinity];
    for (const s of this.standing) {
      const own = s.fallen?.own;
      const on = this.storeys[s.z]?.drawn;
      if (!own || s.fallen!.limp || !on || on.resting || s.dragged.some((d) => d.thing.piece < 0)) continue;
      const due = own.due(now);
      if (due !== null && due < since) [first, since] = [s, due];
    }
    if (!first) return false;
    first.fallen!.stir(now);
    for (const m of [first.mesh, first.border]) if (m) ((m.material as THREE.ShaderMaterial).uniforms.map.value as THREE.Texture).needsUpdate = true;
    this.sayTwitches();
    return true;
  }

  private sayTwitches(): void {
    this.canvas.dataset.twitches = this.standing.flatMap((s) => (s.fallen?.own ? [`${s.card.key},${s.fallen.own.pictures}`] : [])).join(";");
  }

  /** How far south of its cell's middle a body's card has its foot. One killed as an earlier fall from standing left them lies where that one's
   * card has it: the solver's own foot is a hair off the card's. */
  private footOf(s: Standing, body: Body): number {
    const px = s.card.w / cardSide(body.whole.portrait);
    if (body.lay !== null && firstOf(body.entry)[4]) return body.lay * px + FOOT_AHEAD * s.card.size - FOOT * body.unit * px;
    return body.lay === null ? FOOT_AHEAD * s.card.size + body.carry * px : (body.lay + RIM_PX) * px;
  }

  /** A body's blood given to the level it lies on (`lit`): its drops in the air, and its pools, which are one stain with that
   * level's floor's. */
  private bleed(s: Standing, body: Body, lit: Level3D | null): void {
    if (!lit) return;
    const { x, z } = s.body.position;
    const unit = (s.card.w / cardSide(body.whole.portrait)) * body.unit;
    const inks = body.shades.map((c) => [c >> 16, (c >> 8) & 255, c & 255] as [number, number, number]);
    const { drops, floor, box, painted } = body.bled!;
    if (!body.still)
      for (const d of drops) lit.spurts.push({ at: [x + d.x * unit, d.z * unit, z + d.y * unit], size: d.size * unit, ink: inks[d.shade - 1].map((v) => v / 255) as [number, number, number] });
    const ink = [0, 1, 2].map((k) => inks.reduce((sum, c) => sum + c[k], 0) / inks.length) as [number, number, number];
    lit.bled.push({ key: s.card.key, floor, side: SIDE, box, painted, x, z, unit, ink, death: cause(body.entry, body.lost ?? undefined)!, ages: s.card.look.mat === "blood" });
  }

  /** How much higher than their level a fighter at `p` stands: half the steps' height on a stair. */
  private lift([c, r, z]: Place): number {
    const s = this.storeys[z];
    const up = s?.data?.solids.up;
    if (!up?.some(([x, y]) => x === c && y === r)) return 0;
    return (s.drawn && !s.drawn.resting ? s.drawn.stairs : stairHeight(false)) / 2;
  }

  /** The line from a ghost `y` over the level shown down to its floor, in their side's colour (`up`: how much of a
   * ghost they are, 0 none). */
  private ghostLine(s: Standing, y: number, up: number): void {
    if (up > 0 && !s.line) {
      const down = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, -1, 0)]);
      s.line = new THREE.Line(down, new THREE.LineBasicMaterial({ color: s.card.colour, transparent: true, depthWrite: false }));
      s.line.renderOrder = 3;
      s.body.add(s.line);
    }
    if (!s.line) return;
    s.line.visible = up > 0;
    s.line.scale.y = Math.max(0.001, y - HOVER_Y);
    (s.line.material as THREE.LineBasicMaterial).opacity = up * LINE_ALPHA * this.fold.fade;
  }

  /** The card's silhouette at `share` of its opacity (0: none): the card again, in their side's colour, only where
   * something is in front of it. A child of the card, so it moves and folds with it. */
  private silhouette(s: Standing, share: number, itself = false): void {
    for (const mesh of share > 0 ? everyMesh(s) : []) {
      if (mesh.userData.shade) continue;
      mesh.userData.shade = true;
      const map = (mesh.material as THREE.ShaderMaterial).uniforms.map.value as THREE.Texture;
      const material = this.material(map, 0, { transparent: true, side: THREE.DoubleSide, depthWrite: false, depthFunc: THREE.GreaterDepth });
      const c = new THREE.Color().setStyle(s.card.colour, THREE.NoColorSpace); // a display value, as it goes out
      material.uniforms.sideInk.value.set(c.r, c.g, c.b, 1);
      const shade = new THREE.Mesh(mesh.geometry, material);
      shade.renderOrder = 2; // before the cards: only the floors and what stands on them are in front of it
      mesh.add(shade);
      s.shades.push(shade);
    }
    for (const shade of s.shades) {
      shade.visible = share > 0 && ((shade.parent as THREE.Mesh).material as THREE.Material).visible; // not the card's of a body dragged away
      const { uniforms } = shade.material as THREE.ShaderMaterial;
      uniforms.veil.value = SILHOUETTE * share;
      (uniforms.sideInk.value as THREE.Vector4).w = itself ? 0 : 1;
    }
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
    const key = JSON.stringify([l.cam, l.tactical, m.cw, m.lh, m.dpr, box[2], box[3], this.level.floorRev, this.hand.smears.level(this.shownZ).rev, d.bg]);
    if (key === this.sheetKey && this.sheetMesh) return this.stepSheet(now);
    const [c0, r0, cw, rh] = l.cam;
    const offset: [number, number] = [l.tactical[0] - 2 * c0, l.tactical[1] - r0];
    const sized = this.sheetMap.size.join();
    this.sheetMap.setup(m, chars, lines, offset, d.bg);
    const [w, h] = this.sheetMap.size;
    for (const c of [this.sheetUnder, this.sheetOver, this.sheetLines, this.sheetWet]) if (c.width !== w || c.height !== h) [c.width, c.height] = [w, h];
    const g = this.sheetGround;
    g.airborne = true;
    g.smears = this.hand.smears.level(this.shownZ);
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
    this.sheetMap.ground = { under: this.sheetUnder, over: lit ? this.sheetOver : null, paths: lined ? this.sheetLines : null, tops: g.tops, liquid };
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
    for (const m of [this.sheetMesh, ...this.standing.flatMap((s) => [...everyMesh(s), ...s.shades])]) if (m) this.foldMaterial(m.material as THREE.ShaderMaterial);
    if (this.sheetMesh) {
      const u = (this.sheetMesh.material as THREE.ShaderMaterial).uniforms;
      u.alpha.value = f.outside;
      // at the morph's end the sheet lies on the flat canvas's pixels: read as the page shows that canvas (whole
      // texels, its buffer stretched over its box with no filtering), before it filtered (it was moving)
      u.map.value = f.e >= NEAR_FROM ? this.sheetNear : this.sheetTex;
    }
    for (const s of this.inScene()) s.drawn.applyFold();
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
    // the far walls' height, whole when the level's all in view; closer it shrinks with the view, so that a zoom step
    // stays a share of the distance
    const wall = rh >= this.level.rows ? WALL_ROOM : Math.min(WALL_ROOM, rh * WALL_SHARE);
    const points = [
      [c0, 0, r0],
      [c0 + cw, 0, r0],
      [c0, 0, r0 + rh],
      [c0 + cw, 0, r0 + rh],
      [c0, wall, r0],
      [c0 + cw, wall, r0],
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
    const look = this.sight?.look ?? target;
    const key = `${[...target, ...look].join()}|${w},${h}`;
    if (key !== this.goalKey) {
      const resized = !this.goalKey || this.goalKey.split("|")[1] !== `${w},${h}`;
      this.goalKey = key;
      this.goal = this.fit(look);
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

  /** The view's own looks over the floor's cells of level `id` (the cursor), `changed` drawn again. */
  dress(look: ((x: number, y: number, cell: Cell) => Cell) | null, changed: [number, number][], id?: string): void {
    const s = this.storeyOf(id);
    if (this.dressed.z !== s.z) {
      const before = this.storeys[this.dressed.z]?.drawn;
      if (before) before.floorMap.dress = null; // the cells it leaves are in the caller's list for that level
    }
    this.dressed = { z: s.z, look };
    s.drawn?.dress(look, changed);
  }

  /** The cell of level `id` under the mouse, outlined on its floor (null: none). */
  outline(cell: [number, number] | null, id?: string): void {
    if (this.outlined) this.drop(this.outlined);
    this.outlined = null;
    if (cell) {
      const [x, z] = cell;
      const corners = [[x, z], [x + 1, z], [x + 1, z + 1], [x, z + 1]].map(([a, b]) => new THREE.Vector3(a, HOVER_Y, b));
      const line = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(corners), new THREE.LineBasicMaterial({ color: HOVER_INK }));
      line.renderOrder = 2;
      const s = this.storeyOf(id);
      line.position.y = 2 * this.lift([x, z, s.z]); // on a stair, round its last step
      (s.drawn?.group ?? this.scene).add(line); // it moves with its level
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
    if (this.turn) {
      const over = this.turn.step(now);
      this.at = this.turn.at;
      if (over) this.turned();
      moved = true;
    }
    if (this.transition) {
      this.morphFrame(now, true); // the camera posed over the steer's, the fold set (the cards' pose reads it)
      moved = true;
    }
    moved = this.stepLevels(now) || moved;
    moved = this.stepDragged(now) || moved;
    moved = this.stepLoose(now) || moved;
    moved = this.stepTwitches(now) || moved;
    // map-3d-motion: the cards while a motion plays (and once at its end), a turn; then the effects (map-3d-vfx)
    const t = this.motionTime(now);
    this.stepComing(t);
    const turning = this.lying.moving(now) || this.standing.some((s) => s.fallen && !s.fallen.still);
    if (t !== null || this.moves || turning || this.turning || moved) {
      this.turning = turning;
      if (t === null) this.moves = null; // the motion over: every card at its cell as the node has it
      this.pose(now);
      moved = true;
    }
    let room = MAX_VFX; // the pieces' cap is the scene's: the level shown takes its own first
    for (const { drawn } of this.inScene()) {
      moved = drawn.stepEffects(now, moved, room);
      room -= drawn.drawnPieces;
    }
    if (!moved) return;
    this.dirty = false;
    this.renderer.render(this.scene, this.camera);
    this.sweep();
    this.canvas.dataset.calls = String(this.renderer.info.render.calls); // the draw calls of the last render
    this.placeLabels(); // after the render: the cards' and the camera's matrices are this frame's
    this.renders++;
    this.canvas.dataset.renders = String(this.renders);
  }

  // ------------------------------------------------------------ the grab mode (map-3d-drag)

  /** What the hand moved drawn on the cards there are now, and not where its fall left it; what stands told to it. */
  private setDragged(): void {
    this.hand.stands(({ z, unit }) => this.roomOf(z, unit));
    for (const s of this.standing) {
      const things = s.fallen ? this.hand.of(s.card.key).filter((t) => t.cause === cause(s.card.fall ?? undefined, s.card.lost ?? undefined)) : [];
      for (const d of s.dragged)
        if (!things.includes(d.thing)) {
          s.shades = s.shades.filter((shade) => shade.parent !== d.mesh);
          this.drop(d.group);
        }
      const had = new Map(s.dragged.map((d) => [d.thing, d]));
      s.dragged = things.map((t) => had.get(t) ?? this.draggedOf(s, s.fallen!, t));
      const away = new Set(things.map((t) => t.piece));
      [{ mesh: s.mesh, border: s.border }, ...s.pieces].forEach(({ mesh, border }, i) => {
        for (const m of [mesh, border]) if (m) (m.material as THREE.Material).visible = !away.has(i - 1);
      });
    }
    this.canvas.dataset.dragged = this.hand.hook();
  }

  /** `thing`'s meshes: its picture is what is left of the body, or the piece, that `s` shows. */
  private draggedOf(s: Standing, body: Body, thing: Thing): DragMesh {
    const ink = new THREE.Color().setStyle(s.card.colour, THREE.NoColorSpace);
    const made = new DragMesh(thing, thing.piece < 0 ? body : body.pieces[thing.piece], {
      texture: (c) => this.texture(c),
      picture: (map) => this.material(map, CARD_LEAST, { transparent: true, side: THREE.DoubleSide }),
      border: (map) => {
        const material = this.material(map, 0, { transparent: true, side: THREE.DoubleSide });
        material.uniforms.sideInk.value.set(ink.r, ink.g, ink.b, 1);
        return material;
      },
    });
    made.paint(this.hand.rank(thing));
    this.scene.add(made.group);
    return made;
  }

  /** What stands on level `z` for a body with `unit` cells to one of its units; null: the level hasn't come. */
  private roomOf(z: number, unit: number): Room | null {
    const solids = this.storeys[z]?.data?.solids;
    if (!solids) return null;
    let made = this.rooms.get(solids);
    if (!made) this.rooms.set(solids, (made = new Map()));
    let room = made.get(unit);
    if (!room) made.set(unit, (room = Room.of(solids, 1 / unit)));
    return room;
  }

  /** The point under the mouse on the plane so high over level `z`'s floor, in cells. */
  private overAt(z: number): Over {
    const [w, h] = this.size;
    this.ray.setFromCamera(new THREE.Vector2((this.mouse[0] / w) * 2 - 1, 1 - (this.mouse[1] / h) * 2), this.camera);
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0));
    const at = new THREE.Vector3();
    return (high) => {
      plane.constant = -(high + heightOf(z, this.at));
      return this.ray.ray.intersectPlane(plane, at) ? [at.x, at.z] : null;
    };
  }

  /** A display frame of what the hand moves: whether anything did. */
  private stepDragged(now: number): boolean {
    const { held } = this.hand;
    const moving = this.hand.frame(now, held ? this.overAt(held.z) : () => null);
    if (!moving) return false;
    if (this.hand.shed) this.setCards(); // that foot is bare now, and a shoe more flies
    for (const s of this.standing) for (const d of s.dragged) d.paint(this.hand.rank(d.thing));
    this.canvas.dataset.dragged = this.hand.hook();
    return true;
  }

  /** The body or the piece a press at (`x`, `y`) (CSS pixels) would take: on the level shown, at rest, whatever stands or lies
   * before it; the last taken first, then the nearest. */
  private reached(x: number, y: number): Reached | null {
    const [w, h] = this.size;
    if (!w || !h || this.turn || this.transition) return null;
    this.ray.setFromCamera(new THREE.Vector2((x / w) * 2 - 1, 1 - (y / h) * 2), this.camera);
    this.scene.updateMatrixWorld();
    let best: (Reached & { order: number; far: number }) | null = null;
    const offer = (r: Reached, order: number, far: number) => {
      if (!best || order > best.order || (order === best.order && far < best.far)) best = { ...r, order, far };
    };
    const floor = heightOf(this.shownZ, this.at);
    const cells = ({ point }: THREE.Intersection): V => [point.x, point.y - floor, point.z];
    for (const s of this.standing) {
      if (!s.fallen?.still || s.card.tag || s.z !== this.shownZ) continue; // the dead alone: one downed may get up
      const away = new Set(s.dragged.map((d) => d.thing.piece));
      for (const d of s.dragged) {
        const hit = this.ray.intersectObject(d.mesh, false)[0];
        if (!hit) continue;
        const at = cells(hit);
        if (d.picture.partAt(inUnits(at, d.thing.unit), MISS) !== null) offer({ s, piece: d.thing.piece, dragged: d, at }, d.thing.order, hit.distance);
      }
      const whole = [{ mesh: s.mesh, picture: s.picture }, ...s.pieces.map((p) => ({ mesh: p.mesh, picture: p.picture.canvas }))];
      whole.forEach(({ mesh, picture }, i) => {
        if (away.has(i - 1)) return;
        const hit = this.ray.intersectObject(mesh, false)[0];
        if (hit?.uv && inkAt(picture, hit.uv.x, hit.uv.y, MISS)) offer({ s, piece: i - 1, dragged: null, at: cells(hit) }, 0, hit.distance);
      });
    }
    return best;
  }

  /** Whether a press there would take a body. */
  canGrab(x: number, y: number): boolean {
    return this.reached(x, y) !== null;
  }

  /** The body under (`x`, `y`) taken by the part there, lifted or not; whether there was one. */
  grab(x: number, y: number, lifting: boolean): boolean {
    const hit = this.reached(x, y);
    if (!hit) return false;
    const { s, piece, at } = hit;
    const body = s.fallen!;
    const thing = hit.dragged?.thing ?? this.lying3d(s, body, piece);
    if (!thing) return false;
    const dragged = hit.dragged ?? this.draggedOf(s, body, thing);
    const place = inUnits(at, thing.unit);
    const on = dragged.picture.placeAt(place, MISS);
    const name = on?.name ?? null;
    const line = body.whole.portrait.parts!.shoes?.from ?? Infinity;
    const shoe = on?.name.endsWith("lower_leg") && on.row >= line - SHOE_TOP ? FEET.findIndex((side) => on.name.startsWith(side)) : -1;
    this.mouse = [x, y];
    this.hand.take(thing, name || nearestPart(thing.rag, place, name === ""), place, lifting, this.overAt(thing.z), shoe);
    if (!hit.dragged) s.dragged.push(dragged);
    this.setDragged();
    this.touch();
    return true;
  }

  /** A body that was never moved, or a piece of it, as the solver takes it: lying where and as the card shows it. */
  private lying3d(s: Standing, body: Body, piece: number): Thing | null {
    const { key, cell, size, w } = s.card;
    const px = w / cardSide(body.whole.portrait);
    const unit = px * body.unit;
    const room = this.roomOf(s.z, unit);
    if (!room) return null;
    const fall = fallAt(body.whole, body.entry, Infinity, body.lost);
    const loose = piece < 0 ? null : fall.loose[piece];
    // where the card's plane has the fall's zero: collapse()'s place, flat, with the foot a rim over its lower edge
    const from: [number, number] = [(cell[0] + size / 2) / unit, (cell[1] + size / 2 + this.footOf(s, body) - RIM_PX * px) / unit - FLOOR];
    const rag = new Rag(fall, from, room, loose, this.lift([cell[0], cell[1], s.z]) / unit, body.shown ?? fall);
    const own = loose ? `${key}/${loose.root}` : key;
    const blood = this.bloodOf(s, body, rag, unit, own);
    const { shoes: worn, layers } = body.whole.portrait.parts!;
    const slip = this.storeys[s.z]?.data?.shoesSlip ?? SLIP;
    const shoes = worn && layers ? new Shoes(new Fit(worn.fit ?? 1, key, s.clothes?.bare), slip) : null;
    return { key, piece, blood, shoes, id: own, cause: cause(body.entry, body.lost ?? undefined)!, z: s.z, unit, rag, order: 0 };
  }

  /** What a body taken for the first time carries of its own blood (map-3d-smears); null with the gore off. */
  private bloodOf({ card, z }: Standing, body: Body, rag: Rag, unit: number, id: string): Bloody | null {
    const d = this.storeys[z]?.data;
    if (!d?.gore) return null;
    const own = ownBlood(card.stain ?? undefined);
    const coat = card.stain?.coats.filter((c) => c.soil === "blood") ?? [];
    const stained = own ? body.bloodied(card.key, { ...card.stain!, coats: coat }, make) : new Set<string>();
    const stumps = rawEnds(partsOff(body.whole.portrait.parts!, body.lost));
    return new Bloody(rag, unit, this.hand.smears.level(z), card.key, { own, stained, look: card.look, stumps }, d.markStyle, id);
  }

  /** The mouse moved with a body in the hand. */
  drag(x: number, y: number, lifting: boolean): void {
    this.mouse = [x, y];
    this.hand.lifting = lifting;
  }

  /** The levels' own steps of a display frame: whether anything moved. One a frame comes in or is drawn whole, the one
   * shown first: a floor's first drawing takes ms. */
  private stepLevels(now: number): boolean {
    let moved = false;
    let whole = true;
    for (const { drawn, z } of this.inScene()) {
      drawn.smears = this.hand.smears.level(z);
      const due = drawn.undrawn;
      moved = drawn.step(now, whole) || moved;
      if (due) whole = false;
    }
    const next = whole && this.leveled ? this.storeys.slice(0, this.shownZ).filter((s) => s.data && (!s.drawn || s.drawn.resting)).pop() : undefined;
    if (next) {
      this.bringIn(next, this.everTurned);
      next.drawn?.applyFold();
      next.drawn?.step(now);
      moved = true;
    }
    if (moved || this.turn || this.dirty) this.place();
    if (this.leveled) this.canvas.dataset.floorDraws = this.storeys.flatMap((s) => (s.drawn ? [`${s.z}:${s.drawn.floorRev}`] : [])).join(";");
    return moved;
  }

  /** cellAt() on any level drawn: the cell and its level's number. */
  pick(x: number, y: number): { cell: [number, number]; z: number } | null {
    const [w, h] = this.size;
    if (!w || !h) return null;
    this.ray.setFromCamera(new THREE.Vector2((x / w) * 2 - 1, 1 - (y / h) * 2), this.camera);
    this.scene.updateMatrixWorld();
    const cards = this.standing.flatMap((s) => {
      if (s.ghost) return []; // the cell under a ghost is the likely target, and `>` is one key away
      // the card, or a piece that came off it: a click on that is one on the body
      const moved = s.dragged.map((d) => ({ mesh: d.mesh, picture: d.picture.canvas })); // where they lie now, but their own cell
      const hits = [{ mesh: s.mesh, picture: s.picture }, ...s.pieces.map((p) => ({ mesh: p.mesh, picture: p.picture.canvas })), ...moved].flatMap(({ mesh, picture }) => {
        if (!(mesh.material as THREE.Material).visible) return []; // dragged away
        const hit = this.ray.intersectObject(mesh, false)[0];
        return hit?.uv && inkAt(picture, hit.uv.x, hit.uv.y) ? [hit.distance] : [];
      });
      return hits.length ? [{ s, far: Math.min(...hits) }] : [];
    });
    const place = ({ s }: { s: Standing }) => ({ cell: s.card.cell, z: s.z });
    // a living one before a body, and before one downed: thrown, they may lie on the next cell, over someone's feet
    const rank = ({ s }: { s: Standing }) => (s.card.tag ? 0 : 2) + (s.fallen ? 1 : 0);
    if (!this.leveled) {
      if (cards.length) return place(cards.sort((a, b) => rank(a) - rank(b))[0]); // a card before anything in front of it, as its fighter is what one aims at
      const cell = this.surface(this.storeys[0])?.cell;
      return cell ? { cell, z: 0 } : null;
    }
    // with levels, the nearest thing: a floor hides who is under it, but a silhouette is its card
    const under = this.inScene().flatMap((s) => {
      const hit = this.surface(s);
      return hit ? [{ ...hit, z: s.z }] : [];
    });
    under.sort((a, b) => a.far - b.far);
    const near = under[0]?.far ?? Infinity;
    const card = cards.sort((a, b) => rank(a) - rank(b) || a.far - b.far).find((c) => c.far <= near || c.s.shades[0]?.visible);
    if (card) return place(card);
    return under.length ? { cell: under[0].cell, z: under[0].z } : null;
  }

  /** The nearest cell of level `s` the ray meets: a standing cell's top or side (a step's, a slab's edge), then its
   * floor; null over no cell of the window. */
  private surface(s: Storey): { cell: [number, number]; far: number } | null {
    if (!s.drawn) return null;
    const y = s.drawn.group.position.y;
    const p = this.ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -y), new THREE.Vector3());
    const on = p && s.drawn.cellOn(p.x, p.z);
    const floor = p && on ? { cell: on, far: p.distanceTo(this.ray.ray.origin) } : null;
    const hit = this.ray.intersectObjects(s.drawn.solids, false)[0];
    const cell = hit && s.drawn.cellBehind(hit);
    // a slab's edge hangs under its floor: the floor can be the nearer of the two
    return cell && hit.distance <= (floor?.far ?? Infinity) + 1e-6 ? { cell, far: hit.distance } : floor;
  }

  /** The node's cell under the pointer at (`x`, `y`) CSS pixels from the canvas's corner: a card where it has ink,
   * then a standing cell's top or side, then the floor; null over no cell of the window. */
  cellAt(x: number, y: number): [number, number] | null {
    return this.pick(x, y)?.cell ?? null;
  }

  /** Everything given back (the map goes, or the view is switched off). */
  dispose(): void {
    this.running = false;
    this.labels.clear();
    this.canvas.removeEventListener("webglcontextlost", this.lose);
    for (const s of this.storeys) s.drawn?.dispose();
    this.lightGpu.release();
    for (const t of [this.plainMul, this.plainScr]) t.dispose();
    for (const o of [...this.scene.children]) this.drop(o);
    this.sweep();
    this.dropSheet();
    this.sheetGround.release();
    for (const t of [this.sheetTex, this.sheetNear]) t?.dispose();
    this.renderer.dispose();
    this.canvas.dataset.mode = "off";
  }
}
