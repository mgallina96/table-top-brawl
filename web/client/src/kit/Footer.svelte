<script lang="ts">
  // The footer: each key in bold in the key colour then what it does (a click runs its binding), the command
  // palette's key on the right.
  import { hex, inkOn, over, parse } from "../colour";
  import { box as layoutBox, rulesOf } from "../style";
  import Frame from "./Frame.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink }: KitProps = $props();

  const n = $derived(box.n);
  const b = $derived(layoutBox(rulesOf(n, { focus: false, within: false }), parent, ink, "footer"));
  const keyColour = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse("$footer-key-foreground")!)));
  const descColour = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse("$footer-description-foreground")!)));
  const barColour = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse("$foreground 20%")!)));
  const keys = $derived((n.keys as [string, string, string][]) ?? []);
</script>

<Frame {b} id={n.id} kind="footer">
  <div class="fkeys">
    {#each keys as [shown, desc, key] (key)}<span class="fkey" data-key={key}
        ><span style="color:{keyColour};font-weight:700">{` ${shown} `}</span><span style="color:{descColour}">{`${desc} `}</span></span
      >{/each}
  </div>
  {#if n.palette}<span class="fpal fkey" data-key="ctrl+p"
      ><span style="color:{barColour}">▏</span><span style="color:{keyColour};font-weight:700">^p</span><span
        style="color:{descColour}">{" palette "}</span></span
    >{/if}
</Frame>
