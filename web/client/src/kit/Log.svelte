<script lang="ts">
  // A log (RichLog): its lines (wrapped at its width, never narrower than its min_width), scrolled to its end when
  // new lines come as its `follow` says (every time, only when it was at the bottom, never); a selectable one's
  // text selected and copied by the browser.
  import type { Line } from "../protocol";
  import { ui } from "../store.svelte";
  import { box as layoutBox, cells, rulesOf } from "../style";
  import Frame from "./Frame.svelte";
  import Text from "./Text.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const b = $derived(layoutBox(rulesOf(n, { focus, within: focus }), { ...parent, collapse }, ink, "log"));
  const lines = $derived((n.lines as Line[]) ?? []);

  let inner: HTMLElement | undefined = $state();
  let first = true;
  let atBottom = true;
  $effect.pre(() => {
    void lines;
    if (inner) atBottom = inner.scrollTop + inner.clientHeight >= inner.scrollHeight - 2;
  });
  $effect(() => {
    void lines;
    if (!inner) return;
    const follow = (n.follow as string) ?? "end";
    if (first || follow === "end" || (follow === "bottom" && atBottom)) inner.scrollTop = inner.scrollHeight;
    first = false;
  });
</script>

<Frame {b} id={n.id} kind="log" cls="{n.cls ?? ''}{n.selectable ? ' -selectable' : ''}" click measure tip={n.tip} bind:inner>
  <div class="logc" style="min-width:{cells((n.mw as number) ?? 0)}">
    <Text {lines} ink={b.ink} look={b.text} wrap={!!n.wrap} />
  </div>
</Frame>
