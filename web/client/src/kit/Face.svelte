<script lang="ts">
  // A fighter's face on their card (fighter-faces), with their wounds: a canvas of its own pixels, shown one to one and
  // painted again only when what it depends on changes (faceKey()). When a turn hurts them it flinches for a moment
  // (Flinch). A click and the tooltip are the card's.
  import { untrack } from "svelte";
  import { drawFace, faceKey, FACE_SIDE, Flinch, type Face, type Look } from "../faces";
  import type { FighterCard } from "../protocol";

  let { face, card }: { face: Face; card: FighterCard } = $props();

  let canvas: HTMLCanvasElement | undefined = $state();
  // one killed has their own look till the blow lands (the host holds it back): till then they aren't grey
  const dead = $derived(card.state === "dead" && (card.look === "limp" || card.look === "shock"));
  const flinch = new Flinch(untrack(() => card.flinch));
  let look: Look | "" = $state(untrack(() => card.look ?? ""));
  $effect(() => {
    const [now, rest] = [card.flinch, card.look ?? ""];
    let timer: ReturnType<typeof setTimeout> | undefined;
    const show = () => {
      const shown = flinch.shown(now, rest, performance.now());
      look = shown.look;
      if (shown.left) timer = setTimeout(show, shown.left);
    };
    show();
    return () => clearTimeout(timer);
  });
  const key = $derived(faceKey(card.face ?? "", card.id, card.wounds, card.blood, dead, look));
  let drawn = ""; // the key painted, and the face it was of
  let of: Face | undefined;
  $effect(() => {
    if (!canvas || (key === drawn && face === of)) return;
    drawFace(canvas, key, face, card.id, card.wounds, card.blood, dead, look);
    [drawn, of] = [key, face];
  });
</script>

<canvas class="fface" width={FACE_SIDE} height={FACE_SIDE} data-face={key} bind:this={canvas}></canvas>
