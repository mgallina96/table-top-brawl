<script lang="ts">
  // One pane, placed in cells: every line of it (border, padding, content) as spans in the bundled font. A line's
  // backgrounds are one hard-stop gradient on the line (lineBackground()), so no seam shows between two spans.
  import type { Pane } from "./protocol";
  import { css, lineBackground, paneLines } from "./text";

  let { name, pane }: { name: string; pane: Pane } = $props();
  const lines = $derived(paneLines(pane));
</script>

<div
  class="pane"
  data-pane={name}
  style="left:{pane.box[0]}ch;top:calc({pane.box[1]} * var(--line));width:{pane.box[2]}ch;height:calc({pane.box[3]} * var(--line))"
>
  {#each lines as line, i (i)}
    <div class="line" style={lineBackground(line)}>{#each line as [text, style], j (j)}<span style={css(style, false)}
          >{text}</span
        >{/each}</div>
  {/each}
</div>
