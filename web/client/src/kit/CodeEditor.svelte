<script lang="ts">
  // A code editor: CodeMirror in the component's box (code.ts), its text and version the server's, its focus the
  // server's; a soft-wrapped one wraps at the box's width less a cell.
  import { untrack } from "svelte";
  import { CodeRegion } from "../code";
  import { hex, inkOn, over, parse } from "../colour";
  import { send } from "../net";
  import { cellsOf } from "../sizes";
  import { ui } from "../store.svelte";
  import { box as layoutBox, rulesOf } from "../style";
  import { keySent } from "../timing";
  import Frame from "./Frame.svelte";
  import type { KitProps } from "./props";

  let { box, parent, ink, collapse = 0, pane }: KitProps = $props();

  const n = $derived(box.n);
  const focus = $derived(ui.focus === n.id);
  const b = $derived(layoutBox(rulesOf(n, { focus, within: focus, pane }), { ...parent, collapse }, ink, "code"));
  let inner: HTMLElement | undefined = $state();
  let host: HTMLElement | undefined = $state();
  let columns = $state(0);
  let editor: CodeRegion | null = null;

  const data = $derived({
    id: n.id,
    text: (n.text as string) ?? "",
    version: (n.v as number) ?? 0,
    focus: (focus ? 1 : 0) as 0 | 1,
    keep: (n.keep as string[]) ?? ["escape"],
    fg: inkOn(b.ink.bg, b.ink.fg),
    bg: hex(b.ink.bg),
    line: hex(over(b.ink.bg, parse("$boost")!)),
    ...(n.wrap ? { wrap: Math.max(1, columns - 1) } : {}),
  });

  $effect(() => {
    if (!inner) return;
    const ro = new ResizeObserver(() => {
      if (inner) columns = cellsOf(inner)[0];
    });
    ro.observe(inner);
    return () => ro.disconnect();
  });

  $effect(() => {
    if (!host) return;
    const ed = new CodeRegion(host, untrack(() => data), send, keySent);
    editor = ed;
    return () => {
      ed.destroy();
      if (editor === ed) editor = null;
    };
  });

  $effect(() => {
    editor?.update(data);
  });
</script>

<Frame
  {b}
  id={n.id}
  kind="code"
  cls={n.cls ?? ""}
  title={(pane?.title as string) ?? ""}
  sub={(pane?.sub as string) ?? ""}
  tip={n.tip}
  bind:inner
>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="code" data-code={n.id} bind:this={host} onmousedown={(ev) => ev.stopPropagation()} onmouseup={(ev) => ev.stopPropagation()}></div>
</Frame>
