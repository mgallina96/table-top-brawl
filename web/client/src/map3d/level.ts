// One level of the fight map in the 3D scene (web-map-3d): a group with everything drawn from that level's own fields.
// Its floor (MapCanvas), marks (Ground), liquids, light (LightLayer), fog (FogLayer), what stands up (solids.ts,
// faces.ts) with its stains (stains.ts), and its effects (vfx/, embers.ts, the shots, the cracks). The scene
// (scene.ts) holds the camera, the cards, the labels, the picking and the transition, and drives its levels: set()
// with the node's fields, cells() and floor() with its patches, step() and drawEffects() on a display frame.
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
import { sceneOf } from "../gore";
import type { FigureEntry, IconShape } from "../icons";
import { LightLayer, type LightData } from "../light";
import { LiquidLayer, frameAt } from "../liquid";
import type { LivingEntry, LyingEntry } from "../lying";
import { drawPaths, type PathColours, type PathEntry } from "../paths";
import { measure } from "../perf";
import type { Cell, CellPatch } from "../protocol";
import { SHOT_COLOUR, type ShotEffect } from "../shots";
import type { WetField } from "../wet";
import type { SpillsField } from "../acid";
import { shadowCells } from "./cards";
import { burning, embersAt, type Fire } from "./embers";
import { shotPlace } from "./moves";
import { atlasU, faceAtlas } from "./faces";
import type { Fold } from "./morph";
import { buildSolids, type Quad, type Solids } from "./solids";
import { builtSides, cornerU, placeStains, sideKey, StainAtlas, type BuiltSide } from "./stains";
import { KIND_NAMES, Pieces } from "./vfx/arc";
import { CRACK_HEIGHT, CRACK_SIZE } from "./vfx/dust";
import { VfxMeshes } from "./vfx/draw";
import { Vfx, type Effect } from "./vfx/index";
import { SHOT_HEIGHT, SHOT_TRAIL, trailAt } from "./vfx/shots";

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
  };
  return new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms, ...opts });
}

/** What a level asks of its scene. */
export interface Stage {
  readonly renderer: THREE.WebGLRenderer;
  readonly metrics: Metrics;
  /** The transition's fold now. */
  readonly fold: Fold;
  /** The effect clock (the motion's player's). */
  clock: (now: number) => number;
  /** A test hook of `level`'s on the canvas. */
  say(level: Level3D, name: string, value: string): void;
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
  private floorOwed: Box[] = []; // the boxes of cells that changed and are not drawn on the floor's canvas yet
  private floorDue = false; // some of them wait for no young mark's step: drawn on the next display frame
  private floorSetup = ""; // what the floor's canvas was sized by (setFloor())
  private groundSig = ""; // what changes the floor's marks anywhere (setGround()), as last drawn
  floorRev = 0; // the floor's drawings so far (the sheet is drawn again after one)

  constructor(
    private stage: Stage,
    readonly artGrid: CellGrid, // the level's own cells (the flat map's): the light's fighters, never drawn
  ) {
    this.floorTex = this.texture(this.floorCanvas);
    this.stainTex = this.stainTexture();
    this.light = new LightLayer(this.mulCanvas, this.scrCanvas);
    this.mul = this.smooth(this.mulCanvas);
    this.scr = this.smooth(this.scrCanvas);
    this.fog = new FogLayer(this.fogCanvas, make);
    this.fogTex = this.smooth(this.fogCanvas);
    this.liquid.onReady = () => (this.floorDirty = true);
    this.light.effectClock = (now) => stage.clock(now);
    this.ground.airborne = true; // a fresh mark's flying pieces are the scene's (vfx/gore.ts) until they land
    this.vfxMeshes = new VfxMeshes(this.group, this.pieces);
  }

  private say(name: string, value: string): void {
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
    this.group.add(mesh);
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

  /** One display frame of what moves on its own (the floor, the stains, the light, the fog): whether anything did. */
  step(now: number): boolean {
    let moved = false;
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
   * STANDING_STEP_MS. */
  stepEffects(now: number, moved: boolean): boolean {
    const fxNow = this.stage.clock(now);
    let any = moved;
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

  /** The transition's fold on everything it reaches: the standing cells' heights, the fog's planes, the embers, the
   * effects, the shared uniforms. */
  applyFold(): void {
    const f = this.stage.fold;
    for (const m of [this.floorMesh, ...this.solids, ...this.fogPlanes]) if (m) this.stage.foldMaterial(m.material as THREE.ShaderMaterial);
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
    for (const e of effects as unknown as ShotEffect[]) {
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

  /** The effects gone at once (a key cut the motion short): the motion's, not the burning tiles nor the marks. */
  dropEffects(): void {
    this.vfx.drop();
    this.fires = [];
    for (const f of this.flying) this.drop(f.sprite);
    this.flying = [];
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
    const setup = JSON.stringify([this.stage.metrics, this.cols, this.rows]);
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
    this.group.add(...this.solids);
    this.say("solids", `${tops.length},${sides.length}`);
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
    this.say("stains", `${this.stainAtlas.sides},${this.stainAtlas.slots}`);
    this.say("stainSides", counts.join(";"));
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
      sprite.material.opacity = alpha * this.stage.fold.fade;
    }
    this.say("cracks", String(this.cracks.size));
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
      f.sprite.material.opacity = this.stage.fold.fade;
      if (at) {
        f.sprite.position.set(...at);
        // its place, then its trail's specks (vfx/shots.ts), each after a `|`
        const trail = Array.from({ length: SHOT_TRAIL }, (_, i) => trailAt(f.effect, t, i + 1));
        shown.push([at, ...trail.flatMap((p) => (p ? [[p[0], SHOT_HEIGHT, p[1]]] : []))].map((p) => p.map((v) => v.toFixed(3)).join(",")).join("|"));
      }
      return true;
    });
    this.say("shots", shown.join(";"));
    return this.flying.length > 0;
  }
}
