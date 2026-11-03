<script lang="ts">
  // One region, placed in cells: its lines as spans in the bundled font, a line's backgrounds one hard-stop gradient
  // (lineBackground(), so no seam shows between two spans). An `exact` region puts every glyph on its own cell, with
  // no ligature, contextual alternate or kerning joining two cells (the roster's bars, a map's frame).
  import type { Region } from "./protocol";
  import { cells, css, lineBackground } from "./text";

  let { region }: { region: Region } = $props();
</script>

<div
  class="region"
  class:exact={region.exact}
  data-region={region.id}
  style="left:{region.box[0]}ch;top:calc({region.box[1]} * var(--line));width:{region.box[2]}ch;height:calc({region
    .box[3]} * var(--line))"
>
  {#each region.lines as line, i (i)}
    {#if region.exact}
      <div class="line" style={lineBackground(line)}>{#each cells(line) as c (c.x)}<span
            class="cell"
            style="left:{c.x}ch;{css(c.style, false)}">{c.ch}</span
          >{/each}</div>
    {:else}
      <div class="line" style={lineBackground(line)}>{#each line as [text, style], j (j)}<span
            style={css(style, false)}>{text}</span
          >{/each}</div>
    {/if}
  {/each}
</div>
