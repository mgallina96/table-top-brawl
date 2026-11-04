<script lang="ts">
  // Rich text: a line per element, its spans in their own styles over the element's ink (text.ts).
  import type { TextStyle } from "../colour";
  import type { Line } from "../protocol";
  import type { Ink } from "../style";
  import { spanCss } from "../text";

  let {
    lines,
    ink,
    look = {},
    wrap = true,
    ellipsis = false,
    align = "left",
  }: { lines: Line[]; ink: Ink; look?: TextStyle; wrap?: boolean; ellipsis?: boolean; align?: string } = $props();
</script>

{#each lines as line, i (i)}<div class="ln" class:nw={!wrap} class:el={ellipsis} style:text-align={align === "left" ? undefined : align}>{#each line as [t, st], j (j)}<span style={spanCss(st, ink, look)}>{t}</span>{/each}</div>{/each}
