<script lang="ts">
  // A choice: its current value (the prompt muted while blank) with `▼`, and, open, its overlay list under it (the
  // prompt first, dim; the highlight the presenter holds), drawn over the screen as Textual's overlay is.
  import { hex, inkOn, over, parse } from "../colour";
  import { ui } from "../store.svelte";
  import { box as layoutBox, COMPACT_CURRENT, inkOf, PARTS, rulesOf, TINT, type Rules } from "../style";
  import { spanCss } from "../text";
  import Frame from "./Frame.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0 }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const open = $derived(!!n.open);
  const parts = $derived(n.parts ?? {});
  const b = $derived(layoutBox(rulesOf(n, { focus, within: focus }), { ...parent, collapse }, ink, "select"));
  const curRules = $derived.by(() => {
    let r: Rules = { ...PARTS.selcur, ...(n.compact ? COMPACT_CURRENT : {}), ...(parts.current ?? {}) };
    if (focus && !open) r = { ...r, border: n.compact ? "none" : "tall $border", "background-tint": TINT };
    return r;
  });
  const cur = $derived(layoutBox(curRules, { layout: "vertical", cross: "flex-start" }, b.ink));
  const hasValue = $derived((n.value as string) !== "");
  const labelInk = $derived(
    inkOf({ ...PARTS.sellabel, ...(parts.label ?? {}), ...(hasValue ? { color: "$foreground", ...(parts["label-value"] ?? {}) } : {}) }, cur.ink).ink,
  );
  const arrowInk = $derived(inkOf({ ...PARTS.selarrow, ...(parts.arrow ?? {}) }, cur.ink).ink);
  const overlayRules = $derived({
    ...PARTS.overlay,
    ...(n.compact ? { border: "none", padding: "0" } : {}),
    ...(parts.overlay ?? {}),
    ...(open ? { "background-tint": TINT, border: n.compact ? "none" : "tall $border" } : {}),
  });
  const overlay = $derived(layoutBox(overlayRules, { layout: "vertical", cross: "flex-start" }, b.ink, "options"));
  const items = $derived([
    ...(n.blank ? [["", n.prompt as string, true]] : []),
    ...((n.options as [string, string][]) ?? []).map(([label, value]) => [value, label, false]),
  ] as [string, string, boolean][]);
  const lit = $derived.by(() => {
    const bg = over(overlay.ink.bg, parse("$block-cursor-background")!);
    return { fg: over(bg, parse("$block-cursor-foreground")!), bg };
  });

  let current: HTMLElement | undefined = $state();
  let place = $state("");
  $effect(() => {
    if (!open || !current) return;
    const r = current.getBoundingClientRect();
    place = `left:${r.left}px;top:${r.bottom}px;width:${r.width}px`;
  });
</script>

<Frame {b} id={n.id} kind="select" cls={n.cls ?? ""} tip={n.tip}>
  <Frame b={cur} id={n.id} kind="selcur" part click bind:el={current} innerExtra=";flex-direction:row">
    <span class="sellabel ln nw el" style="color:{inkOn(labelInk.bg, labelInk.fg)}">{n.label}</span><span class="selarrow" style="color:{inkOn(arrowInk.bg, arrowInk.fg)}"
      >{open ? "▲" : "▼"}</span
    >
  </Frame>
  {#if open}
    <Frame b={overlay} id={n.id} kind="selover" part click extra=";position:fixed;z-index:20;{place}">
      {#each items as [value, label, prompt], i (value + ":" + i)}
        {@const on = i === n.hl}
        <div class="opt" class:-hl={on} data-opt={value} style={on ? `background-color:${hex(lit.bg)};color:${inkOn(lit.bg, lit.fg)};font-weight:700` : ""}>
          <span style={prompt && !on ? spanCss({ d: 1 }, overlay.ink) : ""}>{label}</span>
        </div>
      {/each}
    </Frame>
  {/if}
</Frame>
