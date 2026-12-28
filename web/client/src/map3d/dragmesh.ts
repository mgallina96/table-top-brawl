// A dragged body in the scene (map-3d-drag): its picture (dragpicture.ts) bent over a net of points that lie where its parts
// are, so it goes over what it lies on and behind what stands before it; its border in the side overlay; its shadow on
// what is under it. It lives in a group of its own, at its level's height, and not in the fighter's: a dead one stays on
// their cell for everything else. scene.ts makes it, lights it and folds it as it does the cards.
import * as THREE from "three";
import type { Picture } from "./bodies";
import { DragPicture, CELLS, inSpace } from "./dragpicture";
import type { Thing } from "./hand";
import { make } from "./level";
import { CELL } from "./ragdoll";

const [ABOVE, EACH, RANKS] = [1.6, 0.25, 20]; // this far toward the camera from its middle (its units), and so much more by who was taken later
const BORDER_BACK = 0.004; // its border: this far behind it (cells)
const SHADOW = { alpha: 0.45, from: 4, full: 0.4, wide: [0.42, 0.06], deep: [0.26, 0.04], y: 0.012 }; // as dark as this once so high (cells); its radii, and what each cell higher adds
const WHOLE = 80; // what a whole body weighs (drag.ts): a piece's shadow is as much smaller

/** What the scene makes a dragged body's meshes of. */
export interface Making {
  texture: (canvas: HTMLCanvasElement) => THREE.Texture;
  picture: (map: THREE.Texture) => THREE.ShaderMaterial;
  border: (map: THREE.Texture) => THREE.ShaderMaterial;
}

/** One dragged body, or a piece, drawn. */
export class DragMesh {
  readonly group = new THREE.Group();
  readonly mesh: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>;
  readonly border: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial> | null;
  readonly shadow: THREE.Mesh<THREE.CircleGeometry, THREE.MeshBasicMaterial>;
  readonly picture: DragPicture;
  shade = 0; // how dark its shadow is, before the fold and the level's veil
  private rank = -1; // as last painted
  private moving = true;

  constructor(
    readonly thing: Thing,
    of: Picture,
    { texture, picture, border }: Making,
  ) {
    const p = (this.picture = new DragPicture(of, make));
    const n = p.cut.w / CELLS;
    const net = new THREE.PlaneGeometry(1, 1, n, n);
    net.deleteAttribute("normal");
    const count = (n + 1) ** 2;
    const put = (name: string, value: number, size: number) => net.setAttribute(name, new THREE.Float32BufferAttribute(new Float32Array(count * size).fill(value), size));
    put("lit", 0, 2);
    put("shade", 1, 1);
    put("own", 0, 1);
    this.mesh = new THREE.Mesh(net, picture(texture(p.canvas)));
    this.border = p.border ? new THREE.Mesh(net, border(texture(p.border))) : null;
    for (const m of [this.mesh, this.border]) {
      if (!m) continue;
      m.renderOrder = 3; // with the cards, far to near
      m.frustumCulled = false;
      this.group.add(m);
    }
    this.shadow = new THREE.Mesh(new THREE.CircleGeometry(1, 32).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: "#000000", transparent: true, opacity: 0, depthWrite: false }));
    this.shadow.renderOrder = 1;
    this.group.add(this.shadow);
  }

  /** Drawn as it is now, if it moved since, or others were taken after it (`rank`: how many before). */
  paint(rank: number): void {
    const { rag, unit } = this.thing;
    if (!this.moving && rank === this.rank && !rag.awake) return;
    [this.moving, this.rank] = [rag.awake, rank];
    const { cut } = this.picture;
    const seen = this.picture.paint(rag);
    for (const m of [this.mesh, this.border]) if (m) (m.material.uniforms.map.value as THREE.Texture).needsUpdate = true;
    const [mx, my, mz] = rag.middle();
    // the mesh is at the body's middle: what is see-through is drawn far to near by that
    this.mesh.position.set(mx * unit, my * unit, mz * unit);
    this.border?.position.set(mx * unit, my * unit - BORDER_BACK, mz * unit - BORDER_BACK);
    const at = this.mesh.geometry.getAttribute("position") as THREE.BufferAttribute;
    const n = cut.w / CELLS;
    const above = ABOVE + Math.min(RANKS, rank) * EACH;
    for (let j = 0; j <= n; j++)
      for (let i = 0; i <= n; i++) {
        const q = j * (n + 1) + i;
        const [x, y, z] = inSpace(cut, i * CELLS, j * CELLS, seen.near[q] + above);
        at.setXYZ(q, (x - mx) * unit, (y - my) * unit, (z - mz) * unit);
      }
    at.needsUpdate = true;
    this.mesh.geometry.computeBoundingSphere();
    this.mesh.geometry.computeBoundingBox();
    // the light is the one on the floor where it lies
    const lit = this.mesh.geometry.getAttribute("lit") as THREE.BufferAttribute;
    for (let i = 0; i < lit.count; i++) lit.setXY(i, mx * unit, mz * unit);
    lit.needsUpdate = true;
    const under = rag.under([mx, my, mz]);
    const high = Math.max(0, (my - under - SHADOW.from) * unit);
    const size = unit * CELL * Math.cbrt(rag.mass / WHOLE);
    const [{ wide, deep }, big] = [SHADOW, high / (unit * CELL)];
    this.shadow.position.set(mx * unit, under * unit + SHADOW.y, mz * unit);
    this.shadow.scale.set((wide[0] + big * wide[1]) * size, 1, (deep[0] + big * deep[1]) * size);
    this.shade = SHADOW.alpha * Math.min(1, high / SHADOW.full);
  }
}
