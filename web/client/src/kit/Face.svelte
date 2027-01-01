<script lang="ts">
  // A fighter's face on their card (fighter-faces), with their wounds: a canvas of its own pixels, shown one to one and
  // painted again only when what it depends on changes (faceKey()). A click and the tooltip are the card's.
  import { drawFace, faceKey, FACE_SIDE, type Face } from "../faces";
  import type { FighterCard } from "../protocol";

  let { face, card }: { face: Face; card: FighterCard } = $props();

  let canvas: HTMLCanvasElement | undefined = $state();
  const dead = $derived(card.state === "dead");
  const key = $derived(faceKey(card.face ?? "", card.id, card.wounds, card.blood, dead));
  let drawn = ""; // the key painted, and the face it was of
  let of: Face | undefined;
  $effect(() => {
    if (!canvas || (key === drawn && face === of)) return;
    drawFace(canvas, key, face, card.id, card.wounds, card.blood, dead);
    [drawn, of] = [key, face];
  });
</script>

<canvas class="fface" width={FACE_SIDE} height={FACE_SIDE} data-face={key} bind:this={canvas}></canvas>
