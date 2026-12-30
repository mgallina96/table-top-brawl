// The shoes that came off, in the scene (torn-clothes): each the picture it was on its foot, marks included, flat on what is
// under it at its level's height. shoes.ts moves them; scene.ts says which lie there, and lights them as the cards. No click
// and no hand takes one: a click on it is on the floor's cell.
import * as THREE from "three";
import { make, ONES, Quads, UNIT } from "./level";
import type { Room } from "./drag";
import { FEET, SHOE_STEP, type Loose } from "./shoes";
import type { Clothes } from "./tears";

const RIM = 2; // the black rim, in the parts' pixels
const OVER = 0.03; // so far over what it lies on (cells): above the blood on the floor, under a card
const LATE = 0.034; // the most of a frame's time that is stepped (s)

/** What a loose shoe's mesh is made of. */
export interface Making {
  texture: (canvas: HTMLCanvasElement) => THREE.Texture;
  material: (map: THREE.Texture) => THREE.ShaderMaterial;
}

/** One loose shoe. */
export class LooseShoe {
  readonly mesh: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>;
  private owed = 0;
  private was: number | null = null;

  /** `id`: the fighter's key and the foot's ("key/left"); `px`: the cells to one of the parts' pixels; `own`: a hit's, which
   * the scene steps (one of the hand's is stepped with its body). */
  constructor(
    readonly id: string,
    readonly z: number,
    readonly shoe: Loose,
    readonly room: Room,
    readonly own: boolean,
    clothes: Clothes,
    px: number,
    { texture, material }: Making,
  ) {
    const { w, h, px: ink } = clothes.shoe(FEET.findIndex((side) => id.endsWith(`/${side}`)))!;
    const canvas = make(w + 2 * RIM, h + 2 * RIM);
    const g = canvas.getContext("2d")!;
    const each = (fn: (x: number, y: number, v: number) => void) => ink.forEach((v, i) => v >= 0 && fn(i % w, Math.floor(i / w), v));
    g.fillStyle = "#000";
    each((x, y) => g.fillRect(x, y, 1 + 2 * RIM, 1 + 2 * RIM));
    each((x, y, v) => {
      g.fillStyle = `#${clothes.inks[v].toString(16).padStart(6, "0")}`;
      g.fillRect(x + RIM, y + RIM, 1, 1);
    });
    const [x, y] = [(canvas.width * px) / 2, (canvas.height * px) / 2];
    const q = new Quads();
    q.add([[-x, 0, y], [x, 0, y], [x, 0, -y], [-x, 0, -y]], UNIT, Array(4).fill([shoe.at[0], shoe.at[2]]), ONES);
    this.mesh = new THREE.Mesh(q.build(), material(texture(canvas)));
    this.mesh.renderOrder = 2; // under the cards
  }

  /** Its flight up to a display frame at `now` (ms); whether it still moves. */
  step(now: number): boolean {
    if (this.shoe.still) return false;
    if (!this.own) return true;
    this.owed = Math.min(LATE, this.owed + Math.max(0, now - (this.was ?? now)) / 1000);
    this.was = now;
    for (; this.owed >= SHOE_STEP; this.owed -= SHOE_STEP) this.shoe.step(this.room, SHOE_STEP);
    return true;
  }

  /** Put where it is, `high` cells its level's floor is at; the light is the one of the floor there. */
  place(high: number): void {
    const { at, turn } = this.shoe;
    this.mesh.position.set(at[0], high + at[1] + OVER, at[2]);
    this.mesh.rotation.y = turn;
    const lit = this.mesh.geometry.getAttribute("lit") as THREE.BufferAttribute;
    if (lit.getX(0) === Math.fround(at[0]) && lit.getY(0) === Math.fround(at[2])) return;
    for (let i = 0; i < lit.count; i++) lit.setXY(i, at[0], at[2]);
    lit.needsUpdate = true;
  }

  /** The `shoes` test hook's word on it. */
  get hook(): string {
    return `${this.id}@${this.z}:${this.shoe.at.map((v) => v.toFixed(3)).join(",")},${this.shoe.still ? "rest" : "flying"}`;
  }
}
