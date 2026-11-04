<script lang="ts">
  // A section: its title (`▶` closed, `▼` open; the block cursor's look while focused; a click opens or closes it)
  // and, open, its contents.
  import { hex, over, parse, textStyle } from "../colour";
  import { ui } from "../store.svelte";
  import { box as layoutBox, childParent, collapses, DEFAULTS, inkOf, kindOf, PARTS, rulesOf } from "../style";
  import { spanCss } from "../text";
  import Frame from "./Frame.svelte";
  import Node from "./Node.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const within = $derived(ui.path.has(n.id));
  const b = $derived(layoutBox(rulesOf(n, { focus, within }), { ...parent, collapse }, ink, "collapsible"));
  const titleRules = $derived(
    focus
      ? { ...PARTS.ctitle, "text-style": "$block-cursor-text-style", background: "$block-cursor-background", color: "$block-cursor-foreground" }
      : { ...PARTS.ctitle, "text-style": "$block-cursor-blurred-text-style", color: "$block-cursor-blurred-foreground" },
  );
  const title = $derived(layoutBox(titleRules, { layout: "vertical", cross: "flex-start" }, b.ink));
  const contentRules = $derived({ ...PARTS.contents, ...(n.parts?.contents ?? {}) });
  const contents = $derived(layoutBox(contentRules, { layout: "vertical", cross: "flex-start" }, b.ink));
  const kp = $derived(childParent(contentRules));
  const margins = $derived(collapses(box.kids.map((c) => ({ ...DEFAULTS[kindOf(c.n)], ...(c.n.style ?? {}) })), kp.layout));
</script>

<Frame {b} id={n.id} kind="collapsible" cls={n.cls ?? ""} tip={n.tip}>
  <div class="k ctitle" data-click={n.id} style="{title.outer}{title.bg ? `;background-color:${title.bg}` : ''}">
    <div class="in" style={title.inner}>
      <div class="ln nw"><span style={spanCss({}, title.ink, title.text)}>{n.collapsed ? "▶" : "▼"} {n.title}</span></div>
    </div>
  </div>
  {#if !n.collapsed}
    <div class="k contents" style={contents.outer}>
      <div class="in" style={contents.inner}>
        {#each box.kids as c, i (c.n.id)}<Node box={c} parent={kp} ink={contents.ink} collapse={margins[i]} />{/each}
      </div>
    </div>
  {/if}
</Frame>
