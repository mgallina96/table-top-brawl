// One level of the fight map in the 3D scene (web-map-3d): a group with everything drawn from that level's own fields.
// Its floor (MapCanvas), marks (Ground), liquids, light (LightLayer), fog (FogLayer), what stands up (solids.ts,
// faces.ts) with its stains (stains.ts), and its effects (vfx/, embers.ts, the shots, the cracks). The scene
// (scene.ts) holds the camera, the cards, the labels, the picking and the transition, and drives its levels: set()
// with the node's fields, cells() and floor() with its patches, step() and drawEffects() on a display frame.
//
// On a map with levels (map-3d-levels) the scene stacks several: place() puts one at its height, how much of it shows
// and how lit it is; its floor leaves its open air out, its slab has edges, its stairs are steps, and `roof` says which
// of its cells have a drawn floor over them.
//
// One cell is one unit: x the node's column, z its row, y up from this level's floor. The shader every material of the
// scene uses is here (litMaterial()), and the quads' builder.
import * as THREE from "three";
import { coverStains, stainKey } from "../bloodied";
import { drawCrack, type Planned } from "../bursts";
import { STANDING_STEP_MS, type FireEffect } from "../fire";
import { FogLayer, type FogData } from "../fog";
import { CellGrid, MapCanvas, type Metrics } from "../grid";
import { boxCells, changedBoxes, pathBox } from "../dirty";
import { Ground, YOUNG_FRAME_MS, type Box, type GroundMark, type LiquidCells, type MarkStyle } from "../ground";
import { type Bled, bledSig, PooledFloor } from "../onepool";
import { sceneOf } from "../gore";
import type { FigureEntry, IconShape } from "../icons";
import type { Gpu } from "../gpu";
import { LightLayer, type LightData } from "../light";
import { LiquidLayer, frameAt } from "../liquid";
import type { LivingEntry, LyingEntry } from "../lying";
import type { FallEntry, LostEntry } from "./ragdoll";
import { drawPaths, type PathColours, type PathEntry } from "../paths";
import { measure } from "../perf";
import type { Cell, CellPatch } from "../protocol";
import { SHOT_COLOUR, shotAt } from "../shots";
import type { WetField } from "../wet";
import type { SpillsField } from "../acid";
import { shadowCells, type Portrait } from "./cards";
import { burning, embersAt, type Fire } from "./embers";
import { atlasU, faceAtlas } from "./faces";
import type { Fold } from "./morph";
import { SLAB_SHAPE, STAIR_SHAPE, STOREY, cellSet, floorQuads, slabEdges, stairHeight, stairQuads } from "./levels";
import { floorCell } from "./pick";
import { buildSolids, type Quad, type Solids } from "./solids";
import type { LevelSmears } from "./smears";
import { builtSides, cornerU, placeStains, sideKey, smearStains, StainAtlas, type BuiltSide } from "./stains";
import type { Rip } from "./tears";
import type { TwitchEntry } from "./twitch";
import { KIND_NAMES, MAX_VFX, Pieces, SPECK } from "./vfx/arc";
import { CRACK_HEIGHT, CRACK_SIZE } from "./vfx/dust";
import { VfxMeshes } from "./vfx/draw";
import { Vfx, type Effect } from "./vfx/index";
import { SHOT_TRAIL, shotHeight, trailAt, type Rising } from "./vfx/shots";

export const FLOOR_DPR = 3; // the floor's canvas: device pixels a CSS pixel (about 58 px a cell)
export const MAX_TEXTURE = 4096; // the floor's canvas is never wider or taller than this
export const LIGHT_PX = 16; // the light's canvases: pixels a cell (the light is sampled 4 times a cell anyway)
export const FOG_PX = 24; // the fog's canvas: pixels a cell
export const FOG_PLANES: [number, number][] = [
  [0.25, 0.4],
  [0.55, 0.3],
  [0.85, 0.2],
]; // the fog's planes: height (cells) and opacity
export const CRACK_AHEAD = 0.5; // a crack's square: this far south of its cell's centre (in front of the card)
const CRACK_PX = 64; // its canvas's side
export const MIP_BIAS = -0.75; // the textures read this many mip levels sharper (the floor's text minified 3 times)
const MAX_EMBERS = 4096;
const EDGE_OUT = 0.005; // a slab's edge stands this far out: the walls under it reach up to the floor on the same plane
const ROOF_GAP = 0.02; // a top that would lie on the floor above lies this much under it
export const FOG_FLOOR = 0.02; // the fog's lowest plane comes down to this height, the others fade out
export const BACKGROUND = "#0b0d0f";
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
  covered: LyingEntry[]; // the bodies the flat map has no room for: someone stands on them, or another died over them
  figures: FigureEntry[];
  icons: Record<string, IconShape[]>;
  portraits: Record<string, Portrait>;
  portraitOf: Record<string, string>; // {fighter key: the name of theirs in `portraits`}
  falls: Record<string, FallEntry>; // {fighter key: how they fell}: the bodies that go limp (map-3d-ragdoll)
  twitches: Record<string, TwitchEntry>; // {fighter key: how the body moves by itself}, of those in `falls`
  lost: Record<string, LostEntry>; // {fighter key: what came off}, of those in `falls` (dismemberment)
  rips: Record<string, Rip[]>; // {fighter key: what tore their clothes}, of those whose portrait has layers (torn-clothes)
  tearing: number; // settings.json's `tearing` and `shoes_slip`
  shoesSlip: number;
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
  mostCovered: number; // the stains on the cards (settings.json's `gore_most_covered`, `gore_spare_face`)
  spareFace: number;
  sideOverlay: boolean; // side-overlay: every card flat in its side's colour, with its ring and name tag
  bg: string; // the map's background: the level beyond the window fades to it (map-3d-tactical-transition)
}

// STAINS (the sides' material only): the stain canvas read at `suv` ((-1, -1): an unstained side), laid on the face's
// colour before the light (premultiplied: the canvas's edges never darken the face).
// The tactical transition's fold (map-3d-tactical-transition): `lift` scales the heights (the standing cells come down
// onto the floor), `flatten` (the morph's shape) moves a top's texture to its flat place (TOPS: `fuv`) and every
// shade to 1, `keep` eases the least light to none, and a point beyond the window (`inside`, in cells) is mixed by
// `outside` toward the map's background (`bgInk`): at the end the floor is lit and drawn as the flat map draws it.
// On a map with levels (map-3d-levels) `dim` is the share of its light a level below is drawn at, `veil` how much of a
// level shows while the view turns to it or from it.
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
uniform float alpha; uniform vec4 tint; uniform vec4 sideInk; uniform float dim; uniform float veil;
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
  if (sideInk.a > 0.5) { gl_FragColor = vec4(out_ ? mix(sideInk.rgb, bgInk, outside) : sideInk.rgb, c.a * alpha * veil); return; } // the side overlay: unlit, one colour
#ifdef STAINS
  if (vSuv.x >= 0.0) { vec4 st = texture2D(stains, vSuv, ${MIP_BIAS.toFixed(2)}); c.rgb = c.rgb * (1.0 - st.a) + st.rgb; }
#endif
  c.rgb = mix(c.rgb, tint.rgb, tint.a); // a frame's flash on a card
  vec2 at = vec2(vLit.x / cells.x, 1.0 - vLit.y / cells.y);
  vec4 m = texture2D(mul, at), s = texture2D(scr, at);
  vec3 light = max(mix(vec3(1.0), m.rgb, m.a), vec3(max(least, vOwn) * keep)); // as the page blends it: multiply ...
  vec3 lit = min(vec3(1.0), c.rgb * vShade * light);
  vec3 col = 1.0 - (1.0 - lit) * (1.0 - s.rgb * s.a * 0.8); // ... then screen
  col *= dim; // a level below the one shown
  gl_FragColor = vec4(out_ ? mix(col, bgInk, outside) : col, c.a * alpha * veil);
}`;

export const make = (w: number, h: number): HTMLCanvasElement => {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w));
  c.height = Math.max(1, Math.round(h));
  return c;
};

/** Quads gathered into one geometry (one draw call). */
export class Quads {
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
export const UNIT = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
];
export const ONES = [1, 1, 1, 1];

/** A callout: the cell it is about, its text and its colours. */
export type CallEntry = [number, number, string, string, string];

/** A shot flying (map-3d-motion): its effect, when it leaves (effect clock), its sprite. */
interface Flying {
  effect: Rising;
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

/** The light a material reads: a level's two canvases' textures and its size in cells. */
export interface Lit {
  mul: THREE.Texture;
  scr: THREE.Texture;
  cols: number;
  rows: number;
}

/** A material of the scene's shader: `map` lit by `lit`, at least `least` lit, `alpha` opaque. */
export function litMaterial(lit: Lit, map: THREE.Texture, { least = 0, alpha = 1 } = {}, opts: THREE.ShaderMaterialParameters = {}): THREE.ShaderMaterial {
  const uniforms = {
    map: { value: map },
    mul: { value: lit.mul },
    scr: { value: lit.scr },
    cells: { value: new THREE.Vector2(Math.max(1, lit.cols), Math.max(1, lit.rows)) },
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
    dim: { value: 1 },
    veil: { value: 1 },
  };
  return new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms, ...opts });
}

/** What a level asks of its scene. */
export interface Stage {
  readonly renderer: THREE.WebGLRenderer;
  readonly metrics: Metrics;
  /** The transition's fold now. */
  readonly fold: Fold;
  /** The floors' device pixels a CSS pixel (map-3d-levels: fewer on a map of many levels). */
  readonly floorDpr: number;
  /** The one WebGL context every level's light is worked out on. */
  readonly lightGpu: Gpu;
  /** The effect clock (the motion's player's). */
  clock: (now: number) => number;
  /** A test hook of `level`'s on the canvas. */
  say(level: Level3D, name: string, value: string): void;
  /** Where `level`'s shots are now (the hook's text, in the level's own heights). */
  shots(level: Level3D, places: [number, number, number][][]): void;
  /** The fold's shared uniforms on a material. */
  foldMaterial(material: THREE.ShaderMaterial): void;
  /** `o` out of the scene, what is its own given back (`kept`: the textures that aren't). */
  drop(o: THREE.Object3D, kept: (THREE.Texture | null)[]): void;
  /** Something changed: draw again. */
  touch(): void;
}

/** `c` as a texture of `renderer`: display values in, display values out (the canvases' colours, untouched). */
export function canvasTexture(renderer: THREE.WebGLRenderer, c: HTMLCanvasElement, sharp = false): THREE.CanvasTexture {
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.NoColorSpace;
  t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  if (sharp) t.magFilter = THREE.NearestFilter;
  return t;
}

/** One level drawn, in its group. */
export class Level3D implements Lit {
  readonly group = new THREE.Group();
  data: SceneData | null = null;
  cols = 0; // the node's cells (the whole text, the rulers too)
  rows = 0;
  win: [number, number, number, number] = [0, 0, 0, 0]; // the window: [col, row, cols, rows] of the node's cells
  // the floor: the node's cells with the window's taken from `floor` (no fighters, the standing cells' floor)
  readonly floorGrid = new CellGrid();
  private floorCanvas = make(1, 1);
  readonly floorMap = new MapCanvas(this.floorCanvas);
  private floorTex: THREE.CanvasTexture;
  private floorDirty = true;
  ready = false; // its floor was drawn once: it can show
  resting = false; // cut away: nothing of it is drawn, its light and its fog stopped
  // map-3d-levels: how much of it shows, the share of its light, whether it is the level shown; the cells under a floor
  private veil = 1;
  private dim = 1;
  private main = true;
  private roof: ReadonlySet<string> | null = null;
  private open: ReadonlySet<string> = new Set();
  hooks: Record<string, string> = {}; // its test hooks, as last said
  private floorAt = 0;
  private ground = new Ground();
  private liquid = new LiquidLayer();
  private wetFrame = -1;
  private under = make(1, 1);
  private over = make(1, 1);
  private lines = make(1, 1);
  private wet = make(1, 1);
  private mulCanvas = make(1, 1);
  private scrCanvas = make(1, 1);
  private light: LightLayer;
  private lightRenders = -1;
  mul: THREE.CanvasTexture;
  scr: THREE.CanvasTexture;
  private fogCanvas = make(1, 1);
  private fog: FogLayer;
  private fogTex: THREE.CanvasTexture;
  private fogPlanes: THREE.Mesh[] = [];
  private floorMesh: THREE.Mesh | null = null;
  solids: THREE.Mesh[] = [];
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
  private shown = { solids: "", fog: "" };
  // map-3d-vfx: the effects' plans, the pool their pieces are written into each frame, its meshes, the cracks' squares
  private vfx = new Vfx();
  private pieces = new Pieces();
  private vfxMeshes: VfxMeshes;
  private vfxMax = 0;
  private vfxLive = false; // the last write drew a motion's effect or a flight (one more write clears them)
  private standingAt = -Infinity; // when the burning tiles alone were last drawn (at most every STANDING_STEP_MS)
  private cracks = new Map<Planned, THREE.Sprite>();
  private built = new Map<string, BuiltSide>(); // the sides the scene builds (the flights end on their stains)
  private fires: Fire[] = [];
  private embers: THREE.Points | null = null;
  private embersMax = 0;
  private fireLit = 0;
  private flying: Flying[] = [];
  /** The drops of blood in the air over the level now (dismemberment: scene.ts gives them on each frame): where, how wide
   * and their colour, 0 to 1. */
  spurts: { at: [number, number, number]; size: number; ink: [number, number, number] }[] = [];
  /** What the bodies on the level that lost parts bled (scene.ts, as `spurts`): one stain with the floor's blood. */
  bled: Bled[] = [];
  /** What the dragged bodies laid and wiped here (map-3d-smears: the hand's, scene.ts gives it). */
  smears: LevelSmears | null = null;
  private smearsShown = 0; // its last change the floor shows
  private bledShown = "";
  private floorOwed: Box[] = []; // the boxes of cells that changed and are not drawn on the floor's canvas yet
  private floorDue = false; // some of them wait for no young mark's step: drawn on the next display frame
  private floorSetup = ""; // what the floor's canvas was sized by (setFloor())
  private groundSig = ""; // what changes the floor's marks anywhere (setGround()), as last drawn
  floorRev = 0; // the floor's drawings so far (the sheet is drawn again after one)

  constructor(
    private stage: Stage,
    readonly z: number,
    readonly artGrid: CellGrid, // the level's own cells (the flat map's): the light's fighters, never drawn
  ) {
    this.floorTex = this.texture(this.floorCanvas);
    this.stainTex = this.stainTexture();
    this.light = new LightLayer(this.mulCanvas, this.scrCanvas, undefined, undefined, stage.lightGpu);
    this.mul = this.smooth(this.mulCanvas);
    this.scr = this.smooth(this.scrCanvas);
    this.fog = new FogLayer(this.fogCanvas, make);
    this.fogTex = this.smooth(this.fogCanvas);
    this.liquid.onReady = () => (this.floorDirty = true);
    this.light.effectClock = (now) => stage.clock(now);
    this.ground.pooled = new PooledFloor();
    this.ground.airborne = true; // a fresh mark's flying pieces are the scene's (vfx/gore.ts) until they land
    this.vfxMeshes = new VfxMeshes(this.group, this.pieces);
  }

  private say(name: string, value: string): void {
    this.hooks[name] = value;
    this.stage.say(this, name, value);
  }

  private texture(c: HTMLCanvasElement, sharp = false): THREE.CanvasTexture {
    return canvasTexture(this.stage.renderer, c, sharp);
  }

  private material(map: THREE.Texture, look: { least?: number; alpha?: number } = {}, opts: THREE.ShaderMaterialParameters = {}): THREE.ShaderMaterial {
    const material = litMaterial(this, map, look, opts);
    this.stage.foldMaterial(material);
    return material;
  }

  private drop(o: THREE.Object3D): void {
    this.stage.drop(o, [this.floorTex, this.fogTex, this.atlasTex]);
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

  /** The window less its open air as planes at height `y`, their texture the node's cells' canvas (`uv` across the
   * whole text). */
  private sheet(y: number, material: THREE.Material): THREE.Mesh {
    const q = new Quads();
    for (const [c0, r0, cw, rh] of floorQuads(this.win, this.open)) {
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
    }
    const mesh = new THREE.Mesh(q.build(), material);
    this.group.add(mesh);
    return mesh;
  }

  /** Where the level stands: its height, how much of it shows, the share of its light, whether it is the one shown. */
  place(y: number, veil: number, dim: number, main: boolean): void {
    this.group.position.y = y;
    this.group.visible = this.ready && !this.resting && veil > 0;
    if (veil === this.veil && dim === this.dim && main === this.main) return;
    [this.veil, this.dim, this.main] = [veil, dim, main];
    this.applyFold();
  }

  /** Cut away: its light and its fog stop, its canvases stay as they are. */
  rest(): void {
    if (this.resting) return;
    this.resting = true;
    this.group.visible = false;
    this.dropEffects(); // given again if a motion still plays when it comes in
    this.light.set(null, null);
    this.fog.set(null, [], null);
  }

  /** The node's fields: what changed is built again. `roof`: the cells with a drawn floor over them (null: the level
   * above isn't drawn). */
  set(d: SceneData, roof: ReadonlySet<string> | null = null): void {
    const was = this.data;
    this.data = d;
    this.roof = roof;
    this.resting = false;
    const rows = d.cells.length;
    const cols = d.cells.reduce((w, r) => Math.max(w, r.length), 0);
    const fr = d.floor.length;
    const fc = d.floor.reduce((w, r) => Math.max(w, r.length), 0);
    const win: [number, number, number, number] = [d.solids.at[0], d.solids.at[1], fc, fr];
    const open = d.solids.open ?? [];
    const holed = open.length !== this.open.size || open.some(([c, r]) => !this.open.has(`${c},${r}`));
    if (holed) this.open = cellSet(open);
    const reshaped = holed || cols !== this.cols || rows !== this.rows || win.join() !== this.win.join();
    this.cols = cols;
    this.rows = rows;
    this.win = win;
    this.say("window", win.join(","));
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
    this.vfx.standing(d.flames, this.stage.clock(performance.now())); // standing-flames: the burning tiles' tongues
  }

  /** The level's cells a patch changed (its grid has them): the light told, the floor outside the window (a ruler). */
  cells(patch: CellPatch[]): void {
    const [c0, r0, cw, rh] = this.win;
    const outside = patch.filter(([x, y]) => x < c0 || y < r0 || x >= c0 + cw || y >= r0 + rh);
    if (outside.length) this.floorMap.drawCells(this.floorGrid, this.floorGrid.apply(outside));
    this.light.poke();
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
    this.stage.touch();
  }

  /** One display frame of what moves on its own (the floor, the stains, the light, the fog): whether anything did.
   * `whole`: the floor may be drawn whole now (else it waits: the levels are drawn one a frame). */
  step(now: number, whole = true): boolean {
    let moved = false;
    if (now - this.floorAt >= YOUNG_FRAME_MS && (this.bledSig() !== this.bledShown || (this.smears?.rev ?? 0) !== this.smearsShown)) this.floorDue = true;
    if (this.floorDirty) {
      if (!whole) return false;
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
    if (this.data && now - this.stainAt >= YOUNG_FRAME_MS && this.stainFrom.length && this.stainFrom[0] !== (this.smears?.sidesRev ?? 0)) {
      this.setStains(this.data); // a dragged body touched a side
      moved = true;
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
      this.mul.needsUpdate = this.scr.needsUpdate = true;
      moved = true;
    }
    if (this.fogPlanes.length) {
      this.fogTex.needsUpdate = true;
      moved = true;
    }
    return moved;
  }

  /** The effects of a display frame at `now` (`moved`: something else did): whether they moved. The pieces are drawn on
   * every frame while one plays (and once after, to clear them); the burning tiles alone at most every
   * STANDING_STEP_MS. `room`: the most pieces it may draw (what the levels before it leave of MAX_VFX). */
  stepEffects(now: number, moved: boolean, room = MAX_VFX): boolean {
    const fxNow = this.stage.clock(now);
    let any = moved || this.pieces.total > room;
    this.pieces.room = room;
    if (this.flying.length) {
      this.setShots(fxNow);
      any = true;
    }
    const lively = this.vfx.lively(fxNow, now) || this.fires.length > 0;
    const tiles = this.vfx.burning && now - this.standingAt >= STANDING_STEP_MS;
    if (lively || this.vfxLive || tiles || any) {
      this.drawEffects(fxNow, now);
      if (lively || this.vfxLive || tiles) any = true;
      this.vfxLive = lively;
      this.standingAt = now;
    }
    return any;
  }

  /** The effects' pieces drawn now. */
  get drawnPieces(): number {
    return this.pieces.total;
  }

  /** Whether its floor waits to be drawn whole. */
  get undrawn(): boolean {
    return this.floorDirty;
  }

  /** The transition's fold on everything it reaches, and the level's own place (place()): the standing
   * cells' heights, the fog's planes, the embers, the effects, the shared uniforms. */
  applyFold(): void {
    const f = this.stage.fold;
    for (const m of [this.floorMesh, ...this.solids, ...this.fogPlanes]) {
      if (!m) continue;
      const material = m.material as THREE.ShaderMaterial;
      this.stage.foldMaterial(material);
      material.uniforms.dim.value = this.dim;
      material.uniforms.veil.value = this.veil;
      if (this.fogPlanes.includes(m)) continue;
      material.transparent = this.veil < 1;
      material.depthWrite = this.veil > 0.5; // half there, it hides what is behind it no more
    }
    for (const m of this.solids) {
      (m.material as THREE.ShaderMaterial).uniforms.lift.value = f.lift;
      m.visible = f.lift > 0.001; // flat: the floor under them is the same drawing
    }
    for (const p of this.fogPlanes) {
      const [y, alpha] = p.userData.fog as [number, number];
      const low = p === this.fogPlanes[0];
      p.position.y = (FOG_FLOOR - y) * (low ? f.e : 0);
      (p.material as THREE.ShaderMaterial).uniforms.alpha.value = low && this.main ? alpha + (1 - alpha) * f.e : alpha * (1 - f.e); // the tactical view has the shown level's alone
    }
    if (this.embers) (this.embers.material as THREE.PointsMaterial).opacity = f.fade * this.veil;
    this.vfxMeshes.fade(f.fade * this.veil, this.dim);
  }

  /** Everything given back. */
  dispose(): void {
    this.light.release();
    this.ground.release();
    this.fog.stop();
    this.vfx.drop();
    this.vfxMeshes.dispose();
    for (const o of [...this.group.children]) this.drop(o);
    this.group.removeFromParent();
    for (const t of [this.floorTex, this.mul, this.scr, this.fogTex, this.atlasTex, this.stainTex]) t?.dispose();
  }

  /** The cell of a hit on what stands up or on an edge, or null: just behind the face, off the open air. */
  cellBehind(hit: THREE.Intersection): [number, number] | null {
    if (!hit.face) return null;
    const n = hit.face.normal;
    return floorCell(hit.point.x - n.x * 0.01, hit.point.z - n.z * 0.01, this.win);
  }

  /** The floor's cell at (`x`, `z`), or null over open air and outside the window. */
  cellOn(x: number, z: number): [number, number] | null {
    const cell = floorCell(x, z, this.win);
    return cell && !this.open.has(cell.join()) ? cell : null;
  }

  /** The motion's effects from `start` (effect clock): planned for the scene's own pieces (vfx/), the fires told to
   * the light (the flames light the map, as on the flat map), the shots' sprites made. */
  effects(effects: FireEffect[], start: number): void {
    this.vfx.start(effects as Effect[], start);
    const fires = effects.filter((e) => e.kind === "fire" && e.cells?.length);
    if (fires.length) {
      this.light.addEffects(fires, start);
      this.fireLit++;
      this.say("fireLit", String(this.fireLit));
    }
    for (const e of fires) this.fires.push({ effect: e, start: start + e.at });
    for (const e of effects as unknown as Rising[]) {
      if (e.kind !== "shot" || !Array.isArray(e.from) || !Array.isArray(e.to)) continue;
      const tex = new THREE.CanvasTexture(shotCanvas(e.glyph, e.colour || SHOT_COLOUR));
      tex.colorSpace = THREE.SRGBColorSpace;
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthWrite: false }));
      sprite.scale.set(0.7, 0.7, 1);
      sprite.renderOrder = 8;
      sprite.visible = false;
      this.group.add(sprite);
      this.flying.push({ effect: e, start: start + e.at, sprite });
    }
    this.stage.touch();
  }

  /** The shots gone (they are handed out again, or the motion ended). */
  dropShots(): void {
    this.vfx.dropShots();
    for (const f of this.flying) this.drop(f.sprite);
    this.flying = [];
  }

  /** The effects gone at once (a key cut the motion short): the motion's, not the burning tiles nor the marks. */
  dropEffects(): void {
    this.vfx.drop();
    this.fires = [];
    this.dropShots();
    this.stage.touch();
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
    this.stage.touch();
  }

  private setupCanvas(map: MapCanvas): void {
    const m = this.stage.metrics;
    const chars = this.cols * 2;
    const dpr = Math.max(0.5, Math.min(this.stage.floorDpr, MAX_TEXTURE / Math.max(1, chars * m.cw), MAX_TEXTURE / Math.max(1, this.rows * m.lh)));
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
    const setup = JSON.stringify([this.stage.metrics, this.stage.floorDpr, this.cols, this.rows]);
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
    for (const c of [this.mulCanvas, this.scrCanvas]) [c.width, c.height] = [Math.max(1, this.cols * LIGHT_PX), Math.max(1, this.rows * LIGHT_PX)];
    this.mul.dispose();
    this.scr.dispose();
    this.mul = this.smooth(this.mulCanvas);
    this.scr = this.smooth(this.scrCanvas);
    [this.fogCanvas.width, this.fogCanvas.height] = [Math.max(1, this.cols * FOG_PX), Math.max(1, this.rows * FOG_PX)];
    this.fogTex.dispose();
    this.fogTex = this.smooth(this.fogCanvas);
    this.shown = { solids: "", fog: "" }; // their materials hold the old textures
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
      this.say("covers", [...covers].map(([k, s]) => `${k}=${stainKey(s)}`).join(";"));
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
    this.ground.bled = this.bled;
    this.bledShown = this.bledSig();
    this.ground.smears = this.smears;
    this.smearsShown = this.smears?.rev ?? 0;
    this.saySmears();
    const lit = this.ground.compose(this.under, this.over, c.place(), d.raised, rect, now, make);
    this.floorOwed.push(...this.ground.changed());
    const lined = drawPaths(this.lines, c.place(), d.paths, d.pathColours);
    c.ground = { under: this.under, over: lit ? this.over : null, paths: lined ? this.lines : null, tops: this.ground.tops, liquid: flows ? { image: this.wet, ready: this.liquid.ready } : null };
  }

  /** The `smears` hook (the cells of the floor, the tops and the sides that hold some) and the `wiped` one (cells). */
  private saySmears(): void {
    if (!this.smears?.rev && this.hooks.smears === undefined) return;
    this.say("smears", (this.smears?.holds ?? [0, 0, 0]).join(","));
    this.say("wiped", String(this.smears?.wipes ?? 0));
  }

  private bledSig(): string {
    return this.bled.map((b) => `${b.key}:${bledSig(b)}`).join(";");
  }

  private drawFloor(now: number): void {
    this.composeFloor(now);
    this.floorRev++;
    this.floorMap.drawAll(this.floorGrid);
    this.floorOwed = [];
    this.floorTex.needsUpdate = true;
    this.floorDirty = this.floorDue = false;
    this.ready = true;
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

  /** Every standing cell as quads in two meshes: the tops (the cells' drawing), the sides (the faces' patterns); the
   * steps of the stairs among them, and a third mesh for the slab's edges on a level above the ground. */
  private setSolids(d: SceneData): void {
    const glow = this.glowing(d);
    const key = JSON.stringify([d.solids, [...glow], this.roof && [...this.roof]]);
    if (key === this.shown.solids && this.solids.length) return;
    this.shown.solids = key;
    for (const m of this.solids) this.drop(m);
    const up = d.solids.up ?? [];
    const { tops, sides, shapes } = this.standingQuads(d.solids, glow);
    const n = shapes.length;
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
    this.atlasTex = this.texture(faceAtlas(shapes, make), true);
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
    if (this.z > 0) this.solids.push(this.edges());
    const steps = cellSet(up);
    this.solidQuads = [tops, sides];
    this.sideKeys = sides.map((q) => (steps.has(q.cell.join()) ? "" : sideKey(q.cell[0], q.cell[1], q.face ?? "s"))); // no stain on a step
    this.stainFrom = []; // the sides are new: their `suv` written again
    this.group.add(...this.solids);
    this.say("solids", `${tops.length},${sides.length}`);
    this.applyFold();
  }

  /** What stands up as quads and the shapes they name: the standing cells (up to the floor over them where there is
   * one), and the stairs as steps in their cells' place. */
  private standingQuads(solids: Solids, glow: Set<string>): { tops: Quad[]; sides: Quad[]; shapes: Solids["shapes"] } {
    const roof = this.roof?.size ? { cells: this.roof, height: STOREY } : null;
    const up = solids.up ?? [];
    if (!up.length && !roof) return { ...buildSolids(solids, glow), shapes: solids.shapes };
    const steps = cellSet(up);
    const [ax, ay] = solids.at;
    const cells = up.length ? solids.cells.map((row, r) => row.map((k, c) => (steps.has(`${ax + c},${ay + r}`) ? 0 : k))) : solids.cells;
    const { tops, sides } = buildSolids({ ...solids, cells }, glow, true, roof);
    const stairs = stairQuads(up, this.stairs);
    const shapes = up.length ? [...solids.shapes, STAIR_SHAPE] : solids.shapes;
    for (const q of [...stairs.tops, ...stairs.sides]) q.shape = shapes.length - 1;
    tops.push(...stairs.tops);
    for (const q of tops) for (const p of q.p) p[1] = Math.min(p[1], STOREY - ROOF_GAP);
    return { tops, sides: [...sides, ...stairs.sides], shapes };
  }

  /** The height of the level's steps. */
  get stairs(): number {
    return stairHeight(this.roof !== null);
  }

  /** The edges of the slab the level stands on. */
  private edges(): THREE.Mesh {
    const q = new Quads();
    const out = { n: [0, -EDGE_OUT], s: [0, EDGE_OUT], e: [EDGE_OUT, 0], w: [-EDGE_OUT, 0] };
    for (const e of slabEdges(this.win, this.open)) q.add(e.p.map(([x, y, z]) => [x + out[e.face ?? "s"][0], y, z + out[e.face ?? "s"][1]]), e.uv.map(([u, v]) => [atlasU(0, 1, u), v]), e.lit, e.shade);
    return new THREE.Mesh(q.build(), this.material(this.texture(faceAtlas([SLAB_SHAPE], make))));
  }

  /** The sides' stains (stains.ts): placed again when what they come from changed, the changed slots painted, the
   * sides' `suv` written when the slots moved, the texture sent only when a slot was painted. */
  private setStains(d: SceneData): void {
    const from = [this.smears?.sidesRev ?? 0, d.ground, d.spills, this.shown.solids, d.raised, d.round, d.gore, d.overkill, JSON.stringify(d.markStyle), d.freshFrom, d.flames, d.cold, !!d.wet?.light];
    if (from.length === this.stainFrom.length && from.every((v, i) => v === this.stainFrom[i])) return;
    const rebuilt = !this.stainFrom.length;
    this.stainFrom = from;
    const sides = this.solidQuads[1] ?? [];
    const built = builtSides(sides.filter((_, i) => this.sideKeys[i]), d.solids.shapes);
    this.built = built;
    const scene = sceneOf(d.gore, d.raised, d.flames, d.cold, d.liquid?.water ?? [], d.overkill);
    const placed = placeStains(d.ground, built, scene, { style: d.markStyle, round: d.round, freshFrom: d.freshFrom, spills: d.spills, light: !!d.wet?.light });
    if (this.smears && d.gore) smearStains(placed, built, this.smears, d.ground.length);
    const tallest = Math.max(this.roof?.size ? STOREY : 0, ...d.solids.shapes.map((s) => s[0]));
    const now = performance.now();
    const { painted, moved, resized } = this.stainAtlas.set(placed, tallest, d.markStyle, now, d.round);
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
    this.say("stains", `${this.stainAtlas.sides},${this.stainAtlas.slots}`);
    this.say("stainSides", counts.join(";"));
    this.saySmears();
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
    this.stage.touch();
  }

  private uploadStains(): void {
    this.stainTex.needsUpdate = true;
    this.stainUploads++;
    this.say("stainUploads", String(this.stainUploads));
    this.stage.touch();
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
    this.say("fog", String(this.fogPlanes.length));
    this.applyFold();
  }

  /** The embers over the burning cells and the standing flames at `now` (effect clock): whether any shows. */
  private setEmbers(now: number): boolean {
    const d = this.data;
    const standing = d ? d.flames : [];
    this.fires = this.fires.filter((f) => burning([f], now));
    if (!this.fires.length && !standing.length) {
      if (this.embers) this.embers.visible = false;
      this.say("embers", "0");
      return false;
    }
    if (!this.embers) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(MAX_EMBERS * 3), 3));
      g.setAttribute("color", new THREE.Float32BufferAttribute(new Float32Array(MAX_EMBERS * 3), 3));
      const m = new THREE.PointsMaterial({ size: 0.07, vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: this.stage.fold.fade });
      this.embers = new THREE.Points(g, m);
      this.embers.renderOrder = 7;
      this.embers.frustumCulled = false;
      this.group.add(this.embers);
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
    this.say("embers", String(list.length));
    this.say("embersMax", String(this.embersMax));
    return list.length > 0;
  }

  /** The effects' pieces at `now` (effect clock; the marks' flights at `wall`, the wall clock) into their meshes, the
   * cracks' squares, the embers, and their hooks. */
  private drawEffects(now: number, wall: number): void {
    const written = measure("vfx", () => this.vfx.write(now, wall, this.pieces));
    for (const { at, size, ink } of this.spurts) this.pieces.push(SPECK, ...at, size, size, 0, ...ink, 1);
    this.vfxMeshes.update(this.pieces, this);
    this.setCracks(written.cracks);
    this.setEmbers(now);
    this.vfxMax = Math.max(this.vfxMax, this.pieces.total);
    this.say("vfx", KIND_NAMES.map((_, k) => this.pieces.counts[k]).join(","));
    this.say("vfxMax", String(this.vfxMax));
    this.say("airborne", String(written.airborne));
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
        this.group.add(sprite);
        this.cracks.set(plan, sprite);
      }
      sprite.material.opacity = alpha * this.stage.fold.fade * this.veil;
    }
    this.say("cracks", String(this.cracks.size));
  }

  /** The shots at `now` (effect clock): each at its place on its line (shotHeight()); whether any flies. */
  private setShots(now: number): boolean {
    const shown: [number, number, number][][] = [];
    this.flying = this.flying.filter((f) => {
      const t = now - f.start;
      if (t > f.effect.ms) {
        this.drop(f.sprite);
        return false;
      }
      const on = shotAt(f.effect, t);
      const at: [number, number, number] | null = on && [on[0], shotHeight(f.effect, t), on[1]];
      f.sprite.visible = !!at;
      f.sprite.material.opacity = this.stage.fold.fade * this.veil;
      if (at) {
        f.sprite.position.set(...at);
        // its place, then its trail's specks (vfx/shots.ts), each after a `|`
        const trail = Array.from({ length: SHOT_TRAIL }, (_, i): [ReturnType<typeof trailAt>, number] => [trailAt(f.effect, t, i + 1), shotHeight(f.effect, t, i + 1)]);
        shown.push([at, ...trail.flatMap(([p, y]): [number, number, number][] => (p ? [[p[0], y, p[1]]] : []))]);
      }
      return true;
    });
    this.stage.shots(this, shown);
    return this.flying.length > 0;
  }
}
