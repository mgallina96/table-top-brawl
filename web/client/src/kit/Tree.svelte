<script lang="ts">
  // A tree: each shown line's guides, its open / closed arrow (a click opens or closes it) and its label (a click
  // moves the cursor there and selects it), the cursor's label in the block cursor's look; the cursor kept in view.
  import { hex, inkOn, over, parse } from "../colour";
  import type { Line } from "../protocol";
  import { reveal } from "../reveal";
  import { ui } from "../store.svelte";
  import { box as layoutBox, rulesOf } from "../style";
  import { spanCss, treeLines } from "../text";
  import Frame from "./Frame.svelte";
  import Text from "./Text.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0, pane }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const b = $derived(layoutBox(rulesOf(n, { focus, within: focus, pane }), { ...parent, collapse }, ink, "tree"));
  const lines = $derived(treeLines((n.nodes as never[]) ?? [], (n.cursor as string) ?? null));
  const guide = $derived(inkOn(b.ink.bg, over(b.ink.bg, parse(focus ? "$surface-lighten-3" : "$surface-lighten-2")!)));
  const chosen = $derived(focus ? inkOn(b.ink.bg, over(b.ink.bg, parse("$block-cursor-background")!)) : guide);
  const cursorInk = $derived.by(() => {
    const bg = over(b.ink.bg, parse(focus ? "$block-cursor-background" : "$block-cursor-blurred-background")!);
    return { fg: focus ? over(bg, parse("$block-cursor-foreground")!) : over(bg, b.ink.fg), bg };
  });
  const strip = (label: Line[]): Line[] => label.map((line) => line.map(([t, st]) => [t, { ...st, fg: undefined, bg: undefined }]));

  let inner: HTMLElement | undefined = $state();
  $effect(() => {
    const cursor = n.cursor as string | null;
    void ui.generation;
    if (!cursor || !inner) return;
    const el = inner.querySelector<HTMLElement>(`[data-line="${CSS.escape(cursor)}"]`);
    if (el) reveal(inner, el);
  });
</script>

<Frame
  {b}
  id={n.id}
  kind="tree"
  cls={n.cls ?? ""}
  title={(pane?.title as string) ?? ""}
  sub={(pane?.sub as string) ?? ""}
  click
  measure
  tip={n.tip}
  bind:inner
>
  {#each lines as line (line.id)}
    <div class="tl" data-opt={line.id} data-line={line.id}>
      {#each line.guides as [g, sel], i (i)}<span style="color:{sel ? chosen : guide}">{g}</span>{/each}{#if line.icon}<span
          data-opt=">{line.id}">{line.icon}</span
        >{/if}{#if line.id === n.cursor}<span class="tlab" style="background-color:{hex(cursorInk.bg)};color:{inkOn(cursorInk.bg, cursorInk.fg)}{focus ? ';font-weight:700' : ''}"
          ><Text lines={strip(line.label)} ink={cursorInk} wrap={false} /></span
        >{:else}<span class="tlab"><Text lines={line.label} ink={b.ink} wrap={false} /></span>{/if}
    </div>
  {/each}
</Frame>
