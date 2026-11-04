<script lang="ts">
  // The header: the icon, the title and sub-title centred (the sub-title dimmed), the clock's room on the right.
  import { box as layoutBox, rulesOf } from "../style";
  import { spanCss } from "../text";
  import Frame from "./Frame.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink }: KitProps = $props();

  const n = $derived(box.n);
  const b = $derived(layoutBox(rulesOf(n, { focus: false, within: false }), parent, ink, "header"));
</script>

<Frame {b} id={n.id} kind="header">
  <div class="hd">
    <span class="hicon">⭘</span>
    <span class="htitle"
      ><span>{n.title}</span>{#if n.sub}<span style={spanCss({ d: 1 }, b.ink)}>{` — ${n.sub}`}</span>{/if}</span
    >
  </div>
</Frame>
