<script lang="ts">
  // A log (RichLog): its lines (wrapped at its width, never narrower than its min_width), scrolled to its end when
  // new lines come as its `follow` says (every time, only when it was at the bottom, never); a selectable one's
  // text selected and copied by the browser. At its end it stays there as its pane changes size.
  import { untrack } from "svelte";
  import type { Line } from "../protocol";
  import { around, ui } from "../store.svelte";
  import { box as layoutBox, cells, rulesOf } from "../style";
  import Frame from "./Frame.svelte";
  import Text from "./Text.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const b = $derived(layoutBox(rulesOf(n, { focus, within: focus }), { ...parent, collapse }, ink, "log"));
  // the fight's log on the whole screen is read there: a new line doesn't move it
  const reading = $derived(ui.fight?.state.full === true && n.id === "log" && !!around(box, "Panes"));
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
    const follow = untrack(() => reading) ? "bottom" : ((n.follow as string) ?? "end");
    if (first || follow === "end" || (follow === "bottom" && atBottom)) inner.scrollTop = inner.scrollHeight;
    first = false;
  });
  let was = false;
  $effect(() => {
    if (was && !reading && inner) inner.scrollTop = inner.scrollHeight; // back in its pane: at the newest line
    was = reading;
  });
  $effect(() => {
    const el = inner;
    if (!el) return;
    let at = true; // at its end before the size changed (a scroll of the reader's says otherwise)
    const scrolled = () => (at = el.scrollTop + el.clientHeight >= el.scrollHeight - 2);
    const ro = new ResizeObserver(() => {
      if (at) el.scrollTop = el.scrollHeight;
    });
    scrolled();
    el.addEventListener("scroll", scrolled);
    ro.observe(el);
    return () => {
      el.removeEventListener("scroll", scrolled);
      ro.disconnect();
    };
  });
</script>

<Frame {b} id={n.id} kind="log" cls="{n.cls ?? ''}{n.selectable ? ' -selectable' : ''}" click measure tip={n.tip} bind:inner>
  <div class="logc" style="min-width:{cells((n.mw as number) ?? 0)}">
    <Text {lines} ink={b.ink} look={b.text} wrap={!!n.wrap} />
  </div>
</Frame>
