// The 3D view's effects drawn (map-3d-vfx): the Pieces pool (arc.ts) handed to the GPU as instanced attributes, one
// mesh a kind of piece, each one draw call whatever its count and hidden when it has none. The buffers are the pool's
// own arrays (an InstancedInterleavedBuffer over each): a frame only marks the written range to be sent and sets the
// instance count, and allocates nothing.
//
// Cubes and specks are lit as everything in the scene is (the darkness canvas multiplied, the glow screened, read at
// the piece's place on the floor), so blood in a dark corner is dark; the tongues, the glows and the shots' trails
// add their light (additive, unlit). The tongues' picture is the flame atlas (flames.ts), read with nearest
// filtering: the mosaic's blocks.
import * as THREE from "three";
import { CUBE, FLOATS, GLOW, KINDS, MAX_VFX, SPECK, TONGUE, TRAIL, type Pieces } from "./arc";
import { ATLAS_FRAMES, flameAtlas } from "./flames";

/** The scene's light, for the lit pieces: its two canvases' textures and the node's size in cells. */
export interface VfxLight {
  mul: THREE.Texture;
  scr: THREE.Texture;
  cols: number;
  rows: number;
}

export const VFX_ORDER = 6; // drawn after the cards (3) and the fog (5), before the actor's marker (7)

const INSTANCE = `
attribute vec3 iPos; attribute vec3 iSize; attribute vec4 iCol; attribute vec2 iSpin;
varying vec4 vCol; varying vec2 vLit; varying vec2 vUv; varying float vShade;`;

// a cube: turned `iSpin.x` about an axis tilted `iSpin.y` round the vertical; its top lighter than its sides
const CUBE_VS = `${INSTANCE}
vec3 turn(vec3 p, vec3 k, float a) { return p * cos(a) + cross(k, p) * sin(a) + k * dot(k, p) * (1.0 - cos(a)); }
void main() {
  vec3 k = normalize(vec3(cos(iSpin.y), 0.7, sin(iSpin.y)));
  vec3 p = turn(position * iSize, k, iSpin.x);
  vec3 n = turn(normal, k, iSpin.x);
  vShade = 0.7 + 0.3 * max(0.0, n.y) + 0.1 * max(0.0, n.z);
  vCol = iCol; vLit = iPos.xz; vUv = uv;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(iPos + p, 1.0);
}`;

// a square turned to the camera (in view space)
const SPECK_VS = `${INSTANCE}
void main() {
  vec4 at = modelViewMatrix * vec4(iPos, 1.0);
  at.xy += position.xy * iSize.xy;
  vShade = 1.0; vCol = iCol; vLit = iPos.xz; vUv = uv;
  gl_Position = projectionMatrix * at;
}`;

// a tongue: a quad standing on its base, turned about the vertical to the camera, its top leaned `iSpin.y` toward
// `iSpin.x` on the floor; a glow (iSize.z < 0): a square lying on the floor
const FLAME_VS = `${INSTANCE}
varying float vHeat; varying float vGlow;
void main() {
  vec3 p;
  vGlow = iSize.z < 0.0 ? 1.0 : 0.0;
  if (vGlow > 0.5) p = iPos + vec3(position.x * iSize.x, 0.0, -position.y * iSize.x);
  else {
    vec3 right = vec3(viewMatrix[0][0], 0.0, viewMatrix[2][0]);
    right = length(right) > 1e-4 ? normalize(right) : vec3(1.0, 0.0, 0.0);
    float v = position.y + 0.5;
    vec3 lean = vec3(cos(iSpin.x), 0.0, sin(iSpin.x)) * sin(iSpin.y);
    p = iPos + right * position.x * iSize.x + (vec3(0.0, cos(iSpin.y), 0.0) + lean) * v * iSize.y;
  }
  vHeat = iSize.z; vCol = iCol; vShade = 1.0; vLit = iPos.xz; vUv = uv;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
}`;

// `fade` (map-3d-tactical-transition): every piece fades out as the camera comes down onto the tactical view
const LIT_FS = `
uniform sampler2D mul; uniform sampler2D scr; uniform vec2 cells; uniform float fade; uniform float dim;
varying vec4 vCol; varying vec2 vLit; varying vec2 vUv; varying float vShade;
void main() {
  vec2 at = vec2(vLit.x / cells.x, 1.0 - vLit.y / cells.y);
  vec4 m = texture2D(mul, at), s = texture2D(scr, at);
  vec3 lit = min(vec3(1.0), vCol.rgb * vShade * mix(vec3(1.0), m.rgb, m.a)); // as the page blends the light: multiply ...
  gl_FragColor = vec4((1.0 - (1.0 - lit) * (1.0 - s.rgb * s.a * 0.8)) * dim, vCol.a * fade); // ... then screen
}`;

const ADD_FS = `
uniform float fade;
varying vec4 vCol; varying vec2 vLit; varying vec2 vUv; varying float vShade;
void main() { gl_FragColor = vec4(vCol.rgb, vCol.a * fade); }`;

const FLAME_FS = `
uniform sampler2D atlas; uniform float fade;
varying vec4 vCol; varying vec2 vLit; varying vec2 vUv; varying float vShade; varying float vHeat; varying float vGlow;
void main() {
  if (vGlow > 0.5) { gl_FragColor = vec4(vCol.rgb, vCol.a * fade); return; }
  float frame = clamp(floor(vHeat * ${ATLAS_FRAMES.toFixed(1)}), 0.0, ${(ATLAS_FRAMES - 1).toFixed(1)});
  vec4 t = texture2D(atlas, vec2((frame + clamp(vUv.x, 0.001, 0.999)) / ${ATLAS_FRAMES.toFixed(1)}, vUv.y));
  if (t.a < 0.5) discard;
  gl_FragColor = vec4(t.rgb, vCol.a * fade);
}`;

/** One kind's mesh: its geometry's instanced attributes over the pool's array of that kind. */
interface Drawn {
  mesh: THREE.Mesh;
  geometry: THREE.InstancedBufferGeometry;
  buffer: THREE.InstancedInterleavedBuffer;
}

/** The four meshes of the effects (tongues and glows share one) and the light they are lit by. */
export class VfxMeshes {
  private drawn: (Drawn | null)[] = [];
  private lit: THREE.ShaderMaterial[] = [];
  private all: THREE.ShaderMaterial[] = [];
  private atlas: THREE.DataTexture;

  constructor(
    private scene: THREE.Object3D, // the level's group
    pieces: Pieces,
  ) {
    const { data, width, height } = flameAtlas();
    this.atlas = new THREE.DataTexture(data, width, height, THREE.RGBAFormat);
    this.atlas.magFilter = this.atlas.minFilter = THREE.NearestFilter;
    this.atlas.colorSpace = THREE.NoColorSpace;
    this.atlas.needsUpdate = true;
    const lit = (vs: string, opts: THREE.ShaderMaterialParameters = {}) => {
      const m = new THREE.ShaderMaterial({ vertexShader: vs, fragmentShader: LIT_FS, uniforms: { mul: { value: null }, scr: { value: null }, cells: { value: new THREE.Vector2(1, 1) }, fade: { value: 1 }, dim: { value: 1 } }, transparent: true, ...opts });
      this.lit.push(m);
      return m;
    };
    const added = (vs: string, fs: string, uniforms: Record<string, THREE.IUniform> = {}) =>
      new THREE.ShaderMaterial({ vertexShader: vs, fragmentShader: fs, uniforms: { ...uniforms, fade: { value: 1 } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });
    const flames = this.mesh(pieces, TONGUE, new THREE.PlaneGeometry(1, 1), added(FLAME_VS, FLAME_FS, { atlas: { value: this.atlas } }));
    this.drawn[TONGUE] = flames;
    this.drawn[GLOW] = null; // the glows are drawn by the tongues' mesh (written after them: see update())
    this.drawn[CUBE] = this.mesh(pieces, CUBE, new THREE.BoxGeometry(1, 1, 1), lit(CUBE_VS));
    this.drawn[SPECK] = this.mesh(pieces, SPECK, new THREE.PlaneGeometry(1, 1), lit(SPECK_VS, { depthWrite: false }));
    this.drawn[TRAIL] = this.mesh(pieces, TRAIL, new THREE.PlaneGeometry(1, 1), added(SPECK_VS, ADD_FS));
    for (const d of this.drawn) if (d) this.all.push(d.mesh.material as THREE.ShaderMaterial);
  }

  /** Every piece drawn at `f` of its opacity (the tactical transition fades them out), the lit ones at `dim` of their
   * light (a level below the one shown). */
  fade(f: number, dim = 1): void {
    for (const m of this.all) m.uniforms.fade.value = f;
    for (const m of this.lit) m.uniforms.dim.value = dim;
  }

  private mesh(pieces: Pieces, kind: number, shape: THREE.BufferGeometry, material: THREE.ShaderMaterial): Drawn {
    const geometry = new THREE.InstancedBufferGeometry();
    geometry.index = shape.index;
    for (const name of ["position", "normal", "uv"]) geometry.setAttribute(name, shape.getAttribute(name));
    // the tongues' buffer holds the glows after them (KINDS' order is TONGUE, GLOW): one draw for both
    const array = kind === TONGUE ? new Float32Array(MAX_VFX * FLOATS * 2) : pieces.data[kind];
    const buffer = new THREE.InstancedInterleavedBuffer(array, FLOATS);
    buffer.setUsage(THREE.DynamicDrawUsage);
    geometry.setAttribute("iPos", new THREE.InterleavedBufferAttribute(buffer, 3, 0));
    geometry.setAttribute("iSize", new THREE.InterleavedBufferAttribute(buffer, 3, 3));
    geometry.setAttribute("iCol", new THREE.InterleavedBufferAttribute(buffer, 4, 6));
    geometry.setAttribute("iSpin", new THREE.InterleavedBufferAttribute(buffer, 2, 10));
    geometry.instanceCount = 0;
    const mesh = new THREE.Mesh(geometry, material);
    mesh.frustumCulled = false;
    mesh.visible = false;
    mesh.renderOrder = VFX_ORDER;
    this.scene.add(mesh);
    return { mesh, geometry, buffer };
  }

  /** The pool's pieces sent and counted, each mesh hidden when it has none; the lit ones read `light`. */
  update(pieces: Pieces, light: VfxLight): void {
    for (const m of this.lit) {
      m.uniforms.mul.value = light.mul;
      m.uniforms.scr.value = light.scr;
      (m.uniforms.cells.value as THREE.Vector2).set(Math.max(1, light.cols), Math.max(1, light.rows));
    }
    for (let kind = 0; kind < KINDS; kind++) {
      const d = this.drawn[kind];
      if (!d) continue;
      let n = pieces.counts[kind];
      if (kind === TONGUE) {
        // the tongues, then the glows marked as such (a negative depth): one buffer, one draw
        const into = d.buffer.array as Float32Array;
        const tongues = pieces.counts[TONGUE] * FLOATS;
        into.set(pieces.data[TONGUE].subarray(0, tongues));
        const glows = pieces.counts[GLOW];
        into.set(pieces.data[GLOW].subarray(0, glows * FLOATS), tongues);
        for (let i = 0; i < glows; i++) into[tongues + i * FLOATS + 5] = -1;
        n += glows;
      }
      d.geometry.instanceCount = n;
      d.mesh.visible = n > 0;
      if (!n) continue;
      d.buffer.clearUpdateRanges();
      d.buffer.addUpdateRange(0, n * FLOATS);
      d.buffer.needsUpdate = true;
    }
  }

  /** Everything given back. */
  dispose(): void {
    for (const d of this.drawn) {
      if (!d) continue;
      this.scene.remove(d.mesh);
      d.geometry.dispose();
      (d.mesh.material as THREE.Material).dispose();
    }
    this.atlas.dispose();
  }
}
