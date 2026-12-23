// The fight map as a three.js scene (web-map-3d). Nothing is drawn again from scratch: the client's own layers draw
// on canvases as they do for the flat map (MapCanvas for the floor and for the tops, Ground's marks, the liquids'
// loop, the paths, LightLayer's darkness and glow, FogLayer) and the scene takes those canvases as textures, sent to
// the GPU again only when their canvas changed. New here: what stands up (solids.ts, faces.ts), the cards
// (cards.ts), the camera and the picking.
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
import { coverStains, stainKey } from "../bloodied";
import { drawCrack, type Planned } from "../bursts";
import { STANDING_STEP_MS, type FireEffect } from "../fire";
import { FogLayer, type FogData } from "../fog";
import { ACTOR, CellGrid, MapCanvas, type Metrics } from "../grid";
import { boxCells, changedBoxes, pathBox } from "../dirty";
import { Ground, YOUNG_FRAME_MS, type Box, type GroundMark, type LiquidCells, type MarkStyle } from "../ground";
import { sceneOf } from "../gore";
import type { FigureEntry, IconShape } from "../icons";
import { LightLayer, type LightData } from "../light";
import { LiquidLayer, frameAt } from "../liquid";
import { Lying, type LivingEntry, type LyingEntry } from "../lying";
import { drawPaths, type PathColours, type PathEntry } from "../paths";
import { measure } from "../perf";
import type { Cell, CellPatch, PlayFrame } from "../protocol";
import { SHOT_COLOUR, type ShotEffect } from "../shots";
import type { WetField } from "../wet";
import type { SpillsField } from "../acid";
import { shadowCells, cardCanvas, cardsOf, inkAt, LEAN, looksOf, type Card } from "./cards";
import { Labels, type Label } from "./labels";
import { burning, embersAt, type Fire } from "./embers";
import { flashAt, lungeAt, motionOf, placeAt, shotPlace, type CardMotion } from "./moves";
import { atlasU, faceAtlas } from "./faces";
import { floorCell } from "./pick";
import { groundAt } from "./grab";
import { buildSolids, type Quad, type Solids } from "./solids";
import { builtSides, cornerU, placeStains, sideKey, StainAtlas, type BuiltSide } from "./stains";
import { KIND_NAMES, Pieces } from "./vfx/arc";
import { CRACK_HEIGHT, CRACK_SIZE } from "./vfx/dust";
import { VfxMeshes } from "./vfx/draw";
import { Vfx, type Effect } from "./vfx/index";
import { SHOT_HEIGHT, SHOT_TRAIL, trailAt } from "./vfx/shots";
import { FOV, TILT, Transition, foldAt, poseAt, type Fold, type Layout, type Pose, type Toward } from "./morph";

export { SHOT_HEIGHT, TILT, FOV };
export const FLOOR_DPR = 3; // the floor's canvas: device pixels a CSS pixel (about 58 px a cell)
export const MAX_TEXTURE = 4096; // the floor's canvas is never wider or taller than this
export const LIGHT_PX = 16; // the light's canvases: pixels a cell (the light is sampled 4 times a cell anyway)
export const FOG_PX = 24; // the fog's canvas: pixels a cell
export const FOG_PLANES: [number, number][] = [
  [0.25, 0.4],
  [0.55, 0.3],
  [0.85, 0.2],
]; // the fog's planes: height (cells) and opacity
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
export const CRACK_AHEAD = 0.5; // a crack's square: this far south of its cell's centre (in front of the card)
const CRACK_PX = 64; // its canvas's side
export const MIP_BIAS = -0.75; // the textures read this many mip levels sharper (the floor's text minified 3 times)
const MAX_EMBERS = 4096;
const RAD = Math.PI / 180;
const X_AXIS = new THREE.Vector3(1, 0, 0);
const Y_AXIS = new THREE.Vector3(0, 1, 0);
const ONE = new THREE.Vector3(1, 1, 1);
export const FOLD_Y = 0.03; // a card folded onto its footprint lies this high (as a lying one does)
export const FOG_FLOOR = 0.02; // the fog's lowest plane comes down to this height, the others fade out
export const SHEET_Y = 0.004; // the tactical sheet lies this high over the floor
const NEAR_FROM = 0.999; // the sheet read texel for pixel from this morph shape on (the end, held through the handoff)
const BACKGROUND = "#0b0d0f";
const HOVER_Y = 0.012; // the hovered cell's outline: just over the floor
export const HOVER_INK = "#d7e3ee";
const BLANK: Cell = ["  ", "#000000", BACKGROUND, 0];

/** What the scene draws: the map node's fields. */
export interface SceneData {
  cells: Cell[][];
  floor: Cell[][];
  solids: Solids;
  living: LivingEntry[];
  calls: CallEntry[]; // the callouts shown
  upright: string[]; // the figures as tall as a person (one-cell humanoids)
  lying: LyingEntry[];
  figures: FigureEntry[];
  icons: Record<string, IconShape[]>;
  light: LightData | null;
  fog: FogData | null;
  ground: GroundMark[];
  markStyle: MarkStyle;
  freshFrom: number;
  round: number;
  raised: [number, number][];
  liquid: LiquidCells | null;
  wet: WetField | null;
  spills: SpillsField | null;
  paths: PathEntry[];
  pathColours: PathColours | undefined;
  flames: [number, number][];
  cold: [number, number][];
  gore: boolean;
  overkill: boolean;
  sideOverlay: boolean; // side-overlay: every card flat in its side's colour, with its ring and name tag
  bg: string; // the map's background: the level beyond the window fades to it (map-3d-tactical-transition)
}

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

// STAINS (the sides' material only): the stain canvas read at `suv` ((-1, -1): an unstained side), laid on the face's
// colour before the light (premultiplied: the canvas's edges never darken the face).
// The tactical transition's fold (map-3d-tactical-transition): `lift` scales the heights (the standing cells come down
// onto the floor), `flatten` (the morph's shape) moves a top's texture to its flat place (TOPS: `fuv`) and every
// shade to 1, `keep` eases the least light to none, and a point beyond the window (`inside`, in cells) is mixed by
// `outside` toward the map's background (`bgInk`): at the end the floor is lit and drawn as the flat map draws it.
const VS = `
attribute vec2 lit; attribute float shade; attribute float own;
uniform float lift; uniform float flatten;
varying vec2 vUv; varying vec2 vLit; varying float vShade; varying float vOwn;
#ifdef STAINS
attribute vec2 suv; varying vec2 vSuv;
#endif
#ifdef TOPS
attribute vec2 fuv;
#endif
void main() {
  vUv = uv; vLit = lit; vShade = mix(shade, 1.0, flatten); vOwn = own;
#ifdef STAINS
  vSuv = suv;
#endif
#ifdef TOPS
  vUv = mix(uv, fuv, flatten);
#endif
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position.x, position.y * lift, position.z, 1.0);
}`;
const FS = `
uniform sampler2D map; uniform sampler2D mul; uniform sampler2D scr; uniform vec2 cells; uniform float least;
uniform float alpha; uniform vec4 tint; uniform vec4 sideInk;
uniform float keep; uniform vec4 inside; uniform float outside; uniform vec3 bgInk; uniform float flatten;
varying vec2 vUv; varying vec2 vLit; varying float vShade; varying float vOwn;
#ifdef STAINS
uniform sampler2D stains; varying vec2 vSuv;
#endif
void main() {
  vec4 c = texture2D(map, vUv, ${MIP_BIAS.toFixed(2)});
#ifdef AREA
  // the floor's drawing as the page draws it (map-3d-tactical-transition): folding down, the texture read over the
  // pixel's whole footprint (3 x 3 samples of its sharpest level) instead of a blurred mip level
  if (flatten > 0.0) {
    vec2 dx = dFdx(vUv) / 3.0, dy = dFdy(vUv) / 3.0;
    vec4 sum = vec4(0.0);
    for (int i = -1; i <= 1; i++)
      for (int j = -1; j <= 1; j++) sum += textureLod(map, vUv + float(i) * dx + float(j) * dy, 0.0);
    c = mix(c, sum / 9.0, flatten);
  }
#endif
  if (c.a * alpha < 0.02) discard;
  bool out_ = outside > 0.0 && (vLit.x < inside.x || vLit.y < inside.y || vLit.x > inside.z || vLit.y > inside.w);
  if (sideInk.a > 0.5) { gl_FragColor = vec4(out_ ? mix(sideInk.rgb, bgInk, outside) : sideInk.rgb, c.a * alpha); return; } // the side overlay: unlit, one colour
#ifdef STAINS
  if (vSuv.x >= 0.0) { vec4 st = texture2D(stains, vSuv, ${MIP_BIAS.toFixed(2)}); c.rgb = c.rgb * (1.0 - st.a) + st.rgb; }
#endif
  c.rgb = mix(c.rgb, tint.rgb, tint.a); // a frame's flash on a card
  vec2 at = vec2(vLit.x / cells.x, 1.0 - vLit.y / cells.y);
  vec4 m = texture2D(mul, at), s = texture2D(scr, at);
  vec3 light = max(mix(vec3(1.0), m.rgb, m.a), vec3(max(least, vOwn) * keep)); // as the page blends it: multiply ...
  vec3 lit = min(vec3(1.0), c.rgb * vShade * light);
  vec3 col = 1.0 - (1.0 - lit) * (1.0 - s.rgb * s.a * 0.8); // ... then screen
  gl_FragColor = vec4(out_ ? mix(col, bgInk, outside) : col, c.a * alpha);
}`;

const make = (w: number, h: number): HTMLCanvasElement => {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w));
  c.height = Math.max(1, Math.round(h));
  return c;
};

/** Quads gathered into one geometry (one draw call). */
class Quads {
  pos: number[] = [];
  uv: number[] = [];
  lit: number[] = [];
  shade: number[] = [];
  own: number[] = [];
  count = 0;

  add(p: number[][], uv: number[][], lit: number[][], shade: number[], own = 0): void {
    for (const i of [0, 1, 2, 0, 2, 3]) {
      this.pos.push(...p[i]);
      this.uv.push(...uv[i]);
      this.lit.push(...lit[i]);
      this.shade.push(shade[i]);
      this.own.push(own);
    }
    this.count++;
  }

  build(): THREE.BufferGeometry {
    const g = new THREE.BufferGeometry();
    const put = (n: string, a: number[], k: number) => g.setAttribute(n, new THREE.Float32BufferAttribute(a, k));
    put("position", this.pos, 3);
    put("uv", this.uv, 2);
    put("lit", this.lit, 2);
    put("shade", this.shade, 1);
    put("own", this.own, 1);
    return g;
  }
}
const UNIT = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
];
const ONES = [1, 1, 1, 1];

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

/** A callout: the cell it is about, its text and its colours. */
export type CallEntry = [number, number, string, string, string];

/** A shot flying (map-3d-motion): its effect, when it leaves (effect clock), its sprite. */
interface Flying {
  effect: ShotEffect;
  start: number;
  sprite: THREE.Sprite;
}

/** A shot's glyph in its colour, for its sprite. */
function shotCanvas(glyph: string, colour: string): HTMLCanvasElement {
  const c = make(64, 64);
  const g = c.getContext("2d")!;
  g.font = "700 44px 'Fira Code', monospace";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.lineWidth = 6;
  g.strokeStyle = "#000000";
  g.strokeText(glyph, 32, 34);
  g.fillStyle = colour;
  g.fillText(glyph, 32, 34);
  return c;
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
export class Scene3D {
  renders = 0;
  lost = false;
  onLost: () => void = () => {};
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(FOV, 1, 0.5, 600);
  private data: SceneData | null = null;
  private cols = 0; // the node's cells (the whole text, the rulers too)
  private rows = 0;
  private win: [number, number, number, number] = [0, 0, 0, 0]; // the window: [col, row, cols, rows] of the node's cells
  // the floor: the node's cells with the window's taken from `floor` (no fighters, the standing cells' floor)
  private floorGrid = new CellGrid();
  private floorCanvas = make(1, 1);
  private floorMap = new MapCanvas(this.floorCanvas);
  private floorTex: THREE.CanvasTexture;
  private floorDirty = true;
  private floorAt = 0;
  // the node's own cells (the flat map's): read for the callouts and the fighters' cells, never drawn (the tops of
  // the standing cells are the floor's: `floor` draws them as their tiles, with no callout and no fighter on them)
  private artGrid = new CellGrid();
  private ground = new Ground();
  private liquid = new LiquidLayer();
  private wetFrame = -1;
  private under = make(1, 1);
  private over = make(1, 1);
  private lines = make(1, 1);
  private wet = make(1, 1);
  private mul = make(1, 1);
  private scr = make(1, 1);
  private light: LightLayer;
  private lightRenders = -1;
  private mulTex: THREE.CanvasTexture;
  private scrTex: THREE.CanvasTexture;
  private fogCanvas = make(1, 1);
  private fog: FogLayer;
  private fogTex: THREE.CanvasTexture;
  private fogPlanes: THREE.Mesh[] = [];
  private floorMesh: THREE.Mesh | null = null;
  private solids: THREE.Mesh[] = [];
  private solidQuads: Quad[][] = [];
  private atlasTex: THREE.CanvasTexture | null = null;
  // map-3d-wall-stains: the stain canvas, its texture, each side quad's key, what the stains were last placed from
  private stainAtlas = new StainAtlas(make);
  private stainTex: THREE.CanvasTexture;
  private sideKeys: string[] = [];
  private stainFrom: unknown[] = [];
  private stainAt = 0;
  private stainUploads = 0;
  private coverSig = "";
  private standing: Standing[] = [];
  private cardsShared = ""; // what every card's looks depend on, as they were built (setCards())
  private shown = { solids: "", cards: "", fog: "", callouts: "" };
  // map-3d-motion: the motion's cards, the lying clock, the effects
  /** The motion's own time at `now` (Player.motionTime()), null while none plays. */
  motionTime: (now: number) => number | null = () => null;
  /** The effect clock at `now` (Player.clock()): the effects' layers, the embers and the shots run on it. */
  clock: (now: number) => number = (now) => now;
  private moves: CardMotion | null = null;
  private lying = new Lying();
  // map-3d-vfx: the effects' plans, the pool their pieces are written into each frame, its meshes, the cracks' squares
  private vfx = new Vfx();
  private pieces = new Pieces();
  private vfxMeshes: VfxMeshes;
  private vfxMax = 0;
  private turning = false; // a card still turned at the last frame (one more pose lays it flat, however late it comes)
  private vfxLive = false; // the last write drew a motion's effect or a flight (one more write clears them)
  private standingAt = -Infinity; // when the burning tiles alone were last drawn (at most every STANDING_STEP_MS)
  private cracks = new Map<Planned, THREE.Sprite>();
  private built = new Map<string, BuiltSide>(); // the sides the scene builds (the flights end on their stains)
  private fires: Fire[] = [];
  private embers: THREE.Points | null = null;
  private embersMax = 0;
  private fireLit = 0;
  private flying: Flying[] = [];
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
  private fold: Fold = foldAt(0);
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
  private floorOwed: Box[] = []; // the boxes of cells that changed and are not drawn on the floor's canvas yet
  private floorDue = false; // some of them wait for no young mark's step: drawn on the next display frame
  private floorSetup = ""; // what the floor's canvas was sized by (setFloor())
  private groundSig = ""; // what changes the floor's marks anywhere (setGround()), as last drawn
  private gone: THREE.Material[] = []; // the materials dropped since the last render (drop())
  private floorRev = 0; // the floor's drawings so far (the sheet is drawn again after one)

  constructor(
    readonly canvas: HTMLCanvasElement,
    private renderer: THREE.WebGLRenderer,
    private metrics: Metrics,
    labelRoot: HTMLElement | null = null, // the element laid over the canvas, for the labels (none: no text)
  ) {
    this.labels = new Labels(labelRoot);
    this.scene.background = new THREE.Color(BACKGROUND);
    this.floorTex = this.texture(this.floorCanvas);
    this.stainTex = this.stainTexture();
    this.light = new LightLayer(this.mul, this.scr);
    this.mulTex = this.smooth(this.mul);
    this.scrTex = this.smooth(this.scr);
    this.fog = new FogLayer(this.fogCanvas, make);
    this.fogTex = this.smooth(this.fogCanvas);
    this.liquid.onReady = () => (this.floorDirty = true);
    this.sheetLiquid.onReady = () => (this.sheetKey = ""); // drawn again on the transition's next frame
    this.light.effectClock = (now) => this.clock(now);
    this.ground.airborne = true; // a fresh mark's flying pieces are the scene's (vfx/gore.ts) until they land
    this.vfxMeshes = new VfxMeshes(this.scene, this.pieces);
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

  private texture(c: HTMLCanvasElement, sharp = false): THREE.CanvasTexture {
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.NoColorSpace; // display values in, display values out: the canvases' colours, untouched
    t.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
    if (sharp) t.magFilter = THREE.NearestFilter;
    return t;
  }

  /** The stain canvas's texture: mipmapped, premultiplied (the shader adds it over the face). */
  private stainTexture(): THREE.CanvasTexture {
    const t = this.texture(this.stainAtlas.canvas);
    t.premultiplyAlpha = true;
    return t;
  }

  private smooth(c: HTMLCanvasElement): THREE.CanvasTexture {
    const t = this.texture(c);
    t.generateMipmaps = false;
    t.minFilter = THREE.LinearFilter;
    return t;
  }

  private material(map: THREE.Texture, { least = 0, alpha = 1 } = {}, opts: THREE.ShaderMaterialParameters = {}): THREE.ShaderMaterial {
    const uniforms = {
      map: { value: map },
      mul: { value: this.mulTex },
      scr: { value: this.scrTex },
      cells: { value: new THREE.Vector2(Math.max(1, this.cols), Math.max(1, this.rows)) },
      least: { value: least },
      alpha: { value: alpha },
      tint: { value: new THREE.Vector4(0, 0, 0, 0) },
      sideInk: { value: new THREE.Vector4(0, 0, 0, 0) },
      lift: { value: 1 },
      flatten: { value: 0 },
      keep: { value: 1 },
      inside: { value: new THREE.Vector4(0, 0, 0, 0) },
      outside: { value: 0 },
      bgInk: { value: new THREE.Color(BACKGROUND) },
    };
    const material = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms, ...opts });
    this.foldMaterial(material);
    return material;
  }

  /** The window as a plane at height `y`, its texture the node's cells' canvas (`uv` across the whole text). */
  private sheet(y: number, material: THREE.Material): THREE.Mesh {
    const [c0, r0, cw, rh] = this.win;
    const q = new Quads();
    const p = [
      [c0, y, r0 + rh],
      [c0 + cw, y, r0 + rh],
      [c0 + cw, y, r0],
      [c0, y, r0],
    ];
    q.add(
      p,
      p.map((v) => [v[0] / this.cols, 1 - v[2] / this.rows]),
      p.map((v) => [v[0], v[2]]),
      ONES,
    );
    const mesh = new THREE.Mesh(q.build(), material);
    this.scene.add(mesh);
    return mesh;
  }

  /** The node's fields: what changed is built again. */
  set(d: SceneData): void {
    const was = this.data;
    this.data = d;
    const rows = d.cells.length;
    const cols = d.cells.reduce((w, r) => Math.max(w, r.length), 0);
    const fr = d.floor.length;
    const fc = d.floor.reduce((w, r) => Math.max(w, r.length), 0);
    const win: [number, number, number, number] = [d.solids.at[0], d.solids.at[1], fc, fr];
    const reshaped = cols !== this.cols || rows !== this.rows || win.join() !== this.win.join();
    this.cols = cols;
    this.rows = rows;
    this.win = win;
    this.canvas.dataset.window = win.join(",");
    if (reshaped || d.cells !== was?.cells) this.artGrid.set(d.cells);
    if (reshaped || d.floor !== was?.floor || d.cells !== was?.cells) this.setFloor(d);
    if (reshaped) this.resizeLayers();
    if (reshaped || !this.floorMesh) {
      if (this.floorMesh) this.drop(this.floorMesh);
      this.floorMesh = this.sheet(0, this.material(this.floorTex, {}, { defines: { AREA: "" } }));
    }
    this.setGround(d, was);
    this.setLight(d);
    this.setSolids(d);
    this.setStains(d);
    this.setFlights(d);
    this.setFog(d, reshaped);
    const now = performance.now();
    const [c0, r0, cw, rh] = this.win;
    this.lying.update(d.lying, d.living, now, (c, r) => c >= c0 && r >= r0 && c < c0 + cw && r < r0 + rh);
    this.setCards(d);
    this.setCallouts();
    this.vfx.standing(d.flames, this.clock(now)); // standing-flames: the burning tiles' tongues
    this.dirty = true;
    this.run();
  }

  /** A motion of map `id` starts (map-3d-motion): its frames, for the cards' moves (from the `living` the node has). */
  play(id: string, frames: PlayFrame[]): void {
    this.moves = motionOf(id, frames, this.data?.living ?? []);
    this.dirty = true;
    this.run();
  }

  /** The motion's effects from `start` (effect clock): planned for the scene's own pieces (vfx/), the fires told to
   * the light (the flames light the map, as on the flat map), the shots' sprites made. */
  effects(effects: FireEffect[], start: number): void {
    this.vfx.start(effects as Effect[], start);
    const fires = effects.filter((e) => e.kind === "fire" && e.cells?.length);
    if (fires.length) {
      this.light.addEffects(fires, start);
      this.fireLit++;
      this.canvas.dataset.fireLit = String(this.fireLit);
    }
    for (const e of fires) this.fires.push({ effect: e, start: start + e.at });
    for (const e of effects as unknown as ShotEffect[]) {
      if (e.kind !== "shot" || !Array.isArray(e.from) || !Array.isArray(e.to)) continue;
      const tex = new THREE.CanvasTexture(shotCanvas(e.glyph, e.colour || SHOT_COLOUR));
      tex.colorSpace = THREE.SRGBColorSpace;
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthWrite: false }));
      sprite.scale.set(0.7, 0.7, 1);
      sprite.renderOrder = 8;
      sprite.visible = false;
      this.scene.add(sprite);
      this.flying.push({ effect: e, start: start + e.at, sprite });
    }
    this.dirty = true;
    this.run();
  }

  /** The effects gone at once (a key cut the motion short): the motion's, not the burning tiles nor the marks. */
  dropEffects(): void {
    this.vfx.drop();
    this.fires = [];
    for (const f of this.flying) this.drop(f.sprite);
    this.flying = [];
    this.dirty = true;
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
    // the floor outside the window (a ruler) is the cells'
    const [c0, r0, cw, rh] = this.win;
    const outside = patch.filter(([x, y]) => x < c0 || y < r0 || x >= c0 + cw || y >= r0 + rh);
    if (outside.length) this.floorMap.drawCells(this.floorGrid, this.floorGrid.apply(outside));
    this.light.poke();
    this.dirty = true;
  }

  /** The floor's cells a patch changed (in the window's cells): drawn again. */
  floor(patch: CellPatch[]): void {
    const [c0, r0] = this.win;
    const moved = patch.map(([x, y, ...cell]): CellPatch => [x + c0, y + r0, ...cell] as CellPatch);
    const changed = this.floorGrid.apply(moved);
    if (!changed.length) return;
    this.composeFloor(performance.now());
    this.floorRev++;
    this.floorMap.drawCells(this.floorGrid, changed);
    this.floorTex.needsUpdate = true;
    this.dirty = true;
  }

  private setupCanvas(map: MapCanvas): void {
    const m = this.metrics;
    const chars = this.cols * 2;
    const dpr = Math.max(0.5, Math.min(FLOOR_DPR, MAX_TEXTURE / Math.max(1, chars * m.cw), MAX_TEXTURE / Math.max(1, this.rows * m.lh)));
    map.setup({ ...m, dpr }, chars, this.rows, [0, 0], BACKGROUND);
  }

  /** The floor's grid: the node's cells, the window's from `floor`. */
  private setFloor(d: SceneData): void {
    const [c0, r0] = this.win;
    const rows = d.cells.map((row, y) =>
      Array.from({ length: this.cols }, (_, x): Cell => {
        const f = d.floor[y - r0]?.[x - c0];
        return f ?? row[x] ?? BLANK;
      }),
    );
    // the same canvas: only the cells that changed are drawn again (a new node comes several times a turn, and sizing
    // the canvas clears it: the whole map drawn and its texture made anew each time)
    const setup = JSON.stringify([this.metrics, this.cols, this.rows]);
    if (setup === this.floorSetup) {
      const changed = this.floorGrid.apply(rows.flatMap((row, y) => row.map((cell, x): CellPatch => [x, y, ...cell])));
      this.owe(changed.map(([x, y]): Box => [x, y, x, y]));
      return;
    }
    this.floorSetup = setup;
    this.floorGrid.set(rows);
    this.setupCanvas(this.floorMap);
    this.floorTex.dispose();
    this.floorTex = this.texture(this.floorCanvas);
    if (this.floorMesh) (this.floorMesh.material as THREE.ShaderMaterial).uniforms.map.value = this.floorTex;
    if (this.solids[0]) (this.solids[0].material as THREE.ShaderMaterial).uniforms.map.value = this.floorTex; // the tops
    this.floorDirty = true;
  }

  /** The ground's canvases (the marks, their light, the paths, the liquids) and the light's and the fog's, sized. */
  private resizeLayers(): void {
    this.floorDirty = true; // the ground's canvases are cleared
    const [w, h] = this.floorMap.size;
    for (const c of [this.under, this.over, this.lines, this.wet]) [c.width, c.height] = [Math.max(1, w), Math.max(1, h)];
    for (const c of [this.mul, this.scr]) [c.width, c.height] = [Math.max(1, this.cols * LIGHT_PX), Math.max(1, this.rows * LIGHT_PX)];
    this.mulTex.dispose();
    this.scrTex.dispose();
    this.mulTex = this.smooth(this.mul);
    this.scrTex = this.smooth(this.scr);
    [this.fogCanvas.width, this.fogCanvas.height] = [Math.max(1, this.cols * FOG_PX), Math.max(1, this.rows * FOG_PX)];
    this.fogTex.dispose();
    this.fogTex = this.smooth(this.fogCanvas);
    this.shown = { solids: "", cards: "", fog: "", callouts: "" }; // their materials hold the old textures
    if (this.floorMesh) {
      this.drop(this.floorMesh);
      this.floorMesh = null;
    }
  }

  /** `boxes` of the floor's cells drawn again on the next display frame. */
  private owe(boxes: Box[]): void {
    if (!boxes.length) return;
    this.floorOwed.push(...boxes);
    this.floorDue = true;
  }

  private setGround(d: SceneData, was: SceneData | null): void {
    const g = this.ground;
    // the partial covers' stains on their tops: the floor's canvas draws them as the flat map stains their glyphs
    const covers = d.gore ? coverStains(d.ground, d.round) : new Map();
    const coverSig = JSON.stringify([...covers]);
    if (coverSig !== this.coverSig) {
      this.coverSig = coverSig;
      this.floorMap.coverStains = covers;
      this.canvas.dataset.covers = [...covers].map(([k, s]) => `${k}=${stainKey(s)}`).join(";");
      this.floorDirty = true;
    }
    if (was && d.ground === was.ground && d.paths === was.paths && d.liquid === was.liquid && d.wet === was.wet && d.spills === was.spills && d.cells === was.cells && d.floor === was.floor && !this.floorDirty) return;
    const now = performance.now();
    g.setLiquid(d.liquid);
    const wetted = g.setWet(d.wet, d.raised);
    const spilt = g.setAcid(d.spills, d.wet, d.raised, now);
    g.setGore(sceneOf(d.gore, d.raised, d.flames, d.cold, d.liquid?.water ?? [], d.overkill));
    g.update(d.ground, d.markStyle, now, d.freshFrom, d.round);
    const sig = JSON.stringify([d.liquid, d.raised, d.pathColours]);
    const marks = d.ground.length || was?.ground.length ? g.dirty() : []; // null: anything may have changed (a pan, a new style)
    if (wetted || spilt || sig !== this.groundSig || !marks) this.floorDirty = true;
    else this.owe([...marks, ...changedBoxes(was?.paths ?? [], d.paths, pathBox)]);
    this.groundSig = sig;
  }

  /** The floor's layers composed at `now` (the marks, their light, the paths, the liquids) for its canvas. */
  private composeFloor(now: number): void {
    const d = this.data;
    if (!d) return;
    const c = this.floorMap;
    const rect = (x: number, y: number) => c.cellRect(x, y);
    const water = new Set((d.liquid?.water ?? []).map(([x, y]) => `${x},${y}`));
    const [w, h] = c.size;
    const flows = this.liquid.prepare(this.floorGrid, water, `${w},${h}`);
    if (flows) this.liquid.paint(this.wet.getContext("2d")!, rect, frameAt(now));
    const lit = this.ground.compose(this.under, this.over, c.place(), d.raised, rect, now, make);
    this.floorOwed.push(...this.ground.changed());
    const lined = drawPaths(this.lines, c.place(), d.paths, d.pathColours);
    c.ground = { under: this.under, over: lit ? this.over : null, paths: lined ? this.lines : null, liquid: flows ? { image: this.wet, ready: this.liquid.ready } : null };
  }

  private drawFloor(now: number): void {
    this.composeFloor(now);
    this.floorRev++;
    this.floorMap.drawAll(this.floorGrid);
    this.floorOwed = [];
    this.floorTex.needsUpdate = true;
    this.floorDirty = this.floorDue = false;
    this.floorAt = now;
  }

  /** The floor composed again at `now`, then only the cells that may have changed drawn: those owed (owe(): a new
   * node's), the young marks' (Ground.changed(), with those of a compose in between, the cursor's), and the liquids'
   * when their loop stepped. The whole floor drawn at every young mark's step cost most of a big map's frames. */
  private stepFloor(now: number): void {
    this.composeFloor(now);
    this.floorRev++;
    const cells = boxCells(this.floorOwed, this.cols, this.rows);
    this.floorOwed = [];
    this.floorDue = false;
    const f = frameAt(now);
    if (f !== this.wetFrame) cells.push(...this.liquid.cells.map(([x, y]): [number, number] => [x, y]));
    this.wetFrame = f;
    this.floorMap.drawCells(this.floorGrid, cells as unknown as CellPatch[]);
    this.floorTex.needsUpdate = true;
    this.floorAt = now;
  }

  /** The light's view: the node's cells at LIGHT_PX a cell, the fighters' cells read from the cells. */
  private setLight(d: SceneData): void {
    const P = LIGHT_PX;
    // a callout floats over the scene, off the light's canvas: its cells are lit as any other (no `unshaded`), and a
    // fighter under one (its cell's flags are the callout's) still casts their shadow, from `living`
    this.light.set(d.light, {
      cols: this.cols,
      rows: this.rows,
      place: { w: P, h: P, ox: 0, oy: 0 },
      size: [this.cols * P, this.rows * P],
      rect: (c, r) => [c * P, r * P, (c + 1) * P, (r + 1) * P],
      fighters: () => shadowCells(this.artGrid.rows, this.data?.living ?? []),
    });
  }

  /** The cells ("col,row") that give light or burn: their standing cells drawn at least that lit. */
  private glowing(d: SceneData): Set<string> {
    return new Set([...(d.light?.lights ?? []).map(([x, y]) => `${x},${y}`), ...d.flames.map(([x, y]) => `${x},${y}`)]);
  }

  /** Every standing cell as quads in two meshes: the tops (the cells' drawing), the sides (the faces' patterns). */
  private setSolids(d: SceneData): void {
    const glow = this.glowing(d);
    const key = JSON.stringify([d.solids, [...glow]]);
    if (key === this.shown.solids && this.solids.length) return;
    this.shown.solids = key;
    for (const m of this.solids) this.drop(m);
    const { tops, sides } = buildSolids(d.solids, glow);
    const n = d.solids.shapes.length;
    const [qt, qs] = [new Quads(), new Quads()];
    for (const q of tops) qt.add(q.p, q.uv.map(([x, z]) => [x / this.cols, 1 - z / this.rows]), q.lit, q.shade, q.own);
    for (const q of sides)
      qs.add(
        q.p,
        q.uv.map(([u, v]) => [atlasU(q.shape, n, u), v]),
        q.lit,
        q.shade,
        q.own,
      );
    this.atlasTex?.dispose();
    this.atlasTex = this.texture(faceAtlas(d.solids.shapes, make), true);
    this.atlasTex.wrapT = THREE.RepeatWrapping;
    const sidesGeometry = qs.build();
    sidesGeometry.setAttribute("suv", new THREE.Float32BufferAttribute(new Float32Array(sides.length * 12).fill(-1), 2));
    const sidesMaterial = this.material(this.atlasTex, {}, { defines: { STAINS: "" } });
    sidesMaterial.uniforms.stains = { value: this.stainTex };
    // the tops' flat place on the floor's canvas (`fuv`): the fold moves a small thing's squeezed drawing to the
    // floor's own under it (map-3d-tactical-transition)
    const topsGeometry = qt.build();
    const fuv = tops.flatMap((q) => [0, 1, 2, 0, 2, 3].flatMap((i) => [q.lit[i][0] / this.cols, 1 - q.lit[i][1] / this.rows]));
    topsGeometry.setAttribute("fuv", new THREE.Float32BufferAttribute(fuv, 2));
    this.solids = [new THREE.Mesh(topsGeometry, this.material(this.floorTex, {}, { defines: { TOPS: "", AREA: "" } })), new THREE.Mesh(sidesGeometry, sidesMaterial)];
    this.solidQuads = [tops, sides];
    this.sideKeys = sides.map((q) => sideKey(q.cell[0], q.cell[1], q.face ?? "s"));
    this.stainFrom = []; // the sides are new: their `suv` written again
    this.scene.add(...this.solids);
    this.canvas.dataset.solids = `${tops.length},${sides.length}`;
    this.applyFold();
  }

  /** The sides' stains (stains.ts): placed again when what they come from changed, the changed slots painted, the
   * sides' `suv` written when the slots moved, the texture sent only when a slot was painted. */
  private setStains(d: SceneData): void {
    const from = [d.ground, d.spills, this.shown.solids, d.raised, d.round, d.gore, d.overkill, JSON.stringify(d.markStyle), d.freshFrom, d.flames, d.cold, !!d.wet?.light];
    if (from.length === this.stainFrom.length && from.every((v, i) => v === this.stainFrom[i])) return;
    const rebuilt = !this.stainFrom.length;
    this.stainFrom = from;
    const sides = this.solidQuads[1] ?? [];
    const built = builtSides(sides, d.solids.shapes);
    this.built = built;
    const scene = sceneOf(d.gore, d.raised, d.flames, d.cold, d.liquid?.water ?? [], d.overkill);
    const placed = placeStains(d.ground, built, scene, { style: d.markStyle, round: d.round, freshFrom: d.freshFrom, spills: d.spills, light: !!d.wet?.light });
    const tallest = Math.max(0, ...d.solids.shapes.map((s) => s[0]));
    const now = performance.now();
    const { painted, moved, resized } = this.stainAtlas.set(placed, tallest, d.markStyle, now);
    this.stainAt = now;
    if (resized) {
      this.stainTex.dispose();
      this.stainTex = this.stainTexture();
      const side = this.solids[1]?.material as THREE.ShaderMaterial | undefined;
      if (side?.uniforms.stains) side.uniforms.stains.value = this.stainTex;
    }
    if (moved || rebuilt) this.writeSuv();
    if (painted) this.uploadStains();
    const counts = [...placed].map(([k, list]) => `${k}:${list.length}`).sort();
    this.canvas.dataset.stains = `${this.stainAtlas.sides},${this.stainAtlas.slots}`;
    this.canvas.dataset.stainSides = counts.join(";");
  }

  /** The fresh marks' flights (vfx/gore.ts), planned once each from the Ground's arrivals, on its clock. */
  private setFlights(d: SceneData): void {
    const scene = sceneOf(d.gore, d.raised, d.flames, d.cold, d.liquid?.water ?? [], d.overkill);
    const sideHeight = (cell: [number, number], face: "n" | "s" | "e" | "w") => this.built.get(sideKey(cell[0], cell[1], face))?.height ?? null;
    this.vfx.marks(this.ground.arrivals(), { scene, style: d.markStyle, round: d.round, sideHeight });
  }

  /** Each side quad's corners on the stain canvas ((-1, -1) on a side with no stain). */
  private writeSuv(): void {
    const mesh = this.solids[1];
    const attr = mesh?.geometry.getAttribute("suv") as THREE.BufferAttribute | undefined;
    if (!attr) return;
    const sides = this.solidQuads[1] ?? [];
    sides.forEach((q, i) => {
      const key = this.sideKeys[i];
      [0, 1, 2, 0, 2, 3].forEach((c, j) => {
        const at = this.stainAtlas.suv(key, cornerU(q, c), q.p[c][1]);
        attr.setXY(i * 6 + j, at ? at[0] : -1, at ? at[1] : -1);
      });
    });
    attr.needsUpdate = true;
    this.dirty = true;
  }

  private uploadStains(): void {
    this.stainTex.needsUpdate = true;
    this.stainUploads++;
    this.canvas.dataset.stainUploads = String(this.stainUploads);
    this.dirty = true;
  }

  /** The fog's canvas on FOG_PLANES planes one over the other: it has a depth seen from the camera. */
  private setFog(d: SceneData, reshaped: boolean): void {
    const around = d.living.map(([c, r]) => [c, r] as [number, number]);
    this.fog.set(d.fog, around, d.fog ? { w: FOG_PX, h: FOG_PX, ox: 0, oy: 0, cols: this.cols, rows: this.rows } : null);
    const key = d.fog ? "fog" : "";
    if (key === this.shown.fog && !reshaped && (!d.fog || this.fogPlanes.length)) return;
    this.shown.fog = key;
    for (const p of this.fogPlanes) this.drop(p);
    this.fogPlanes = d.fog
      ? FOG_PLANES.map(([y, alpha]) => {
          const mesh = this.sheet(y, this.material(this.fogTex, { alpha }, { transparent: true, depthWrite: false }));
          mesh.renderOrder = 5;
          mesh.userData.fog = [y, alpha];
          return mesh;
        })
      : [];
    this.canvas.dataset.fog = String(this.fogPlanes.length);
    this.applyFold();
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
    const material = this.material(this.texture(picture), { least: CARD_LEAST }, { transparent: true, side: THREE.DoubleSide });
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
      const tint = (s.mesh.material as THREE.ShaderMaterial).uniforms.tint.value as THREE.Vector4;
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

  /** The embers over the burning cells and the standing flames at `now` (effect clock): whether any shows. */
  private setEmbers(now: number): boolean {
    const d = this.data;
    const standing = d ? d.flames : [];
    this.fires = this.fires.filter((f) => burning([f], now));
    if (!this.fires.length && !standing.length) {
      if (this.embers) this.embers.visible = false;
      this.canvas.dataset.embers = "0";
      return false;
    }
    if (!this.embers) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(MAX_EMBERS * 3), 3));
      g.setAttribute("color", new THREE.Float32BufferAttribute(new Float32Array(MAX_EMBERS * 3), 3));
      const m = new THREE.PointsMaterial({ size: 0.07, vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: this.fold.fade });
      this.embers = new THREE.Points(g, m);
      this.embers.renderOrder = 7;
      this.embers.frustumCulled = false;
      this.scene.add(this.embers);
    }
    const list = embersAt(this.fires, standing, now).slice(0, MAX_EMBERS);
    const g = this.embers.geometry;
    const pos = g.getAttribute("position") as THREE.BufferAttribute;
    const col = g.getAttribute("color") as THREE.BufferAttribute;
    list.forEach(([x, y, z, heat], i) => {
      pos.setXYZ(i, x, y, z);
      col.setXYZ(i, 1, 0.25 + 0.45 * heat, 0.05 * heat); // orange turning red
    });
    pos.needsUpdate = col.needsUpdate = true;
    g.setDrawRange(0, list.length);
    this.embers.visible = list.length > 0;
    this.embersMax = Math.max(this.embersMax, list.length);
    this.canvas.dataset.embers = String(list.length);
    this.canvas.dataset.embersMax = String(this.embersMax);
    return list.length > 0;
  }

  /** The effects' pieces at `now` (effect clock; the marks' flights at `wall`, the wall clock) into their meshes, the
   * cracks' squares, the embers, and their hooks. */
  private drawEffects(now: number, wall: number): void {
    const written = measure("vfx", () => this.vfx.write(now, wall, this.pieces));
    this.vfxMeshes.update(this.pieces, { mul: this.mulTex, scr: this.scrTex, cols: this.cols, rows: this.rows });
    this.setCracks(written.cracks);
    this.setEmbers(now);
    this.vfxMax = Math.max(this.vfxMax, this.pieces.total);
    this.canvas.dataset.vfx = KIND_NAMES.map((_, k) => this.pieces.counts[k]).join(",");
    this.canvas.dataset.vfxMax = String(this.vfxMax);
    this.canvas.dataset.airborne = String(written.airborne);
  }

  /** Each crack showing as its lines (bursts.ts drawCrack(), once) on a square turned to the camera CRACK_HEIGHT over
   * its cell, in front of the held fighter's card, fading; the others' squares gone. */
  private setCracks(showing: { plan: Planned; alpha: number }[]): void {
    const keep = new Set(showing.map((c) => c.plan));
    for (const [p, s] of this.cracks)
      if (!keep.has(p)) {
        this.drop(s);
        this.cracks.delete(p);
      }
    for (const { plan, alpha } of showing) {
      let sprite = this.cracks.get(plan);
      if (!sprite) {
        const c = make(CRACK_PX, CRACK_PX);
        const span = 2 * CRACK_SIZE; // the crack's cells on its square: its lines drawn at half the flat size
        const w = CRACK_PX / span;
        const [cx, cy] = [plan.effect.cell[0] + 0.5, plan.effect.cell[1] + 0.5];
        drawCrack(c.getContext("2d")!, plan, 0, (x, y) => [(x - cx) * w + CRACK_PX / 2, (y - cy) * w + CRACK_PX / 2], w);
        const tex = new THREE.CanvasTexture(c);
        tex.colorSpace = THREE.SRGBColorSpace;
        sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
        sprite.scale.set(CRACK_SIZE, CRACK_SIZE, 1);
        sprite.position.set(cx, CRACK_HEIGHT, cy + CRACK_AHEAD);
        sprite.renderOrder = 6;
        this.scene.add(sprite);
        this.cracks.set(plan, sprite);
      }
      sprite.material.opacity = alpha * this.fold.fade;
    }
    this.canvas.dataset.cracks = String(this.cracks.size);
  }

  /** The shots at `now` (effect clock): each at its place on its line, SHOT_HEIGHT over the floor; whether any flies. */
  private setShots(now: number): boolean {
    const shown: string[] = [];
    this.flying = this.flying.filter((f) => {
      const t = now - f.start;
      if (t > f.effect.ms) {
        this.drop(f.sprite);
        return false;
      }
      const at = shotPlace(f.effect.from, f.effect.to, f.effect.ms, t, SHOT_HEIGHT);
      f.sprite.visible = !!at;
      f.sprite.material.opacity = this.fold.fade;
      if (at) {
        f.sprite.position.set(...at);
        // its place, then its trail's specks (vfx/shots.ts), each after a `|`
        const trail = Array.from({ length: SHOT_TRAIL }, (_, i) => trailAt(f.effect, t, i + 1));
        shown.push([at, ...trail.flatMap((p) => (p ? [[p[0], SHOT_HEIGHT, p[1]]] : []))].map((p) => p.map((v) => v.toFixed(3)).join(",")).join("|"));
      }
      return true;
    });
    this.canvas.dataset.shots = shown.join(";");
    return this.flying.length > 0;
  }

  /** `o` out of the scene, its geometry and its own textures given back; its materials after the next render: three.js
   * throws a shader away with the last material using it, so the ones made in its place would compile it again (over
   * 100 ms, at the start of most turns). */
  private drop(o: THREE.Object3D): void {
    this.scene.remove(o);
    o.traverse((x) => {
      const mesh = x as THREE.Mesh;
      mesh.geometry?.dispose();
      for (const mat of [mesh.material].flat() as (THREE.Material & { map?: THREE.Texture; uniforms?: Record<string, THREE.IUniform> })[]) {
        if (!mat) continue;
        if (mat.map) mat.map.dispose();
        const own = mat.uniforms?.map?.value as THREE.Texture | undefined;
        if (own && own !== this.floorTex && own !== this.fogTex && own !== this.atlasTex) own.dispose();
        this.gone.push(mat);
      }
    });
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
    const key = JSON.stringify([l.cam, l.tactical, m.cw, m.lh, m.dpr, box[2], box[3], this.floorRev, d.bg]);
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
    const flows = this.sheetLiquid.prepare(this.floorGrid, water, `${w},${h},${JSON.stringify(place)}`);
    this.sheetKey = key; // after the loops asked for: one here already is in this drawing
    this.sheetFrame = frameAt(now);
    if (flows) this.sheetLiquid.paint(this.sheetWet.getContext("2d")!, (x, y) => this.sheetMap.cellRect(x, y), this.sheetFrame);
    const liquid = flows ? { image: this.sheetWet, ready: this.sheetLiquid.ready } : null;
    this.sheetMap.ground = { under: this.sheetUnder, over: lit ? this.sheetOver : null, paths: lined ? this.sheetLines : null, liquid };
    this.sheetMap.coverStains = this.floorMap.coverStains;
    this.sheetGrid.rows = this.floorGrid.rows.map((row, y) => {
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
    this.sheetMesh = new THREE.Mesh(q.build(), this.material(this.sheetTex, { alpha: 0 }, { transparent: true, depthWrite: false }));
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
    for (const m of [this.floorMesh, this.sheetMesh, ...this.solids, ...this.fogPlanes, ...this.standing.map((s) => s.mesh)]) {
      if (m) this.foldMaterial(m.material as THREE.ShaderMaterial);
    }
    if (this.sheetMesh) {
      const u = (this.sheetMesh.material as THREE.ShaderMaterial).uniforms;
      u.alpha.value = f.outside;
      // at the morph's end the sheet lies on the flat canvas's pixels: read as the page shows that canvas (whole
      // texels, its buffer stretched over its box with no filtering), before it filtered (it was moving)
      u.map.value = f.e >= NEAR_FROM ? this.sheetNear : this.sheetTex;
    }
    for (const m of this.solids) {
      (m.material as THREE.ShaderMaterial).uniforms.lift.value = f.lift;
      m.visible = f.lift > 0.001; // flat: the floor under them is the same drawing
    }
    for (const p of this.fogPlanes) {
      const [y, alpha] = p.userData.fog as [number, number];
      const low = p === this.fogPlanes[0];
      p.position.y = (FOG_FLOOR - y) * (low ? f.e : 0);
      (p.material as THREE.ShaderMaterial).uniforms.alpha.value = low ? alpha + (1 - alpha) * f.e : alpha * (1 - f.e);
    }
    if (this.embers) (this.embers.material as THREE.PointsMaterial).opacity = f.fade;
    this.vfxMeshes.fade(f.fade);
    this.backdrop.set(BACKGROUND).lerp(new THREE.Color(this.data?.bg ?? BACKGROUND), f.outside);
    this.scene.background = this.backdrop;
  }

  /** The fold's shared uniforms on a material of the scene's shader. */
  private foldMaterial(material: THREE.ShaderMaterial): void {
    const f = this.fold;
    const u = material.uniforms;
    u.flatten.value = f.e;
    u.keep.value = 1 - f.e;
    u.outside.value = f.outside;
    const [c0, r0, cw, rh] = this.sight?.flat ?? this.win;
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
    const target = this.sight?.cam ?? this.win;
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
    this.floorMap.dress = look;
    const cells = changed.filter(([x, y]) => this.floorGrid.at(x, y));
    if (!cells.length || this.floorDirty) return;
    this.composeFloor(performance.now());
    this.floorRev++;
    this.floorMap.drawCells(this.floorGrid, cells as unknown as CellPatch[]);
    this.floorTex.needsUpdate = true;
    this.dirty = true;
    this.run();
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
    if (this.floorDirty) {
      this.drawFloor(now);
      moved = true;
    } else if (this.floorDue || (this.ground.young(now) && now - this.floorAt >= YOUNG_FRAME_MS)) {
      this.stepFloor(now);
      moved = true;
    } else if (this.liquid.cells.length) {
      const f = frameAt(now);
      if (f !== this.wetFrame) {
        this.wetFrame = f;
        const c = this.floorMap;
        this.liquid.paint(this.wet.getContext("2d")!, (x, y) => c.cellRect(x, y), f);
        c.drawCells(this.floorGrid, this.liquid.cells as unknown as CellPatch[]);
        this.floorTex.needsUpdate = true;
        moved = true;
      }
    }
    if (this.data && now - this.stainAt >= YOUNG_FRAME_MS && this.stainAtlas.young(now)) {
      // a fresh stain lands, runs down and dries: its slot painted again, as the floor's young marks are
      this.stainAt = now;
      if (this.stainAtlas.paint(this.data.markStyle, now)) {
        this.uploadStains();
        moved = true;
      }
    }
    if (this.light.renders !== this.lightRenders) {
      this.lightRenders = this.light.renders;
      this.mulTex.needsUpdate = this.scrTex.needsUpdate = true;
      moved = true;
    }
    if (this.fogPlanes.length) {
      this.fogTex.needsUpdate = true;
      moved = true;
    }
    // map-3d-motion: the cards while a motion plays (and once at its end), a turn, the effects, the embers, the shots
    const t = this.motionTime(now);
    const turning = this.lying.moving(now);
    if (t !== null || this.moves || turning || this.turning || moved) {
      this.turning = turning;
      if (t === null) this.moves = null; // the motion over: every card at its cell as the node has it
      this.pose(now);
      moved = true;
    }
    const fxNow = this.clock(now);
    if (this.flying.length) {
      this.setShots(fxNow);
      moved = true;
    }
    // map-3d-vfx: the effects' pieces on every frame while one plays (and once after, to clear them); the burning
    // tiles alone at most every STANDING_STEP_MS
    const lively = this.vfx.lively(fxNow, now) || this.fires.length > 0;
    const tiles = this.vfx.burning && now - this.standingAt >= STANDING_STEP_MS;
    if (lively || this.vfxLive || tiles || moved) {
      this.drawEffects(fxNow, now);
      if (lively || this.vfxLive || tiles) moved = true;
      this.vfxLive = lively;
      this.standingAt = now;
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
    const hit = this.ray.intersectObjects(this.solids)[0];
    if (hit?.face) {
      const n = hit.face.normal;
      const p = hit.point;
      const cell = floorCell(p.x - n.x * 0.01, p.z - n.z * 0.01, this.win);
      if (cell) return cell;
    }
    const p = this.ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
    return p ? floorCell(p.x, p.z, this.win) : null;
  }

  /** Everything given back (the map goes, or the view is switched off). */
  dispose(): void {
    this.running = false;
    this.labels.clear();
    this.canvas.removeEventListener("webglcontextlost", this.lose);
    this.light.release();
    this.ground.release();
    this.fog.stop();
    this.vfx.drop();
    this.vfxMeshes.dispose();
    for (const o of [...this.scene.children]) this.drop(o);
    this.sweep();
    this.dropSheet();
    this.sheetGround.release();
    for (const t of [this.floorTex, this.mulTex, this.scrTex, this.fogTex, this.atlasTex, this.stainTex, this.sheetTex, this.sheetNear]) t?.dispose();
    this.renderer.dispose();
    this.canvas.dataset.mode = "off";
  }
}
