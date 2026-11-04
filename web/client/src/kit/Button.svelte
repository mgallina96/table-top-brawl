<script lang="ts">
  // A button: its label padded a cell each side, in its variant's look (the hovered look while the mouse is over
  // it, Textual's :hover), reversed and tinted while focused.
  import { ui } from "../store.svelte";
  import { box as layoutBox, BUTTON_VARIANTS, rulesOf } from "../style";
  import { spanCss } from "../text";
  import Frame from "./Frame.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  let hover = $state(false);
  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const rules = $derived.by(() => {
    const r = rulesOf(n, { focus, within: focus });
    if (!hover) return r;
    const variant = (n.variant as string) ?? "default";
    const v = BUTTON_VARIANTS[variant];
    const hovered = v
      ? { background: `$${variant}-${v[2]}`, "border-top": `tall $${variant}` }
      : { "border-top": "tall $surface", background: "$surface-darken-1" };
    return { ...r, ...hovered, ...(n.compact ? { "border-top": "none" } : {}), ...(n.style ?? {}) };
  });
  const b = $derived(layoutBox(rules, { ...parent, collapse }, ink, "button"));
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="hov" onmouseenter={() => (hover = true)} onmouseleave={() => (hover = false)} style="display:contents">
  <Frame {b} id={n.id} kind="button" tag="button" cls="-{n.variant ?? 'default'}" click tip={n.tip}>
    <div class="lbl" style:text-align={b.textAlign}><span style={spanCss({}, b.ink, b.text)}>{` ${n.label} `}</span></div>
  </Frame>
</div>
