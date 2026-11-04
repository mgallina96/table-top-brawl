<script lang="ts">
  // Text (Static, and a Selector's line): its spans wrapped at its width (or cut, with an ellipsis), aligned.
  import type { Line } from "../protocol";
  import { ui } from "../store.svelte";
  import { box as layoutBox, kindOf, rulesOf } from "../style";
  import Frame from "./Frame.svelte";
  import Text from "./Text.svelte";
  import { CLICKABLE, type KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const rules = $derived(rulesOf(n, { focus, within: ui.path.has(n.id) }));
  const b = $derived(layoutBox(rules, { ...parent, collapse }, ink, kindOf(n)));
  const cls = $derived(n.cls ?? "");
</script>

<Frame {b} id={n.id} kind="static" {cls} click={!!n.f || CLICKABLE.has(n.k)} tip={n.tip}
  measure={!!n.rs}>
  <Text
    lines={(n.text as Line[]) ?? []}
    ink={b.ink}
    look={b.text}
    wrap={b.wrap && !n.nw}
    ellipsis={b.ellipsis || !!n.el}
    align={b.textAlign}
  />
</Frame>
