// The fight map as a three.js scene (web-map-3d). Nothing is drawn again from scratch: the client's own layers draw
// on canvases as they do for the flat map (MapCanvas for the floor and for the tops, Ground's marks, the liquids'
// loop, the paths, LightLayer's darkness and glow, FogLayer) and the scene takes those canvases as textures, sent to
// the GPU again only when their canvas changed. New here: what stands up (solids.ts, faces.ts), the cards
// (cards.ts), the camera and the picking.
//
// One cell is one unit: x the node's column, z its row, y up; the scene is in the node's own cells, so every field
// the node already has (the light, the fog, the marks, the fighters) is read as it comes. It shows the window the
// host sends (`floor`'s cells, from `solids.at`), from a fixed camera looking north, tilted TILT degrees from
// straight down, the whole window in view and centred.
//
// Colours are display values throughout: the canvases' colours go in as they are (NoColorSpace) and one raw shader
// lights everything (multiply by the darkness canvas, then screen the glow, as the page blends them over the flat
// map), read at the point's place on the floor.
import * as THREE from "three";
import { FogLayer, type FogData } from "../fog";
import { CellGrid, MapCanvas, SOLID, TOP, type Metrics } from "../grid";
import { Ground, YOUNG_FRAME_MS, type GroundMark, type LiquidCells, type MarkStyle } from "../ground";
import { sceneOf } from "../gore";
import type { FigureEntry, IconShape } from "../icons";
import { LightLayer, type LightData } from "../light";
import { LiquidLayer, frameAt } from "../liquid";
import type { LivingEntry, LyingEntry } from "../lying";
import { drawPaths, type PathColours, type PathEntry } from "../paths";
import type { Cell, CellPatch } from "../protocol";
import type { WetField } from "../wet";
import type { SpillsField } from "../acid";
import { cardCanvas, cardsOf, inkAt, LEAN, tagCanvas, type Card } from "./cards";
import { atlasU, faceAtlas } from "./faces";
import { floorCell } from "./pick";
import { buildSolids, drawnHeight, type Quad, type Solids } from "./solids";

export const TILT = 38; // degrees from straight down
export const FOV = 26; // the camera's vertical field of view, degrees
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
const RAD = Math.PI / 180;
const BACKGROUND = "#0b0d0f";
const BLANK: Cell = ["  ", "#000000", BACKGROUND, 0];

/** What the scene draws: the map node's fields. */
export interface SceneData {
  cells: Cell[][];
  floor: Cell[][];
  solids: Solids;
  living: LivingEntry[];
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
}

const VS = `
attribute vec2 lit; attribute float shade; attribute float own;
varying vec2 vUv; varying vec2 vLit; varying float vShade; varying float vOwn;
void main() {
  vUv = uv; vLit = lit; vShade = shade; vOwn = own;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}`;
const FS = `
uniform sampler2D map; uniform sampler2D mul; uniform sampler2D scr; uniform vec2 cells; uniform float least;
uniform float alpha;
varying vec2 vUv; varying vec2 vLit; varying float vShade; varying float vOwn;
void main() {
  vec4 c = texture2D(map, vUv);
  if (c.a * alpha < 0.02) discard;
  vec2 at = vec2(vLit.x / cells.x, 1.0 - vLit.y / cells.y);
  vec4 m = texture2D(mul, at), s = texture2D(scr, at);
  vec3 light = max(mix(vec3(1.0), m.rgb, m.a), vec3(max(least, vOwn))); // as the page blends it: multiply ...
  vec3 lit = min(vec3(1.0), c.rgb * vShade * light);
  gl_FragColor = vec4(1.0 - (1.0 - lit) * (1.0 - s.rgb * s.a * 0.8), c.a * alpha); // ... then screen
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

/** A fighter in the scene: their card, its picture, its tag. */
interface Standing {
  card: Card;
  body: THREE.Group;
  mesh: THREE.Mesh;
  picture: HTMLCanvasElement;
}

let halo: THREE.CanvasTexture | null = null;

/** The halo's soft disc (one texture for every light). */
function haloTexture(): THREE.CanvasTexture {
  if (halo) return halo;
  const c = make(64, 64);
  const g = c.getContext("2d")!;
  const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, "#ffffff");
  r.addColorStop(0.25, "#ffffff66");
  r.addColorStop(1, "#ffffff00");
  g.fillStyle = r;
  g.fillRect(0, 0, 64, 64);
  halo = new THREE.CanvasTexture(c);
  return halo;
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
  // the tops: the node's own cells
  private artGrid = new CellGrid();
  private artCanvas = make(1, 1);
  private artMap = new MapCanvas(this.artCanvas);
  private artTex: THREE.CanvasTexture;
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
  private halos: THREE.Sprite[] = [];
  private standing: Standing[] = [];
  private shown = { solids: "", cards: "", fog: "", halos: "" };
  private size: [number, number, number] = [0, 0, 1];
  private running = false;
  private dirty = true;
  private ray = new THREE.Raycaster();

  constructor(
    readonly canvas: HTMLCanvasElement,
    private renderer: THREE.WebGLRenderer,
    private metrics: Metrics,
  ) {
    this.scene.background = new THREE.Color(BACKGROUND);
    this.floorTex = this.texture(this.floorCanvas);
    this.artTex = this.texture(this.artCanvas);
    this.light = new LightLayer(this.mul, this.scr);
    this.mulTex = this.smooth(this.mul);
    this.scrTex = this.smooth(this.scr);
    this.fog = new FogLayer(this.fogCanvas, make);
    this.fogTex = this.smooth(this.fogCanvas);
    this.liquid.onReady = () => (this.floorDirty = true);
    canvas.addEventListener("webglcontextlost", this.lose);
    canvas.dataset.mode = "gl";
    canvas.dataset.renders = "0";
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
    };
    return new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms, ...opts });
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
    if (reshaped || d.cells !== was?.cells) {
      this.artGrid.set(d.cells);
      this.setupCanvas(this.artMap);
      this.artMap.drawAll(this.artGrid);
      this.artTex.dispose();
      this.artTex = this.texture(this.artCanvas);
      this.shown.solids = ""; // the tops' material holds the texture
    }
    if (reshaped || d.floor !== was?.floor || d.cells !== was?.cells) this.setFloor(d);
    if (reshaped) this.resizeLayers();
    if (reshaped || !this.floorMesh) {
      if (this.floorMesh) this.drop(this.floorMesh);
      this.floorMesh = this.sheet(0, this.material(this.floorTex));
    }
    this.setGround(d, was);
    this.setLight(d);
    this.setSolids(d);
    this.setHalos(d);
    this.setFog(d, reshaped);
    this.setCards(d);
    this.dirty = true;
    this.run();
  }

  /** The node's cells a patch changed: the tops drawn again there, the light told (a fighter's cell). */
  cells(patch: CellPatch[]): void {
    const changed = this.artGrid.apply(patch);
    if (changed.length) {
      this.artMap.drawCells(this.artGrid, changed);
      this.artTex.needsUpdate = true;
    }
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
    this.floorGrid.set(rows);
    this.setupCanvas(this.floorMap);
    this.floorTex.dispose();
    this.floorTex = this.texture(this.floorCanvas);
    if (this.floorMesh) (this.floorMesh.material as THREE.ShaderMaterial).uniforms.map.value = this.floorTex;
    this.floorDirty = true;
  }

  /** The ground's canvases (the marks, their light, the paths, the liquids) and the light's and the fog's, sized. */
  private resizeLayers(): void {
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
    this.shown = { solids: "", cards: "", fog: "", halos: "" }; // their materials hold the old textures
    if (this.floorMesh) {
      this.drop(this.floorMesh);
      this.floorMesh = null;
    }
  }

  private setGround(d: SceneData, was: SceneData | null): void {
    const g = this.ground;
    if (was && d.ground === was.ground && d.paths === was.paths && d.liquid === was.liquid && d.wet === was.wet && d.spills === was.spills && !this.floorDirty) return;
    const now = performance.now();
    g.setLiquid(d.liquid);
    g.setWet(d.wet, d.raised);
    g.setAcid(d.spills, d.wet, d.raised, now);
    g.setGore(sceneOf(d.gore, d.raised, d.flames, d.cold, d.liquid?.water ?? [], d.overkill));
    g.update(d.ground, d.markStyle, now, d.freshFrom, d.round);
    this.floorDirty = true;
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
    const lined = drawPaths(this.lines, c.place(), d.paths, d.pathColours);
    c.ground = { under: this.under, over: lit ? this.over : null, paths: lined ? this.lines : null, liquid: flows ? { image: this.wet, ready: this.liquid.ready } : null };
  }

  private drawFloor(now: number): void {
    this.composeFloor(now);
    this.floorMap.drawAll(this.floorGrid);
    this.floorTex.needsUpdate = true;
    this.floorDirty = false;
    this.floorAt = now;
  }

  /** The light's view: the node's cells at LIGHT_PX a cell, the fighters' cells and the callouts' read from the cells. */
  private setLight(d: SceneData): void {
    const P = LIGHT_PX;
    const flagged = (flag: number) => () => {
      const out: [number, number][] = [];
      this.artGrid.rows.forEach((row, r) => row.forEach((cell, c) => cell && cell[3] & flag && out.push([c, r])));
      return out;
    };
    this.light.set(d.light, {
      cols: this.cols,
      rows: this.rows,
      place: { w: P, h: P, ox: 0, oy: 0 },
      size: [this.cols * P, this.rows * P],
      rect: (c, r) => [c * P, r * P, (c + 1) * P, (r + 1) * P],
      fighters: flagged(SOLID),
      unshaded: flagged(TOP),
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
    this.solids = [new THREE.Mesh(qt.build(), this.material(this.artTex)), new THREE.Mesh(qs.build(), this.material(this.atlasTex))];
    this.solidQuads = [tops, sides];
    this.scene.add(...this.solids);
    this.canvas.dataset.solids = `${tops.length},${sides.length}`;
  }

  /** A halo at each light in the window: what the light field can't show, the lamp itself burning. */
  private setHalos(d: SceneData): void {
    const [c0, r0, cw, rh] = this.win;
    const lights = (d.light?.lights ?? []).filter(([x, y]) => x >= c0 && y >= r0 && x < c0 + cw && y < r0 + rh);
    const key = JSON.stringify([lights, d.solids.cells]);
    if (key === this.shown.halos) return;
    this.shown.halos = key;
    for (const s of this.halos) this.drop(s);
    this.halos = lights.map(([x, y, n, colour]) => {
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: haloTexture(), color: colour, blending: THREE.AdditiveBlending, depthWrite: false, opacity: 0.45 }));
      s.position.set(x + 0.5, (drawnHeight(d.solids, x - c0, y - r0) || 0.1) + 0.1, y + 0.5);
      s.scale.setScalar(Math.min(2.4, 0.6 + n * 0.22));
      s.renderOrder = 4;
      this.scene.add(s);
      return s;
    });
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
          return mesh;
        })
      : [];
    this.canvas.dataset.fog = String(this.fogPlanes.length);
  }

  /** The fighters as cards: a standing one leans back facing the camera, a lying one lies flat on their cell. */
  private setCards(d: SceneData): void {
    const cards = cardsOf(d.living, d.lying, d.figures, d.cells);
    const key = JSON.stringify([cards, Object.keys(d.icons)]);
    if (key === this.shown.cards) return;
    this.shown.cards = key;
    for (const s of this.standing) this.drop(s.body);
    this.standing = cards.map((card) => this.stand(card, d));
    this.canvas.dataset.cards = cards.map((c) => [c.key, c.w.toFixed(2), c.h.toFixed(2), c.lying ? 1 : 0, c.tag ? c.label : ""].join(":")).join(";");
  }

  private stand(card: Card, d: SceneData): Standing {
    const [cx, cz] = [card.cell[0] + card.size / 2, card.cell[1] + card.size / 2];
    const picture = cardCanvas(card, d.icons, make);
    const q = new Quads();
    const [w, h] = [card.w, card.h];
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
    const mesh = new THREE.Mesh(q.build(), material);
    mesh.renderOrder = 3;
    const body = new THREE.Group();
    body.position.set(cx, 0, cz);
    const flat = (g: THREE.BufferGeometry, color: string, opacity: number, y: number) => {
      const o = new THREE.Mesh(g.rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false }));
      o.position.y = y;
      o.renderOrder = 1;
      return o;
    };
    const r = 0.46 * card.size;
    if (card.lying) {
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.set(0, 0.03, h / 2);
      const pivot = new THREE.Group();
      pivot.rotation.y = -card.side * (Math.PI / 2);
      pivot.add(mesh);
      body.add(pivot);
    } else {
      const lean = LEAN * RAD;
      const foot = FOOT_AHEAD * card.size;
      mesh.rotation.x = -lean;
      mesh.position.z = foot;
      body.add(flat(new THREE.CircleGeometry(r, 32), "#000000", 0.5, 0.012), flat(new THREE.RingGeometry(r * 0.9, r, 40), card.colour, 0.9, 0.02), mesh);
      if (card.tag) {
        const tex = new THREE.CanvasTexture(tagCanvas(card.label, card.colour, make));
        tex.colorSpace = THREE.SRGBColorSpace;
        const tag = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, depthWrite: false }));
        tag.scale.set(0.62, 0.36, 1);
        tag.renderOrder = 9; // over everything: a tall thing in front never hides who is behind it
        tag.position.set(0, Math.cos(lean) * h * 1.02 + 0.3, foot - Math.sin(lean) * h * 1.02);
        body.add(tag);
      }
    }
    this.scene.add(body);
    return { card, body, mesh, picture };
  }

  private drop(o: THREE.Object3D): void {
    this.scene.remove(o);
    o.traverse((x) => {
      const mesh = x as THREE.Mesh;
      mesh.geometry?.dispose();
      for (const mat of [mesh.material].flat() as (THREE.Material & { map?: THREE.Texture; uniforms?: Record<string, THREE.IUniform> })[]) {
        if (!mat) continue;
        if (mat.map && mat.map !== halo) mat.map.dispose();
        const own = mat.uniforms?.map?.value as THREE.Texture | undefined;
        if (own && own !== this.floorTex && own !== this.artTex && own !== this.fogTex && own !== this.atlasTex) own.dispose();
        mat.dispose();
      }
    });
  }

  /** The canvas's size in CSS pixels and the page's device-pixel ratio. */
  resize(w: number, h: number, dpr: number): void {
    if (w === this.size[0] && h === this.size[1] && dpr === this.size[2]) return;
    this.size = [w, h, dpr];
    this.renderer.setPixelRatio(Math.min(2, dpr));
    this.renderer.setSize(Math.max(1, w), Math.max(1, h), false);
    this.dirty = true;
    this.run();
  }

  /** The camera, as far from the window's centre as it must be for the whole window (and its walls) to show. */
  private place(): void {
    const [w, h] = this.size;
    const cam = this.camera;
    cam.aspect = Math.max(0.1, w / Math.max(1, h));
    const [c0, r0, cw, rh] = this.win;
    const [cx, cz] = [c0 + cw / 2, r0 + rh / 2];
    const t = TILT * RAD;
    const points = [
      [c0, 0, r0],
      [c0 + cw, 0, r0],
      [c0, 0, r0 + rh],
      [c0 + cw, 0, r0 + rh],
      [c0, 1.2, r0],
      [c0 + cw, 1.2, r0],
    ].map(([x, y, z]) => new THREE.Vector3(x, y, z));
    const at = (r: number) => {
      cam.position.set(cx, r * Math.cos(t), cz + r * Math.sin(t));
      cam.up.set(0, 1, 0);
      cam.lookAt(cx, 0, cz);
      cam.updateMatrixWorld();
      cam.updateProjectionMatrix();
    };
    const fits = (r: number) => {
      at(r);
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
    at(hi);
    cam.far = hi * 3 + 50;
    cam.updateProjectionMatrix();
    const m = new THREE.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
    this.canvas.dataset.view = m.elements.map((v) => v.toFixed(6)).join(",");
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
    let moved = this.dirty;
    if (this.floorDirty || (this.ground.young(now) && now - this.floorAt >= YOUNG_FRAME_MS)) {
      this.drawFloor(now);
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
    if (this.light.renders !== this.lightRenders) {
      this.lightRenders = this.light.renders;
      this.mulTex.needsUpdate = this.scrTex.needsUpdate = true;
      moved = true;
    }
    if (this.fogPlanes.length) {
      this.fogTex.needsUpdate = true;
      moved = true;
    }
    if (!moved) return;
    this.dirty = false;
    this.place();
    this.renderer.render(this.scene, this.camera);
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
    this.canvas.removeEventListener("webglcontextlost", this.lose);
    this.light.release();
    this.ground.release();
    this.fog.stop();
    for (const o of [...this.scene.children]) this.drop(o);
    for (const t of [this.floorTex, this.artTex, this.mulTex, this.scrTex, this.fogTex, this.atlasTex]) t?.dispose();
    this.renderer.dispose();
    this.canvas.dataset.mode = "off";
  }
}
