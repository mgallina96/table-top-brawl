<script lang="ts">
  // An option or selection list: its options' lines (a selection list's ticked boxes before them), the highlighted
  // one in the block cursor's look (focused) or the blurred one, a disabled one muted, the hovered one by CSS; the
  // highlight kept in view when it moves (the wheel scrolls without moving it).
  import { hex, inkOn, over, parse, textStyle } from "../colour";
  import type { OptionData } from "../protocol";
  import { reveal } from "../reveal";
  import { ui } from "../store.svelte";
  import { box as layoutBox, kindOf, rulesOf } from "../style";
  import Frame from "./Frame.svelte";
  import Text from "./Text.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0, pane }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const kind = $derived(kindOf(n));
  const rules = $derived(rulesOf(n, { focus, within: focus, pane }));
  const b = $derived(layoutBox(rules, { ...parent, collapse }, ink, kind));
  const options = $derived((n.options as OptionData[]) ?? []);
  const selection = $derived(n.k === "SelectionList");
  const ticked = $derived(new Set((n.sel as string[]) ?? []));
  const lit = $derived.by(() => {
    if (focus) {
      const bg = over(b.ink.bg, parse("$block-cursor-background")!);
      const fg = over(bg, parse("$block-cursor-foreground")!);
      return { ink: { fg, bg }, look: textStyle("$block-cursor-text-style") ?? {} };
    }
    const bg = over(b.ink.bg, parse("$block-cursor-blurred-background")!);
    return { ink: { fg: over(bg, parse("$foreground")!), bg }, look: {} };
  });
  const muted = $derived({ fg: over(b.ink.bg, parse("$text-disabled")!), bg: b.ink.bg });

  let inner: HTMLElement | undefined = $state();
  $effect(() => {
    const hl = n.hl as number | null;
    void ui.generation;
    if (hl === null || hl === undefined || !inner) return;
    const el = inner.querySelector<HTMLElement>(`[data-opt="${hl}"]`);
    if (el) reveal(inner, el);
  });
</script>

<Frame
  {b}
  id={n.id}
  {kind}
  cls={n.cls ?? ""}
  title={(pane?.title as string) ?? ""}
  sub={(pane?.sub as string) ?? ""}
  click
  measure
  tip={n.tip}
  bind:inner
>
  {#each options as [oid, label, disabled, tip, flags], i (oid)}
    {@const on = i === n.hl}
    {@const oink = on ? lit.ink : disabled ? muted : b.ink}
    <div
      class="opt"
      class:-hl={on}
      class:-off={!!disabled}
      data-opt={i}
      data-tip={tip ?? undefined}
      style={on ? `background-color:${hex(lit.ink.bg)};color:${inkOn(lit.ink.bg, lit.ink.fg)}` : disabled ? `color:${inkOn(muted.bg, muted.fg)}` : ""}
    >
      {#if selection}<span class="tick" style={ticked.has(oid) ? "font-weight:700" : "font-weight:400"}
          >{ticked.has(oid) ? "[x]" : "[ ]"}&nbsp;</span
        >{/if}
      <div class="optl">
        <Text
          lines={label}
          ink={oink}
          look={on ? lit.look : {}}
          wrap={b.wrap && !flags.nw}
          ellipsis={b.ellipsis || !!flags.el}
        />
      </div>
    </div>
  {/each}
</Frame>
